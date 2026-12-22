"""Phase 5: MCP server/client.

PROTOCOL tests start the REAL MCP server as a subprocess and talk to it over stdio with the official SDK (JSON-RPC). They are the
evidence that MCP is real. Their data comes from the test database and the real trained test model (passed to the subprocess via env).
Tests marked "scripted LLM" only stand in for Ollama's chat model in the LangGraph part; the MCP hop itself is still real.
Policy search over MCP uses the real Chroma index and Ollama and is skipped if Ollama is unavailable.
"""
import subprocess
import sys

import pytest
from sqlalchemy import text

from app import mcp_client
from app.agent import graph as G
from app.agent import runner, tools
from app.config import Settings
from app.errors import ApiError
from app.mcp_client import McpClientError, McpConnection
from app.mcp_server import server as mcp_server
from tests.test_agent import CLAIM, GOOD, ScriptedLLM, _pick, env, go  # noqa: F401  (env fixture reused)
from tests.test_rag import needs_ollama

WRITE_TOOLS = {"save_prediction", "create_review", "approve_review", "change_status", "run_sql"}


@pytest.fixture(scope="module")
def conn(engine, trained):
    _, root = trained
    c = McpConnection(env={"MEDNOVA_DATABASE_URL": engine.url.render_as_string(hide_password=False), "MEDNOVA_MODEL_DIR": str(root)})
    yield c
    c.close()


# ------------------------------------------------------------------ protocol-level (real subprocess, stdio JSON-RPC)
def test_initialize_handshake(conn):
    conn.connect()
    info = conn.status()
    assert info["connected"] and info["transport"].startswith("stdio")
    assert info["server"]["name"] == "mednova-readonly" and info["server"]["protocol_version"]


def test_tool_discovery_and_schemas(conn):
    tl = {t["name"]: t for t in conn.list_tools()}
    assert set(tl) == set(mcp_server.EXPOSED) and len(tl) == 7
    for t in tl.values():
        assert t["description"] and t["input_schema"]["type"] == "object" and t["output_schema"]
        assert t["read_only"] is True and t["annotations"]["destructiveHint"] is False
    assert tl["get_claim_details"]["input_schema"]["properties"]["claim_id"]["pattern"] == r"^CLM-\d{4,12}$"
    assert tl["search_claims"]["input_schema"]["properties"]["limit"]["maximum"] == 10


def test_server_exposes_no_write_or_approval_capability(conn):
    names = {t["name"] for t in conn.list_tools()}
    assert not (names & WRITE_TOOLS) and all(tools.TOOLS[n].access == "read" for n in names)
    res = conn.call_tool("create_review", {"prediction_run_id": "x" * 36, "actor_id": "analyst_01"})     # not registered => protocol error
    assert res["ok"] is False and "Unknown tool" in res["error"]["message"]
    assert conn.call_tool("save_prediction", {"claim_id": CLAIM, "idempotency_key": "abcdefgh12"})["ok"] is False


def test_get_claim_details_over_protocol_matches_direct(conn, env):
    res = conn.call_tool("get_claim_details", {"claim_id": CLAIM})
    assert res["ok"] and res["mode"] == "mcp" and res["client_latency_ms"] >= 0 and res["server_latency_ms"] is not None
    ctx = tools.ToolContext(db=env[0], ollama=ScriptedLLM(), settings=env[1], model_service=lambda: env[2])
    assert res["data"] == tools.call_tool(ctx, "get_claim_details", {"claim_id": CLAIM})       # same business logic, same data


def test_search_claims_and_ml_tools_over_protocol(conn):
    r = conn.call_tool("search_claims", {"payer_id": "P01", "status": "DENIED", "limit": 3})
    assert r["ok"] and len(r["data"]["claims"]) == 3
    p = conn.call_tool("predict_denial_risk", {"claim_id": CLAIM})
    assert p["ok"] and 0 <= p["data"]["xgboost"]["probability"] <= 1
    e = conn.call_tool("explain_prediction", {"claim_id": CLAIM})
    assert e["ok"] and e["data"]["top_contributions"]
    rr = conn.call_tool("get_review_status", {"claim_id": CLAIM})
    assert rr["ok"] or rr["error"]["code"] == "no_review"


