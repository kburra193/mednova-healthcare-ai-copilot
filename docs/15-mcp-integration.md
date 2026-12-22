# 15. Model Context Protocol (MCP) Integration (Phase 5)

Synthetic data only. Local, unauthenticated, not production-ready.

## 1. MCP in plain words

An AI application needs tools (look up a claim, search policies). Without a standard, every app wires every tool by hand. **MCP (Model Context Protocol)** is an open standard that lets an application (the *host*) discover and call tools offered by a separate program (the *server*) through a *client* using JSON-RPC messages. Think "USB-C for tools": any compliant client can list the server's tools, read their JSON Schemas and call them.

| Term | Meaning here |
|---|---|
| **Host** | The MedNova FastAPI backend (and the LangGraph workflow running inside it). |
| **Client** | `app/mcp_client.py`: official SDK `ClientSession` + `stdio_client`. Starts and talks to the server. |
| **Server** | `app/mcp_server/`: official SDK `FastMCP`, exposing seven read-only tools. A separate Python subprocess. |
| **Transport** | **stdio**: the client launches the server as a child process; JSON-RPC messages travel over its stdin/stdout. No network port. |

**MCP vs REST.** REST endpoints are designed for a specific front end: each has its own shape and docs. MCP adds *discovery* (`tools/list` returns names, descriptions, input and output schemas, read-only hints) and one uniform call format, so a generic client or an LLM host can use tools it has never seen. Our REST API still serves the React app; MCP is a second, tool-oriented door onto the same services.

**MCP vs LangGraph.** LangGraph decides *what happens when* (routing, state, retries, pause/resume). MCP decides *how a tool is reached* (a standard protocol to a tool server). They are complementary: a LangGraph node can call a tool directly in Python or through MCP.

## 2. What is implemented (and verified)

* **Server** (`python -m app.mcp_server`): `get_claim_details`, `search_claims`, `predict_denial_risk`, `explain_prediction`, `search_policies`, `investigate_claim_policy`, `get_review_status`. Each has a description, a JSON-Schema input (patterns, enums, limits), a structured output schema, `readOnlyHint=true`, controlled error codes (`claim_not_found`, `invalid_arguments`, ...) and server-side latency. They run through the **same validated tool layer** as the LangGraph workflow (`app/agent/tools.py`), so business logic and validation are reused, not copied.
* **Not exposed:** `save_prediction`, `create_review`, any approval/status-change, SQL, filesystem. A registration-time assertion refuses non-read tools and a protocol test checks that write tool names are unknown to the server.
* **Client:** initialize handshake, tool discovery with schemas, calls with timeouts, controlled errors (`mcp_timeout`, `mcp_server_unavailable`, `invalid_arguments`, tool error codes), restart-once if the subprocess died, and `close()` which ends the session and the subprocess (also at app shutdown / interpreter exit).
* **REST facade for the UI** (`/api/v1/mcp/status|connect|tools|call|disconnect`): everything goes through the client above. The facade refuses tools the server does not list.
* **LangGraph integration:** a run can opt in with `use_mcp=true` (checkbox on the Agent page). Then `get_claim_details` (node `fetch_claim`) and `search_policies` (node `retrieve_policies`) execute through MCP. Each recorded tool call carries `mode: "mcp" | "direct"`, round-trip latency and server latency; the trace says "execution mode: mcp". Output coming back over the wire is re-validated with the same Pydantic output model. **No silent fallback:** if MCP fails the run fails with the MCP error code. Writes (`save_prediction`, `create_review`) always stay direct and behind the existing human-approval gate; routing, checkpoints, validation and review-action consistency are unchanged.
* **UI:** *MCP Integrations* page (server name, status, transport, discovered tools, schemas, read-only badge, generated input form, **Execute Tool**, real output, latencies, errors) and an updated *Agent Architecture* tab (MCP client, server and tool set; purple dashed edges for MCP-mediated calls versus direct calls).

