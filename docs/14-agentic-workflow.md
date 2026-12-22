# 14. Agentic Workflow with LangGraph (Phase 4)

Synthetic data only. Not production-ready. No real authentication: reviewers are simulated.

## 1. What this is (and is not)

A **LangGraph `StateGraph`** that investigates one claim by calling **typed tools** over the existing services (claims DB, ML model, SHAP, policy RAG, prediction history, review queue), drafts a **validated structured recommendation**, and, only when asked, files it as a **PENDING review** and **pauses** until a human decides.

It is **one workflow with conditional routing and a human gate**. It is not an autonomous multi-agent system: there is a single graph, one small LLM, and fixed tool-use paths per intent. The LLM never picks tools.

## 2. Who decides what

| Decision | Made by | Why |
|---|---|---|
| Intent of the request (7 classes) | **LLM**, JSON validated by Pydantic (`IntentResult`), confidence ≥ 0.5 | Free-text understanding |
| Fallback when the LLM is down, returns bad JSON or low confidence | **Keyword rules** (`rule_intent`) | A 1.5B model is unreliable; the run still works |
| Override: an explicit "recommend/submit" request cannot be downgraded by the LLM | **Rules** | Prevents silent loss of the requested action |
| Claim-id extraction, input limits, one claim per request, actor check | **Rules** | Security checks are never delegated |
| Which tools run for each intent, and in what order | **Rules** (graph edges) | Predictable, testable |
| Wording of summary, steps, missing information | **LLM**, Pydantic `LlmRecommendation` | Language task |
| Claim facts, probabilities, recorded outcome, policy text, citations' metadata | **Verified data** copied from tool outputs, never from the LLM | No invented facts |
| Citation validity, numbers/claim ids appearing in text, injection-like text | **Rules** (`validate_output`); one retry, then labelled rule-based fallback | Grounding |
| Proposed internal action | **Deterministic rule** (same as review creation) | Auditable |
| Whether any write happens | **Rules**: only if the caller set `submit_for_review=true` AND the recommendation passed validation AND evidence exists | The LLM cannot trigger writes |
| Approve / Reject / Needs Review | **A human** | The consequential gate |
| What happens after approval | **Rules**: open an internal work item | Nothing external |

## 3. Graph

`validate_input → classify_intent → (router) → fetch_claim → predict_risk (predict + SHAP) → retrieve_policies | investigate_policy → recommend → validate_output → [submit_review → human_approval (interrupt) → approved_action] → final_response`, plus `answer_policy` (policy Q&A through the Phase 3 RAG pipeline) and `review_status` branches.

| Intent | Path |
|---|---|
| GET_CLAIM | fetch_claim → final |
| PREDICT_RISK | fetch_claim → predict_risk → final |
| EXPLAIN_POLICY | answer_policy (Phase 3 RAG with its guards) → final |
| INVESTIGATE_DENIAL | fetch_claim → predict_risk → investigate_policy (Phase 3 read-only investigation) → final |
| REVIEW_RECOMMENDATION | fetch_claim → predict_risk → retrieve_policies → recommend → validate_output (≤1 retry) → [submit if requested] → final |
| REVIEW_STATUS | review_status → final |
| UNSUPPORTED / missing claim | final (refusal / clarification) |

**Limits:** recursion limit 25 (`MEDNOVA_AGENT_RECURSION_LIMIT`), at most 12 tool calls per invocation, 150 s tool time budget, one validation retry. A recursion-limit hit ends the run as `failed`.

**Failure handling:** invalid claim id → clean 404-style tool error → run `failed` with message; unavailable model → recommendation continues without a prediction (labelled), prediction-only requests fail; no policy evidence (or only quarantined, instruction-like passages) → **abstain, LLM not called**; tool failures are recorded per call; duplicate open review → `review_not_created` with the reason.

## 4. Tools (all typed; `GET /api/v1/agent/tools` lists schemas)