def test_invalid_arguments_and_controlled_errors(conn):
    bad = conn.call_tool("get_claim_details", {"claim_id": "'; DROP TABLE claims;--"})
    assert bad["ok"] is False and bad["error"]["code"] == "invalid_arguments"
    assert conn.call_tool("search_claims", {"limit": 500})["error"]["code"] == "invalid_arguments"
    assert conn.call_tool("get_claim_details", {})["ok"] is False
    nf = conn.call_tool("get_claim_details", {"claim_id": "CLM-9999999"})
    assert nf["ok"] is False and nf["error"]["code"] == "claim_not_found"
    assert conn.call_tool("get_claim_details", {"claim_id": CLAIM})["ok"], "server still healthy after errors"


def test_timeout_is_reported_and_session_survives(conn):
    with pytest.raises(McpClientError) as e:
        conn.call_tool("get_claim_details", {"claim_id": CLAIM}, timeout=0.0005)
    assert e.value.code == "mcp_timeout"
    assert conn.call_tool("get_claim_details", {"claim_id": CLAIM}, timeout=60)["ok"]


def test_server_unavailable_is_a_controlled_error():
    bad = McpConnection(command="definitely-not-a-real-executable-xyz", startup_timeout=15)
    with pytest.raises(McpClientError) as e:
        bad.list_tools()
    assert e.value.code == "mcp_server_unavailable" and not bad.connected
    crash = McpConnection(command=sys.executable, args=["-c", "import sys; sys.exit(3)"], startup_timeout=20)
    with pytest.raises(McpClientError) as e:
        crash.connect()
    assert e.value.code in ("mcp_server_unavailable", "mcp_startup_timeout")


@pytest.mark.skipif(sys.platform != "win32", reason="process listing uses PowerShell")
def test_close_terminates_the_subprocess(engine):
    import time
    import uuid
    marker = f"cleanup-{uuid.uuid4().hex}"          # unique command-line marker: unaffected by other MCP servers on the machine

    def count():
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
                              f"(Get-CimInstance Win32_Process | Where-Object {{ $_.CommandLine -like '*{marker}*' -and $_.CommandLine -notlike '*Get-CimInstance*' }}).Count"],
                             capture_output=True, text=True, timeout=60).stdout.strip()
        return int(out or 0)
    c = McpConnection(args=["-m", "app.mcp_server", f"--marker={marker}"], env={"MEDNOVA_DATABASE_URL": engine.url.render_as_string(hide_password=False)})
    c.connect()
    assert count() >= 1
    c.close()
    assert not c.connected
    for _ in range(20):
        if count() == 0:
            break
        time.sleep(0.5)
    assert count() == 0, "MCP server subprocess was not cleaned up"
    c.close()   # idempotent


@needs_ollama
def test_policy_search_over_protocol(conn):
    r = conn.call_tool("search_policies", {"query": "What is the timely filing limit for Summit Care Alliance?", "payer_id": "P03"}, timeout=120)
    assert r["ok"] and r["data"]["hits"] and any("POL-PAY-P03" == h["policy_id"] for h in r["data"]["hits"])


# ------------------------------------------------------------------ LangGraph integration (MCP hop real; chat LLM scripted)
@pytest.fixture()
def mcp_graph(conn):
    G.MCP_FACTORY = lambda: conn
    yield conn
    G.MCP_FACTORY = None