```mermaid
flowchart LR
  A[Analyst] --> UI[React] --> API[FastAPI]
  API --> LG[LangGraph orchestrator]
  LG -- direct Python call --> SV[Claims / ML / Policy services]
  LG -- "opt-in, read-only" --> MC[MCP client]
  API -- "MCP Integrations page" --> MC
  MC -- "stdio JSON-RPC (subprocess)" --> MS[MCP server: 7 read-only tools]
  MS --> SV
  SV --> DB[(SQLite)] & CH[(ChromaDB)] & OL[Ollama] & XG[XGBoost]
  LG --> HA{Human approval} --> EX[Internal action]
```

```mermaid
sequenceDiagram
  participant C as MCP client (backend)
  participant S as MCP server (subprocess)
  C->>S: spawn python -m app.mcp_server
  C->>S: initialize
  S-->>C: serverInfo, protocolVersion, capabilities
  C->>S: tools/list
  S-->>C: 7 tools + JSON Schemas + readOnlyHint
  C->>S: tools/call get_claim_details {claim_id}
  S-->>C: structuredContent {data, server_latency_ms} or isError {code,message}
  C->>S: close stdin, terminate process
```

## 3. Security model

* Read-only surface; no approval or writeback path. The only writes in the product remain the gated `submit_review` step and the human decision.
* Schemas validate at the protocol layer (JSON Schema) and again in Pydantic; unknown fields and bad patterns are rejected before any query.
* stdio means no listening port and no remote clients. There is **no authentication or authorization** (not needed for a local child process, but required before any remote transport).
* The server process inherits the backend's environment (database path, model dir, Ollama URL); it holds no secrets of its own.
* Tool results are data: the LangGraph validation still checks citations/numbers against evidence.

## 4. Limitations (honest)

* Only the **stdio** transport. No HTTP/SSE server, no remote deployment, no OAuth.
* One persistent session guarded by a lock; calls are serialized. The first call starts a Python subprocess (about 6 s cold on this machine; later calls take milliseconds for claim lookups).
* Only two tools (`get_claim_details`, `search_policies`) are routed through MCP in the workflow. The others work via the MCP Integrations page.
* No MCP resources or prompts, no streaming/progress notifications, no sampling.
* The workflow's LLM does **not** choose MCP tools; routing is fixed by the graph.
* A simulated ServiceNow connector was **not** built. No enterprise system is integrated.
* Protocol tests start a real subprocess against the synthetic test database; the policy-search protocol test and the human-approval-with-MCP test need local Ollama and are skipped without it. LangGraph tests that run a whole recommendation use a scripted stand-in for the chat model, but the MCP hop is real.

## 5. Running on Windows

```powershell
cd backend
.\.venv\Scripts\python.exe -m pip install -r requirements.txt     # adds mcp==1.30.0
.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000     # terminal 1 (the MCP server is started on demand)
cd ..\frontend; npm.cmd run dev                                    # terminal 2 -> http://localhost:5173/mcp
# optional: run the MCP server on its own (it waits for a client on stdio; Ctrl+C to stop)
.\.venv\Scripts\python.exe -m app.mcp_server
```
Open **MCP Integrations**, click *Connect and discover tools*, select `get_claim_details`, keep `CLM-0000356`, click *Execute Tool*.

## 6. STAR explanation

* **Situation:** The agent's tools were Python functions only reachable inside one process; other AI clients could not reuse them, and there was no standard way to inspect them.
* **Task:** Expose the existing read-only business capabilities through a real standard protocol without weakening the human-approval boundary.
* **Action:** Built an MCP server with the official SDK that wraps the same validated tool layer, a real stdio client with discovery, timeouts and cleanup, an opt-in LangGraph path that records the execution mode, a UI to explore and execute tools, and tests that talk to a real subprocess.
* **Result:** Seven read-only tools are discoverable and callable over JSON-RPC; the demo claim lookup and policy search work through MCP; write and approval paths are unreachable via MCP. Limits: stdio only, no auth, two workflow tools routed, cold start of a few seconds.