`get_claim_details`, `search_claims` (fixed filters, limit ≤ 10), `predict_denial_risk`, `explain_prediction`, `search_policies`, `investigate_claim_policy` are **read**. `save_prediction` and `create_review` are **write** and are refused (`write_not_permitted`) unless the `submit_review` node has enabled writes. `get_review_status` is read. Every call: input validated (`extra=forbid`, patterns on ids), output validated, latency and status recorded. There is no SQL tool and no tool that changes claims, outcomes or policies.

## 5. State and checkpoints

State is a typed dict (run id, question, intent, claim id, verified facts, prediction + model version, policy evidence, recommendation, proposed action, approval, tool calls, trace, errors, status). **Checkpoints** are written after every node by LangGraph's `SqliteSaver` to `backend/data/agent_checkpoints.db` (git-ignored), keyed by `thread_id = run_id`. A run can be inspected and resumed after a process restart (tested by dropping all cached graphs and re-opening the file).

Limitations:
- State must be JSON-serialisable; live objects (DB session, Ollama client) are re-attached per request and are not checkpointed.
- Tool-call budgets are per invocation (a resumed run gets a fresh budget).
- One SQLite connection guarded by a lock: fine for a demo, not for concurrent production use. No checkpoint retention/cleanup, no encryption.
- If the code changes between pause and resume, old checkpoints may not match the new graph.
- Tool-call records live in the checkpointed state, not in a separate table.
- If the process dies mid-node, the node is re-executed on resume (writes are idempotent: `save_prediction` uses `agent-<run_id>` as idempotency key; reviews are one-per-prediction).

## 6. Human-in-the-loop

1. Request with `submit_for_review=true`.
2. After a validated recommendation, `submit_review` saves the prediction (original-claim) and creates a **PENDING** review through the existing writeback service (audited).
3. `human_approval` calls LangGraph `interrupt()`. The API returns the run id, the recommendation, citations, proposed action and the allowed decisions. Nothing else happens.
4. The human decides either in **Claims Review** or on the Agent page / `POST /agent/runs/{id}/resume` (`decision`, `actor_id`, `reason`). The latter goes through the same service as the UI (status-transition rules, version check, audit trail).
5. On resume, the graph **reads the review status from the database** (it does not trust the caller). `APPROVED` → `approved_action` opens an **internal work item** (`agent_work_items`); `REJECTED` / `NEEDS_REVIEW` → run ends with no action. Resuming while still PENDING returns 409.

"Approve" means a human agrees with the proposed internal action. It does not contact a payer, change a claim, or submit anything anywhere.

## 6.1 Business recommendation logic (claim stage)

The first version proposed "Routine submission" for a claim whose recorded outcome was DENIED. That rule is a *pre-submission* rule and is wrong for an already-adjudicated claim. The workflow now keeps three things apart and decides the action deterministically (`app/agent/business.py`):

| Claim stage (from the recorded status) | Proposed internal action | Review submission |
|---|---|---|
| EXISTING_DENIAL | Chosen from the recorded denial reason code (e.g. MED_NECESSITY → investigate the medical-necessity denial against payer criteria and decide whether to appeal; AUTH_MISSING → confirm whether an authorization existed, check the retrospective-authorization and appeal policy) | allowed |
| PENDING_CLAIM | Monitor adjudication and follow up if no response in the filing window (plus advance documentation prep if the model estimate is HIGH) | allowed |
| PAID_CLAIM | No corrective action | **refused** by rule (`review_not_created`), no write |

The recorded outcome, the model estimate ("pre-submission risk, not an outcome") and the proposed action are separate fields in the response and UI. The review queue still stores its own pre-submission rule action; it is shown only as "pre-submission rule", not as this action. The LLM is told the claim stage and recorded outcome and asked not to give pre-submission advice, but the action itself never comes from the LLM. The action wording is a fixed table of generic steps: it is not a coding or legal judgment.

## 6.2 Workflow visualization

