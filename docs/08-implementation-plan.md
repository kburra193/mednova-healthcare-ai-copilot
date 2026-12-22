# 08 – Implementation Plan

> **PROPOSED plan.** Phases 0, 1 and 2 are done; Phase 3 is implemented and awaits review. Phases 4 onward are **not implemented**. We proceed **one phase at a time** and each phase needs explicit approval before it starts. Phase contents may change as we learn. No time estimates are given because we have no basis for them. All data is synthetic and all external systems are simulated.

## Technology Stack (proposed)

| Area | Choice |
|---|---|
| Frontend | React + TypeScript |
| Backend | Python, FastAPI |
| Structured store | SQLite (SQLAlchemy for a later PostgreSQL path) |
| ML | XGBoost, scikit-learn |
| LLM runtime | Ollama (local) |
| Embeddings | Local embedding model |
| Vector store | ChromaDB |
| Orchestration | LangGraph |
| Tool protocol | MCP |
| Simulated ITSM | Mock ServiceNow-style service |
| Packaging | Docker, Docker Compose |
| CI/CD | GitHub Actions (proposed) |
| Testing | pytest, Vitest/Playwright (proposed) |

## Phase Overview

Numbering is the single source of truth used by the README. Phase 1 consolidates what an earlier draft of this plan split into three phases (skeleton and data, backend, frontend).

| Phase | Name | Main outcome | Status |
|---|---|---|---|
| 0 | Documentation and discovery | The documentation set in `docs/` | Complete (committed) |
| 1 | Full-stack foundation | Synthetic claims data, FastAPI + SQLite backend, React + TypeScript dashboard | Implemented |
| 2 | Pre-submission denial risk model | XGBoost model with baseline and metrics | Implemented, awaiting review (see [11-machine-learning.md](11-machine-learning.md)) |
| 3 | Local LLM and RAG | Ollama, local embeddings, ChromaDB, cited answers | Not started |
| 4 | Agents with LangGraph | Single-agent draft first, then supervisor and specialists | Not started |
| 5 | MCP tool layer | Claims, policy and ticket tools behind MCP | Not started |
| 6 | Human approval and simulated integrations | Approval workflow, mock ServiceNow, Qlik export, adapters | Not started |
| 7 | Evaluation harness | Automated test sets and reports | Not started |
| 8 | Security hardening and observability | RBAC, audit log, injection tests, tracing | Not started |
| 9 | Docker | Containerised, one-command local run | Not started |
| 10 | CI/CD | Automated lint, tests, evals, image build | Not started |
| 11 | Optional AWS design validation | Infrastructure as code written but only deployed if you choose | Not started |

## Phase Details

Each phase lists goals, deliverables and an exit check. "Exit check" is what we review together before moving on.

### Phase 1 – Full-stack foundation (implemented)
- **Goals:** a reproducible synthetic dataset, a typed read-only API and an operations dashboard, with no AI yet.
- **Delivered:** seeded generator (50,000 claims over 12 months, 5 hospitals, 6 payers), SQLite schema with separate pre-submission and outcome tables, FastAPI endpoints with validation and consistent errors, restricted CORS, React + TypeScript + Vite dashboard, claims explorer and claim detail, 56 backend tests, documented in the README and [10-synthetic-data-assumptions.md](10-synthetic-data-assumptions.md).
- **Not delivered (moved to later phases):** synthetic payer policy documents and clinical notes (Phase 3), authentication and roles (Phase 8), frontend automated tests (Phases 7 and 10), the work queue ranked by deadline (AC-07, Phase 6).
- **Exit check:** the README records measured verification results and their limits.

### Phase 2 – Pre-submission denial risk model (XGBoost) (implemented, awaiting review)
- **As built:** all deliverables below were delivered, plus a Denial Risk page in the frontend, per-prediction TreeSHAP explanations and Platt probability calibration. Measured results and the finding that XGBoost did not outperform the logistic baseline are in [11-machine-learning.md](11-machine-learning.md). The per-slice metrics listed in doc 06 were **not** built (deferred).
- **Use case:** estimate, before a claim is submitted, the probability that it will be denied. Appeal-success prediction is out of scope.
- **Goals:** learn the end-to-end ML workflow honestly, with no leakage.
- **Deliverables:** feature pipeline reading only the `claim_features` view, labels from `claim_outcomes` (pending claims excluded), time-based train/test split, baseline rule model and logistic regression, XGBoost model, PR-AUC / precision / recall / calibration report, per-slice metrics, a leakage test, a model card stating that the data is synthetic and the labels rule-generated, and an API endpoint for scoring.
- **Exit check:** metrics are recorded in the doc 06 template as *measured* values with the dataset version and are not over-claimed.

