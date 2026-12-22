"""MCP server exposing SEVEN READ-ONLY MedNova tools over stdio, built with the official Python SDK (FastMCP).

Design rules (enforced at import time and by tests):
* only tools whose existing registry classification is "read" are registered; write tools (save_prediction, create_review) are NOT exposed;
* every tool is annotated readOnlyHint=true and runs through the SAME validated path as the LangGraph tools (`call_tool`: input schema,
  output schema, latency, controlled errors), so business logic is reused, not copied;
* no SQL, no filesystem, no approval or writeback capability exists on this server.
Nothing is written to stdout except protocol messages (stdout IS the transport).
"""
from __future__ import annotations

import json
import sys
import time
from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError as McpToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from app.agent import tools as T
from app.config import get_settings
from app.database import get_db
from app.ml.service import get_model_service
from app.rag.ollama import get_client

SERVER_NAME = "mednova-readonly"
EXPOSED = ["get_claim_details", "search_claims", "predict_denial_risk", "explain_prediction", "search_policies", "investigate_claim_policy", "get_review_status"]
assert all(T.TOOLS[n].access == "read" for n in EXPOSED), "only read tools may be exposed over MCP"

mcp = FastMCP(SERVER_NAME, instructions="Read-only access to synthetic MedNova claims, ML risk estimates, policy search and review status. "
                                        "It cannot write, approve or change anything.")
ANN = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)
ClaimId = Annotated[str, Field(pattern=r"^CLM-\d{4,12}$", description="Claim id such as CLM-0000356")]


def _run(name: str, args: dict) -> dict[str, Any]:
    """Execute through the shared, validated tool registry. Returns data + latency; raises an MCP tool error with a code on failure."""
    t0 = time.perf_counter()
    gen = get_db()
    db = next(gen)
    try:
        ctx = T.ToolContext(db=db, ollama=get_client(), settings=get_settings(), model_service=get_model_service, max_calls=1)
        out = T.call_tool(ctx, name, args)
        return {"tool": name, "access": "read", "data": out, "server_latency_ms": round((time.perf_counter() - t0) * 1000)}
    except T.ToolError as e:
        raise McpToolError(json.dumps({"code": e.code, "message": e.message}))
    finally:
        gen.close()


def _reg(fn):
    return mcp.tool(name=fn.__name__, description=T.TOOLS[fn.__name__].purpose, annotations=ANN, structured_output=True)(fn)


@_reg
def get_claim_details(claim_id: ClaimId) -> dict[str, Any]:
    return _run("get_claim_details", {"claim_id": claim_id})


@_reg
def search_claims(hospital_id: Annotated[str | None, Field(pattern=r"^H\d{2}$")] = None, payer_id: Annotated[str | None, Field(pattern=r"^P\d{2}$")] = None,
                  status: Literal["PAID", "DENIED", "PENDING"] | None = None,
                  authorization_status: Literal["NOT_REQUIRED", "OBTAINED", "NOT_OBTAINED"] | None = None, limit: Annotated[int, Field(ge=1, le=10)] = 5) -> dict[str, Any]:
    return _run("search_claims", {"hospital_id": hospital_id, "payer_id": payer_id, "status": status, "authorization_status": authorization_status, "limit": limit})


@_reg
def predict_denial_risk(claim_id: ClaimId) -> dict[str, Any]:
    return _run("predict_denial_risk", {"claim_id": claim_id})


@_reg
def explain_prediction(claim_id: ClaimId) -> dict[str, Any]:
    return _run("explain_prediction", {"claim_id": claim_id})


@_reg
def search_policies(query: Annotated[str, Field(min_length=3, max_length=300)], payer_id: Annotated[str | None, Field(pattern=r"^P\d{2}$")] = None,
                    as_of: Annotated[str | None, Field(pattern=r"^\d{4}-\d{2}-\d{2}$")] = None, top_k: Annotated[int, Field(ge=1, le=6)] = 4) -> dict[str, Any]:
    return _run("search_policies", {"query": query, "payer_id": payer_id, "as_of": as_of, "top_k": top_k})


@_reg
def investigate_claim_policy(claim_id: ClaimId) -> dict[str, Any]:
    return _run("investigate_claim_policy", {"claim_id": claim_id})


@_reg
def get_review_status(review_id: Annotated[int | None, Field(ge=1)] = None, claim_id: Annotated[str | None, Field(pattern=r"^CLM-\d{4,12}$")] = None) -> dict[str, Any]:
    return _run("get_review_status", {"review_id": review_id, "claim_id": claim_id})


def main() -> None:
    print(f"{SERVER_NAME}: starting on stdio ({len(EXPOSED)} read-only tools)", file=sys.stderr)
    mcp.run(transport="stdio")