* **Topology** comes from the compiled graph: `GET /api/v1/agent/graph` returns `build_graph().get_graph()` nodes and edges (with a `conditional` flag), plus per-node purpose and decision source from a metadata table. A test asserts the metadata keys equal the compiled node set, so no node can be invented.
* **Execution overlay** (`GET /agent/runs/{id}` → `execution`) is derived from the recorded trace and tool-call records: node status (not executed, completed, failed, awaiting human, skipped), the path actually taken, per-node events, tool calls (validated input, truncated output, latency, error).
* **State** (`state`) and **state history** (`GET /agent/runs/{id}/state-history`) come from the persisted LangGraph checkpoints (`get_state_history`): which keys each step changed.
* **Not live.** The run endpoint is synchronous, so there are no in-flight events. The UI shows *completed-run replay* (a step-by-step replay of the recorded path) and says so; the "running" colour is defined but never shown. Real progress streaming (SSE/polling) is not built.
* UI tabs: Agent Copilot, Workflow Graph (React Flow with pan/zoom, fit-to-view, legend, node inspector, replay), Tool Execution, State Inspector, Run History (re-opens any stored run). The node inspector shows only validated inputs/outputs, never model reasoning or credentials.

Architecture:

```mermaid
flowchart TD
  S([START]) --> V[validate_input · rules]
  V -->|invalid| F
  V --> C[classify_intent · LLM + rule fallback]
  C -->|policy question| AP[answer_policy · LLM via RAG] --> F
  C -->|review status| RS[review_status · tool] --> F
  C -->|claim intents| FC[fetch_claim · tool]
  C -->|unsupported / no claim| F[final_response · rules]
  FC --> PR[predict_risk · tool]
  PR -->|predict only / failed| F
  PR -->|investigate| IP[investigate_policy · tool] --> F
  PR -->|recommend| RP[retrieve_policies · tool] --> R[recommend · LLM]
  R --> VO[validate_output · rules]
  VO -->|retry once| R
  VO -->|not submitting / ineligible / no evidence| F
  VO -->|submit requested| SR[submit_review · rules, writes] --> H{{human_approval · interrupt}}
  H -->|APPROVED| AA[approved_action · internal work item] --> F
  H -->|REJECTED / NEEDS_REVIEW| F
  F --> E([END])
```

## 7. API and UI

`POST /api/v1/agent/runs`, `GET /agent/runs`, `GET /agent/runs/{id}`, `POST /agent/runs/{id}/resume`, `GET /agent/tools`. UI: **Agent Workflow** (`/agent`): request box, demo scenario, submit checkbox, recommendation, trace labelled by who decided each step, tool-call table, approval panel.

## 8. Verification (initial)

Automated (`backend/tests/test_agent.py`, 30 tests): tool schemas/validation/budget/write-gating, intent rules and fallback, LLM-cannot-downgrade, invalid input, unsupported, invalid claim, invented citation/number → retry → fallback, no evidence → abstain without LLM call, quarantine of injection-like passages, model unavailable, pause/resume across a simulated restart, approve/reject/needs-review, decision taken in the review queue, duplicate open review, iteration limit, claim outcomes unchanged, API validation, existing endpoints, and one live end-to-end test.
**Caveat:** the graph-logic tests use a *scripted stand-in for the LLM* and canned policy passages. They prove the control logic, not the quality of the real model's wording. Real-model behaviour was checked by running the demo scenario once by hand (section 9) and by the live test.

## 9. Observed live run (CLM-0000356, real qwen2.5:1.5b + ChromaDB + XGBoost)

Intent via LLM, claim facts verified, XGBoost 13.4% (MEDIUM) vs recorded outcome DENIED (kept separate), four policy passages retrieved and cited, LLM draft passed validation, prediction saved, PENDING review created, graph paused. After simulating a process restart the run was still paused; resume without a decision returned 409; approving as `supervisor_01` opened one internal work item. Observations: the proposed action ("Routine submission") is a *pre-submission* rule and does not reflect that this synthetic claim was later denied; the model's summary was generic. Latency is dominated by local CPU inference (tens of seconds). This is one run, not an evaluation.

## 10. Honest limitations

Tiny model; wording quality is modest; validation catches invented citations/numbers but cannot prove a summary is correct; intent keywords are English-only heuristics; one claim per request; no authentication; single-node SQLite; not production-ready. Phase 5 (MCP) is not built.


