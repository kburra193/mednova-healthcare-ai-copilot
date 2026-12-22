"""Genuine MCP client over stdio, built on the official SDK (ClientSession + stdio_client).

The server runs as a SUBPROCESS and every discovery/call below is a JSON-RPC message over its stdin/stdout. A dedicated thread owns an
asyncio loop and the session, so synchronous code (FastAPI handlers, LangGraph nodes) can call it. The subprocess is started lazily,
restarted once if it died, and terminated by `close()` (also registered at interpreter exit).
"""
from __future__ import annotations

import asyncio
import atexit
import json
import os
import sys
import threading
import time
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

BACKEND_DIR = Path(__file__).resolve().parent.parent


class McpClientError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


class McpConnection:
    def __init__(self, command: str | None = None, args: list[str] | None = None, env: dict | None = None, startup_timeout: float = 60.0):
        self.params = StdioServerParameters(command=command or sys.executable, args=args or ["-m", "app.mcp_server"], cwd=str(BACKEND_DIR),
                                            env={**os.environ, **(env or {})})
        self.startup_timeout = startup_timeout
        self._lock = threading.RLock()
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._session: ClientSession | None = None
        self._stop: asyncio.Event | None = None
        self._ready = threading.Event()
        self._error: str | None = None
        self.server_info: dict | None = None
        self.started_at: float | None = None

    # ---------------------------------------------------------------- lifecycle (runs on the owner thread)
    async def _main(self) -> None:
        self._stop = asyncio.Event()
        try:
            async with stdio_client(self.params) as (r, w):
                async with ClientSession(r, w) as s:
                    init = await s.initialize()
                    self.server_info = {"name": init.serverInfo.name, "version": init.serverInfo.version, "protocol_version": str(init.protocolVersion),
                                        "instructions": init.instructions}
                    self._session = s
                    self.started_at = time.time()
                    self._ready.set()
                    await self._stop.wait()
        except BaseException as e:  # noqa: BLE001 - report any startup/transport failure to the caller
            self._error = f"{type(e).__name__}: {e}"
        finally:
            self._session = None
            self._ready.set()

    def _thread_main(self) -> None:
        loop = asyncio.new_event_loop()
        self._loop = loop
        asyncio.set_event_loop(loop)
        loop.run_until_complete(self._main())
        loop.close()

    def connect(self) -> None:
        with self._lock:
            if self.connected:
                return
            self.close()
            self._ready.clear(); self._error = None; self.server_info = None
            self._thread = threading.Thread(target=self._thread_main, name="mcp-client", daemon=True)
            self._thread.start()
            if not self._ready.wait(self.startup_timeout):
                self.close()
                raise McpClientError("mcp_startup_timeout", f"The MCP server did not initialize within {self.startup_timeout:.0f}s.")
            if self._session is None:
                err = self._error or "unknown error"
                self.close()
                raise McpClientError("mcp_server_unavailable", f"Could not start or initialize the MCP server: {err}")

    @property
    def connected(self) -> bool:
        return bool(self._thread and self._thread.is_alive() and self._session is not None)

    def close(self) -> None:
        """Ask the owner thread to leave both `async with` blocks; the SDK then terminates the subprocess."""
        with self._lock:
            t, loop, stop = self._thread, self._loop, self._stop
            if t is not None and t.is_alive() and loop is not None and stop is not None:
                loop.call_soon_threadsafe(stop.set)
                t.join(timeout=15)
            self._thread = self._loop = self._session = self._stop = None

    # ---------------------------------------------------------------- operations
    def _submit(self, coro_fn, timeout: float):
        for attempt in (1, 2):
            self.connect()
            loop, session = self._loop, self._session
            if loop is None or session is None:
                raise McpClientError("mcp_server_unavailable", "MCP session is not available.")
            fut = asyncio.run_coroutine_threadsafe(asyncio.wait_for(coro_fn(session), timeout), loop)
            try:
                return fut.result(timeout + 5)
            except (asyncio.TimeoutError, TimeoutError):
                fut.cancel()
                raise McpClientError("mcp_timeout", f"The MCP call exceeded {timeout:.0f}s.")
            except McpClientError:
                raise
            except Exception as e:  # noqa: BLE001
                if attempt == 1 and not self.connected:       # subprocess died: restart once
                    self.close()
                    continue
                raise McpClientError("mcp_transport_error", f"{type(e).__name__}: {e}")

    def list_tools(self, timeout: float = 30.0) -> list[dict]:
        res = self._submit(lambda s: s.list_tools(), timeout)
        return [{"name": t.name, "description": t.description, "input_schema": t.inputSchema, "output_schema": t.outputSchema,
                 "read_only": bool(t.annotations and t.annotations.readOnlyHint), "annotations": t.annotations.model_dump(exclude_none=True) if t.annotations else {}}
                for t in res.tools]

    def call_tool(self, name: str, arguments: dict, timeout: float = 120.0) -> dict:
        """Returns {ok, data|error, client_latency_ms, server_latency_ms, mode:'mcp'}. Never raises for tool-level errors."""
        t0 = time.perf_counter()
        res = self._submit(lambda s: s.call_tool(name, arguments), timeout)
        client_ms = round((time.perf_counter() - t0) * 1000)
        if res.isError:
            text = res.content[0].text if res.content else "tool error"
            body = text.split("Error executing tool " + name + ": ", 1)[-1]
            try:
                err = json.loads(body)
            except ValueError:
                err = {"code": "invalid_arguments" if "validation error" in text else "tool_error", "message": text[:600]}
            return {"ok": False, "error": err, "client_latency_ms": client_ms, "server_latency_ms": None, "mode": "mcp", "tool": name}
        payload = res.structuredContent or {}
        return {"ok": True, "data": payload.get("data"), "client_latency_ms": client_ms, "server_latency_ms": payload.get("server_latency_ms"),
                "mode": "mcp", "tool": name, "access": payload.get("access")}

    def status(self) -> dict:
        return {"connected": self.connected, "transport": "stdio (local subprocess)", "command": f"{Path(self.params.command).name} {' '.join(self.params.args)}",
                "server": self.server_info, "started_at": self.started_at, "last_error": self._error}


_conn: McpConnection | None = None
_glock = threading.Lock()


def get_connection() -> McpConnection:
    global _conn
    with _glock:
        if _conn is None:
            _conn = McpConnection()
            atexit.register(_conn.close)
        return _conn


def shutdown() -> None:
    global _conn
    with _glock:
        if _conn is not None:
            _conn.close()
            _conn = None
