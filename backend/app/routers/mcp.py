"""MCP Integrations endpoints. ALL discovery and execution goes through the real MCP client (JSON-RPC over stdio to a subprocess)."""
from typing import Annotated, Any

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, StringConstraints

from app import mcp_client
from app.errors import ApiError

router = APIRouter(prefix="/mcp", tags=["mcp (Model Context Protocol)"])


class CallRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tool: Annotated[str, StringConstraints(pattern=r"^[a-z_]{3,40}$")]
    arguments: dict[str, Any] = {}


def _wrap(fn, *a, **k):
    try:
        return fn(*a, **k)
    except mcp_client.McpClientError as e:
        raise ApiError(503 if e.code != "mcp_timeout" else 504, e.code, e.message)


@router.get("/status")
def status() -> dict:
    return {**mcp_client.get_connection().status(), "note": "Connection starts on first discovery or call."}


@router.post("/connect")
def connect() -> dict:
    """Start (or reuse) the MCP server subprocess and run the protocol initialize handshake."""
    c = mcp_client.get_connection()
    _wrap(c.connect)
    return c.status()


@router.get("/tools")
def tools() -> dict:
    c = mcp_client.get_connection()
    listed = _wrap(c.list_tools)
    return {"server": c.status(), "tools": listed}


@router.post("/call")
def call(body: CallRequest) -> dict:
    c = mcp_client.get_connection()
    known = {t["name"] for t in _wrap(c.list_tools)}
    if body.tool not in known:
        raise ApiError(404, "unknown_tool", f"The MCP server does not expose '{body.tool}'.")
    return _wrap(c.call_tool, body.tool, body.arguments)


@router.post("/disconnect")
def disconnect() -> dict:
    mcp_client.shutdown()
    return {"connected": False}