## 11. Enhancement verification (business logic and visualization)

**Automated:** the full backend suite and `test_agent.py` (39 tests) pass; see the final report for the exact counts. New tests cover business actions per claim stage (denied, pending, paid), PAID claims refused for review, topology from the compiled graph (no invented nodes, conditional edges present), the topology endpoint, execution overlay for paused / rejected / approved runs, failed-tool and unsupported paths, state history order, and duplicate-action prevention (`approved_action` is idempotent per run, and `agent_work_items.run_id` is unique). Most graph-control tests use a scripted LLM substitute and canned policy passages; they verify control flow, not model quality.

**Live browser check** (headless Edge over the DevTools protocol, driving the production build against an isolated synthetic database and a separate checkpoint file; the script is kept outside the repository). Results are in the final report. This is a scripted check of the UI's behaviour, not a usability study.

**Unresolved limitations**
* Replay, not live progress; no streaming.
* The LLM's wording is generic; validation catches invented citations and numbers but not weak advice.
* The denial-action table is generic and not clinical or legal advice.
* The review queue's own `proposed_action` field still holds the pre-submission rule text for reviews created by the agent; the agent's action is carried in the review comment and the work item.
* Node tool time is the sum of tool-call latencies; LLM-node latency is shown in the trace text only.
* Graph layout is computed by a small layered algorithm; it is readable for 16 nodes but not tuned for larger graphs.
* Single-node SQLite checkpoints; synthetic reviewers; no authentication; not production-ready.


## 12. Review action consistency (fix)

Previously the review stored the pre-submission rule text while the Agent page showed the agent's business action. Now `create_review` accepts the validated proposed action and stores it as the review's `proposed_action`; the append-only `CREATED` audit event also records `[Proposed action under review: …]`. So the Agent page, the interrupt payload, the Claims Review page, the audit trail and the internal work item all carry the same text.

Guards:
* On resume, `human_approval` reads the review from the database and compares its action with the workflow's. A difference stops the run (`action_mismatch`, no work item).
* `approved_action` copies the **review's** action into the work item, and is skipped unless it equals the workflow's action.
* `create_review` for a prediction that already has a review holding a different action returns 409 `action_mismatch`; it never overwrites.
* Reviews created by the queue (no agent action) still use the pre-submission rule. Earlier reviews and work items (including those created before this fix) are untouched: nothing was rewritten.

Limitation: the review column is declared 200 characters (SQLite does not enforce it); a test asserts every denial action fits.

## 13. Agent Architecture Explorer

`GET /api/v1/agent/architecture` returns a logical architecture (14 components, 16 edges) shown in the **Agent Architecture** tab (React Flow, pan/zoom/fit, legend, component inspector). Component types: human, application, deterministic workflow engine, LLM-assisted component, deterministic specialist service, ML model, storage, local model runtime.

* This is a *logical grouping* of the real nodes and tools, not a second runtime. A test requires that every real graph node and every tool appears in exactly the components that list them, and that nothing else is referenced.
* Only one component uses a language model (Investigation and Recommendation, Qwen). It cannot call tools or write. The Claims, ML and Policy "specialists" are **deterministic services**, and the orchestrator's routing is deterministic code; none is presented as an autonomous agent.
* For a selected run, components whose real graph nodes ran (completed / failed / awaiting human) get a green outline; unused ones fade. Storage and runtime boxes are inferred from connected active components, not separately recorded.
* No LLM calls were added for this view.

```mermaid
flowchart TD
  U[Analyst] --> UI[React + FastAPI] --> O[Master Orchestrator · LangGraph]
  O --> C[Claims Specialist · service] --> DB[(SQLite)]
  O --> M[ML Specialist · service] --> MA[(Model artifacts)]
  O --> P[Policy Specialist · service] --> CH[(ChromaDB)]
  P --> OL[Ollama]
  O --> R[Recommendation · Qwen LLM-assisted] --> OL
  O --> G[Validation and Governance · rules] --> H[Human Approval] --> X[Internal Action Executor] --> DB
  G --> DB
```
