"""Logical architecture of the agent workspace, for the Architecture Explorer.

This is DOCUMENTATION-AS-DATA: a description of how the real pieces group together. Every node/tool named here must exist
(tests enforce it). Only components typed `llm_component` use a language model, and none of them is an autonomous agent:
no component picks its own tools; the LangGraph edges do.
"""
from __future__ import annotations

TYPES = {
    "human": "Human",
    "software": "Application",
    "orchestrator": "Workflow engine (deterministic)",
    "llm_component": "LLM-assisted component (no tool use)",
    "service": "Deterministic specialist service",
    "model": "ML model",
    "storage": "Storage",
    "runtime": "Local model runtime",
    "mcp": "MCP component (protocol boundary)",
    "toolset": "Exposed tool set (read-only)",
}

COMPONENTS = [
    dict(id="analyst", name="User / Revenue Cycle Analyst", type="human", responsibility="Asks questions, chooses whether to submit a recommendation for review; supervisors approve or reject.",
         technology="Browser", tools=[], nodes=[], inputs="Question, claim id, submit flag, decision + reason", outputs="Recommendation, evidence, run and review ids",
         security="Synthetic reviewers only; no real authentication or RBAC."),
    dict(id="ui_api", name="React and FastAPI", type="software", responsibility="UI (tabs, graph, approval panel) and REST API with request validation and uniform errors.",
         technology="React 19, TypeScript, React Flow, FastAPI, Pydantic", tools=[], nodes=[], inputs="HTTP requests (extra fields forbidden)", outputs="JSON run views, topology, state",
         security="Input validation, restricted CORS, no secrets in the browser."),
    dict(id="orchestrator", name="Master Orchestrator (LangGraph)", type="orchestrator", responsibility="Runs the StateGraph: routing by intent, retry/iteration limits, checkpoints, pause and resume. Routing is deterministic code, not LLM choice.",
         technology="LangGraph StateGraph, SqliteSaver checkpoints", tools=[], nodes=["review_status", "final_response"], inputs="Typed workflow state", outputs="Updated state, checkpoints, final response",
         security="Recursion limit, tool-call and time budgets; state is JSON-serialisable and persisted."),
    dict(id="mcp_client", name="MCP Client", type="mcp", responsibility="Official-SDK client inside the backend: starts the server subprocess, initializes the session, discovers tools, calls them with a timeout, and shuts the subprocess down.",
         technology="Python mcp SDK (ClientSession + stdio_client), dedicated thread", tools=[], nodes=[], inputs="Tool name + JSON arguments", outputs="Structured result, round-trip latency, controlled errors",
         security="Used only for read-only tools; startup/call timeouts; no silent fallback to direct calls when a run opted into MCP."),
    dict(id="mcp_server", name="MCP Server (mednova-readonly)", type="mcp", responsibility="Exposes seven read-only tools over stdio JSON-RPC and runs each through the same validated tool layer the LangGraph workflow uses.",
         technology="FastMCP (official Python SDK), stdio transport, local subprocess", tools=[], nodes=[], inputs="tools/list, tools/call (JSON Schema validated)", outputs="Structured content with server latency, or isError with a code",
         security="Registers only read tools; no write, approval, SQL or filesystem capability; local process, no network listener."),
    dict(id="mcp_tools", name="MCP-exposed read-only tools", type="toolset", responsibility="get_claim_details, search_claims, predict_denial_risk, explain_prediction, search_policies, investigate_claim_policy, get_review_status.",
         technology="Annotated readOnlyHint=true, schemas published to clients", tools=["get_claim_details", "search_claims", "predict_denial_risk", "explain_prediction", "search_policies", "investigate_claim_policy", "get_review_status"],
         nodes=[], inputs="Validated arguments", outputs="Typed results", security="save_prediction and create_review are deliberately NOT exposed; human approval cannot be reached through MCP."),
    dict(id="claims", name="Claims Specialist", type="service", responsibility="Verified claim facts and the recorded outcome; parameterised claim search; review status lookup.",
         technology="SQLAlchemy over SQLite (existing services)", tools=["get_claim_details", "search_claims", "get_review_status"], nodes=["fetch_claim", "review_status"],
         inputs="Validated claim id or fixed filters", outputs="ClaimFactsOut, SearchClaimsOut, ReviewOut", security="Read-only; no free SQL; limit <= 10."),
    dict(id="ml", name="ML Specialist", type="service", responsibility="Pre-submission denial-risk estimates and SHAP explanations for a stored claim. Estimates are not outcomes.",
         technology="Logistic Regression, XGBoost, TreeSHAP (existing ModelService)", tools=["predict_denial_risk", "explain_prediction"], nodes=["predict_risk"],
         inputs="Claim id (features read server-side)", outputs="PredictionOut, ExplanationOut", security="Read-only; 503 if no model artifact."),
    dict(id="policy", name="Policy Specialist", type="service", responsibility="Retrieves payer policy passages with payer/date filters and runs the read-only policy investigation.",
         technology="RAG retrieval over ChromaDB, all-minilm embeddings (existing services)", tools=["search_policies", "investigate_claim_policy"], nodes=["retrieve_policies", "investigate_policy"],
         inputs="Query text, payer id, as-of date", outputs="Passages with similarity scores, policy checks", security="Read-only; instruction-like passages are quarantined."),
    dict(id="recommender", name="Investigation and Recommendation (Qwen LLM)", type="llm_component", responsibility="Classifies intent, drafts summary/steps/missing information, answers grounded policy questions. It cannot call tools or write.",
         technology="Ollama qwen2.5:1.5b, JSON output validated by Pydantic", tools=[], nodes=["classify_intent", "recommend", "answer_policy"],
         inputs="Verified facts, model estimate, retrieved passages (as data)", outputs="Validated JSON: intent / recommendation draft / grounded answer",
         security="Untrusted output: checked by Validation and Governance; keyword fallback for intent; hidden reasoning is not stored."),
    dict(id="governance", name="Validation and Governance", type="service", responsibility="Input validation, citation/number/claim-id checks, business action by claim stage, review eligibility, and the only write step (save prediction, create PENDING review).",
         technology="Plain Python rules (business.py, validate_output)", tools=["save_prediction", "create_review"], nodes=["validate_input", "validate_output", "submit_review"],
         inputs="LLM draft, verified state", outputs="Validated recommendation, proposed action, PENDING review", security="Writes only if the caller asked and validation passed; write tools are refused elsewhere; PAID claims are ineligible."),
    dict(id="human", name="Human Approval", type="human", responsibility="A person approves, rejects or marks the review needs-review. The workflow pauses until then.",
         technology="LangGraph interrupt + Claims Review / Agent page", tools=[], nodes=["human_approval"], inputs="Proposed action, evidence, run id, review id", outputs="APPROVED / REJECTED / NEEDS_REVIEW with reason",
         security="Decision is read back from the database on resume; a changed action stops the run."),
    dict(id="executor", name="Internal Action Executor", type="service", responsibility="After approval only: opens one internal work item holding the reviewed action. Contacts nothing external.",
         technology="Plain Python, agent_work_items table (unique per run)", tools=[], nodes=["approved_action"], inputs="Approved review and its stored action", outputs="Internal work item",
         security="Idempotent; skipped on rejection or needs-review; no payer, claim or external system is touched."),
    dict(id="sqlite", name="SQLite", type="storage", responsibility="Claims, predictions, reviews and audit, agent run index, work items; separate file for LangGraph checkpoints.",
         technology="SQLite (synthetic data)", tools=[], nodes=[], inputs="Parameterised ORM queries", outputs="Rows", security="Append-only audit triggers; generated files are git-ignored."),
    dict(id="models", name="Model artifacts", type="model", responsibility="Versioned logistic-regression and XGBoost pipelines plus calibration and metadata.",
         technology="joblib files (git-ignored)", tools=[], nodes=[], inputs="Feature frame", outputs="Probabilities, SHAP values", security="Local files; checked for presence at load."),
    dict(id="chroma", name="ChromaDB", type="storage", responsibility="Vector index of policy chunks with payer, category and effective-date metadata.",
         technology="ChromaDB (cosine), rebuildable", tools=[], nodes=[], inputs="Query embedding + metadata filter", outputs="Passages with distances", security="Local; git-ignored."),
    dict(id="ollama", name="Ollama", type="runtime", responsibility="Serves the local chat model (qwen2.5:1.5b) and the embedding model (all-minilm).",
         technology="Ollama on 127.0.0.1", tools=[], nodes=[], inputs="Prompts, texts to embed", outputs="Generated text, vectors", security="Nothing leaves the machine; timeouts and clean 503s on failure."),
]

