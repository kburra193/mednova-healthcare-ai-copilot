"""Thin client for the local Ollama server (real embeddings, real LLM). Errors become clear API errors."""
from __future__ import annotations

import time

import requests

from app.errors import ApiError


class OllamaClient:
    def __init__(self, base_url: str, chat_model: str, embed_model: str, llm_timeout: float, embed_timeout: float):
        self.base, self.chat_model, self.embed_model = base_url.rstrip("/"), chat_model, embed_model
        self.llm_timeout, self.embed_timeout = llm_timeout, embed_timeout

    def _call(self, method: str, path: str, timeout: float, **kw):
        try:
            r = requests.request(method, f"{self.base}{path}", timeout=timeout, **kw)
        except requests.exceptions.ConnectTimeout:
            raise ApiError(503, "ollama_unavailable", f"Timed out connecting to Ollama at {self.base}. Is it running? (start: ollama serve)")
        except requests.exceptions.ReadTimeout:
            raise ApiError(504, "llm_timeout", f"Ollama did not answer within {timeout:.0f} s. The model may be loading or the machine is busy; try again.")
        except requests.exceptions.ConnectionError:
            raise ApiError(503, "ollama_unavailable", f"Cannot reach Ollama at {self.base}. Install/start it (ollama serve) and pull the models.")
        if r.status_code == 404:
            raise ApiError(503, "model_not_found", f"Ollama does not have the requested model. Run: ollama pull {self.chat_model}; ollama pull {self.embed_model}")
        if r.status_code >= 400:
            raise ApiError(502, "ollama_error", f"Ollama returned HTTP {r.status_code}: {r.text[:200]}")
        return r.json()

    def version(self) -> str:
        return self._call("GET", "/api/version", 3).get("version", "unknown")

    def models(self) -> list[str]:
        return [m["name"] for m in self._call("GET", "/api/tags", 3).get("models", [])]

    def embed(self, texts: list[str]) -> list[list[float]]:
        data = self._call("POST", "/api/embed", self.embed_timeout, json={"model": self.embed_model, "input": texts})
        return data["embeddings"]

    def chat(self, messages: list[dict], json_mode: bool = True, max_tokens: int = 500) -> tuple[str, dict]:
        t0 = time.perf_counter()
        body = {"model": self.chat_model, "messages": messages, "stream": False,
                "options": {"temperature": 0, "seed": 42, "num_ctx": 4096, "num_predict": max_tokens}}
        if json_mode:
            body["format"] = "json"
        data = self._call("POST", "/api/chat", self.llm_timeout, json=body)
        return data["message"]["content"], {"model": self.chat_model, "latency_ms": round((time.perf_counter() - t0) * 1000),
                                            "prompt_tokens": data.get("prompt_eval_count"), "output_tokens": data.get("eval_count")}


def get_client() -> OllamaClient:
    from app.config import get_settings
    s = get_settings()
    return OllamaClient(s.ollama_url, s.chat_model, s.embed_model, s.llm_timeout_s, s.embed_timeout_s)