### Phase 3 – Local LLM and RAG (implemented, awaiting review)
- **As built:** Ollama (`qwen2.5:1.5b`, `all-minilm`), 17 fictional policies, section-aware chunking, ChromaDB with payer/category/effective-date filters, similarity threshold, citation/number/injection validation, read-only claim investigation, two React pages and a 20-question evaluation. Measured results and failures are in [13-rag-knowledge-base.md](13-rag-knowledge-base.md). MRR and the doc-06 test cases T-01/T-06/T-07/T-11 were not run as written; the evaluation used its own 20 questions.
- **Goals:** grounded, cited policy answers.
- **Deliverables:** Ollama setup, chunking and ingestion, ChromaDB index with metadata filters, retrieval endpoint, citation checker, retrieval metrics (Recall@5, MRR), groundedness check.
- **Exit check:** retrieval and groundedness are measured against the first test cases (T-01, T-06, T-07, T-11).

### Phase 4 – Agents with LangGraph
- **Status (as built):** implemented as a single LangGraph workflow with typed tools and a human gate rather than the supervisor/multi-agent plan below; see [docs/14-agentic-workflow.md](14-agentic-workflow.md). The 4a–4d split was not followed. Appeal drafting was not built.
- **Goals:** build up in steps rather than all at once.
- **Deliverables:** (4a) one drafting workflow as a graph, (4b) add the validation agent, (4c) add claims, policy and denial analysis agents, (4d) add supervisor and orchestrator. State schema, bounded retries, checkpointing.
- **Exit check:** at each step we compare against the simpler previous version and keep the added complexity only if it improves measured results.

### Phase 5 – MCP tool layer
- **Status (as built):** real stdio MCP server and client with seven read-only tools, MCP Integrations page and opt-in LangGraph use; see [docs/15-mcp-integration.md](15-mcp-integration.md). Per-agent allow-lists, ticket servers and a simulated ServiceNow connector were not built; tool accuracy tests are limited to protocol-level behaviour.
- **Goals:** move tools behind MCP with permissions and logging.
- **Deliverables:** MCP servers for claims queries, policy search and tickets, per-agent tool allow-lists, tool-call logging, tool accuracy tests.
- **Exit check:** agents work only through MCP tools, and an unauthorised tool call is refused.

### Phase 6 – Human approval and simulated integrations
- **Goals:** make the approval rules real.
- **Deliverables:** approval state machine (doc 07, section 4), separation of author and approver, mock ServiceNow service, simulated Qlik export, simulated Clarity/Snowflake/SharePoint adapters with failure modes.
- **Exit check:** AC-04, AC-05, AC-06 and AC-10 pass. Integration failure tests (T-12) pass.

### Phase 7 – Evaluation harness
- **Goals:** repeatable, versioned evaluation.
- **Deliverables:** test-case files, runner, report generator, held-out set, hard gates (zero hallucinated citations, zero approval bypass), regression comparison.
- **Exit check:** one command produces a report that fills the doc 06 reporting table with real measurements.

### Phase 8 – Security hardening and observability
- **Goals:** treat the system as if it handled sensitive data.
- **Deliverables:** RBAC enforcement, tamper-evident audit log, prompt-injection and red-team tests, secrets handling, tracing and metrics, structured logs.
- **Exit check:** security requirements SEC-01 to SEC-11 are each either demonstrated or explicitly listed as not met.

### Phase 9 – Docker
- **Goals:** reproducible local deployment.
- **Deliverables:** Dockerfiles, Docker Compose (API, UI, vector store, mock services, Ollama), documented one-command start.
- **Exit check:** a clean machine can run the stack from the README.

### Phase 10 – CI/CD
- **Goals:** automated quality gates.
- **Deliverables:** pipeline for lint, type checks, unit tests, evaluation smoke tests, dependency and image scanning, image build.
- **Exit check:** a deliberately broken change is caught by the pipeline.

### Phase 11 – Optional AWS design validation
- **Goals:** study the production path without necessarily spending money.
- **Deliverables:** infrastructure-as-code for the doc 07 deployment, cost estimate, security review notes. **Deployment happens only on your explicit decision.**
- **Exit check:** the design is reviewed. Whether we deploy is a separate decision.

## Working Agreements

- One phase at a time, and each phase ends with a summary and a request for approval.
- Every package installation is listed and approved before it happens.
- Every metric reported is either *proposed* or *measured*, never mixed.
- Simulated or planned features are labelled as such in code, docs and UI.
- Existing code is not changed or removed without being asked.

## Risks to the Plan

| Risk | Mitigation |
|---|---|
| Local LLM quality or speed is too low | Smaller scope, shorter prompts, document the limit, compare models |
| Synthetic data is too easy and gives misleading metrics | Add noise and hard cases, state the limits clearly |
| Multi-agent design adds cost without benefit | Build incrementally and compare against a simpler baseline |
| Scope grows | Fixed phases and exit checks, and we revisit scope at every approval |