# (source, target, label, mode) - mode: "flow" (logical), "direct" (in-process Python tool call), "mcp" (JSON-RPC over stdio via the MCP client/server)
EDGES = [("analyst", "ui_api", "asks / decides", "flow"), ("ui_api", "orchestrator", "runs, resumes", "flow"),
         ("orchestrator", "claims", "direct tool call", "direct"), ("orchestrator", "ml", "direct tool call", "direct"), ("orchestrator", "policy", "direct tool call", "direct"),
         ("orchestrator", "recommender", "routes", "flow"), ("orchestrator", "governance", "routes", "flow"),
         ("orchestrator", "mcp_client", "MCP-mediated (opt-in: claim lookup, policy search)", "mcp"), ("mcp_client", "mcp_server", "stdio JSON-RPC", "mcp"),
         ("mcp_server", "mcp_tools", "exposes", "mcp"), ("mcp_tools", "claims", "same services", "mcp"), ("mcp_tools", "ml", "same services", "mcp"), ("mcp_tools", "policy", "same services", "mcp"),
         ("governance", "human", "PENDING review (never via MCP)", "flow"), ("human", "executor", "if APPROVED", "flow"), ("claims", "sqlite", "reads", "flow"), ("ml", "models", "loads", "flow"),
         ("policy", "chroma", "queries", "flow"), ("policy", "ollama", "embeds", "flow"), ("recommender", "ollama", "generates", "flow"), ("governance", "sqlite", "writes review", "flow"),
         ("executor", "sqlite", "writes work item", "flow")]


def architecture() -> dict:
    return {"types": TYPES, "components": COMPONENTS, "edges": [{"source": a, "target": b, "label": l, "mode": m} for a, b, l, m in EDGES],
            "note": "Logical grouping of the real nodes and tools. Only LLM-assisted components use a language model, and none selects tools or acts autonomously. MCP is a transport boundary, not an agent."}