def test_langgraph_uses_mcp_for_claim_details_and_records_mode(mcp_graph, env):
    db, s, svc = env
    out = runner.start_run(db, s, f"Show details of {CLAIM}", False, "analyst_01", ollama=ScriptedLLM(intent="GET_CLAIM"), model_service=lambda: svc, use_mcp=True)
    assert out["status"] == "completed"
    call = out["tool_calls"][0]
    assert call["tool"] == "get_claim_details" and call["mode"] == "mcp" and call["status"] == "ok" and call["server_latency_ms"] is not None
    assert any("execution mode: mcp" in t["detail"] for t in out["trace"])
    assert out["execution"]["node_details"]["fetch_claim"]["tool_calls"][0]["mode"] == "mcp"
    assert out["state"]["verified_claim_facts"]["value"]["claim_id"] == CLAIM


def test_default_runs_stay_direct(env):
    out = go(env, f"Show details of {CLAIM}", ScriptedLLM(intent="GET_CLAIM"))
    assert [c["mode"] for c in out["tool_calls"]] == ["direct"]


def test_mcp_failure_is_reported_not_silently_replaced(env):
    G.MCP_FACTORY = lambda: McpConnection(command="definitely-not-a-real-executable-xyz", startup_timeout=10)
    try:
        db, s, svc = env
        out = runner.start_run(db, s, f"Show details of {CLAIM}", False, "analyst_01", ollama=ScriptedLLM(intent="GET_CLAIM"), model_service=lambda: svc, use_mcp=True)
    finally:
        G.MCP_FACTORY = None
    assert out["status"] == "failed" and out["errors"][0]["code"] == "mcp_server_unavailable"
    assert out["tool_calls"][0]["mode"] == "mcp" and out["tool_calls"][0]["status"] == "error"


@needs_ollama
def test_human_approval_boundary_unchanged_with_mcp(mcp_graph, env):
    db, s, svc = env
    out = runner.start_run(db, s, f"Investigate {_pick(db, 'CLM-0000370')}, recommend the next action and submit for human review", True, "analyst_01",
                           ollama=ScriptedLLM(intent="REVIEW_RECOMMENDATION", recs=[GOOD, GOOD]), model_service=lambda: svc, use_mcp=True)
    assert out["paused"] and out["approval"]["status"] == "PENDING"
    modes = {c["tool"]: c["mode"] for c in out["tool_calls"]}
    assert modes["get_claim_details"] == "mcp" and modes["search_policies"] == "mcp"
    assert modes["save_prediction"] == "direct" and modes["create_review"] == "direct", "writes never go through MCP"
    assert runner.work_items(db, out["run_id"]) == []
    action = out["pending_interrupt"]["proposed_action"]
    done = runner.resume_run(db, s, out["run_id"], "APPROVED", "supervisor_01", "Approve reviewed action", model_service=lambda: svc)
    assert done["approval"]["action_taken"]["text"] == action


# ------------------------------------------------------------------ API (through the same real client)
@pytest.fixture()
def mcp_api(ml_client, conn):
    old = mcp_client._conn
    mcp_client._conn = conn
    yield ml_client
    mcp_client._conn = old


def test_api_status_tools_and_call(mcp_api):
    assert mcp_api.get("/api/v1/mcp/status").json()["transport"].startswith("stdio")
    t = mcp_api.get("/api/v1/mcp/tools").json()
    assert len(t["tools"]) == 7 and t["server"]["connected"]
    r = mcp_api.post("/api/v1/mcp/call", json={"tool": "get_claim_details", "arguments": {"claim_id": CLAIM}}).json()
    assert r["ok"] and r["data"]["claim_id"] == CLAIM and r["mode"] == "mcp"
    assert mcp_api.post("/api/v1/mcp/call", json={"tool": "get_claim_details", "arguments": {"claim_id": "bad"}}).json()["error"]["code"] == "invalid_arguments"
    assert mcp_api.post("/api/v1/mcp/call", json={"tool": "create_review", "arguments": {}}).status_code == 404
    assert mcp_api.post("/api/v1/mcp/call", json={"tool": "get_claim_details", "arguments": {}, "extra": 1}).status_code == 422


def test_existing_review_boundary_endpoints_unchanged(mcp_api):
    assert mcp_api.get("/api/v1/reviews").status_code == 200
    assert mcp_api.get("/api/v1/agent/tools").json()["tools"][0]["name"]
