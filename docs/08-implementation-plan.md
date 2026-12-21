# 08 – Implementation Plan

> **PROPOSED plan. Nothing is implemented.** We proceed **one phase at a time** and each phase needs explicit approval before it starts. Phase contents may change as we learn. No time estimates are given because we have no basis for them. All data is synthetic and all external systems are simulated.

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

| Phase | Name | Main outcome |
|---|---|---|
| 0 | Documentation and discovery | This documentation set (**current, awaiting approval**) |
| 1 | Project skeleton and synthetic data | Repo structure, generated claims, denials and policies |
| 2 | Backend API and database | FastAPI over SQLite, typed endpoints, tests |
| 3 | Frontend shell | React/TypeScript queue and case view against the API |
| 4 | ML denial/overturn model | XGBoost model with baseline and metrics |
| 5 | Local LLM and RAG | Ollama, local embeddings, ChromaDB, cited answers |
| 6 | Agents with LangGraph | Single-agent draft first, then supervisor and specialists |
| 7 | MCP tool layer | Claims, policy and ticket tools behind MCP |
| 8 | Human approval and simulated integrations | Approval workflow, mock ServiceNow, Qlik export, adapters |
| 9 | Evaluation harness | Automated test sets and reports |
| 10 | Security hardening and observability | RBAC, audit log, injection tests, tracing |
| 11 | Docker | Containerised, one-command local run |
| 12 | CI/CD | Automated lint, tests, evals, image build |
| 13 | Optional AWS design validation | Infrastructure as code written but only deployed if you choose |

## Phase Details

Each phase lists goals, deliverables and an exit check. "Exit check" is what we review together before moving on.

### Phase 1 – Project skeleton and synthetic data
- **Goals:** create the repo layout, tooling and a reproducible synthetic data generator.
- **Deliverables:** folder structure, dependency management, seeded generator for hospitals, payers, patients, claims, denials, synthetic policy documents, clinical notes, a data dictionary.
- **Exit check:** same seed gives the same data, and no real-looking identifiers exist. The dataset is clearly labelled synthetic.

### Phase 2 – Backend API and database
- **Goals:** serve data through typed endpoints.
- **Deliverables:** SQLite schema and migrations, FastAPI routes (denials, claims, payers), auth stub with roles, unit and API tests, OpenAPI docs.
- **Exit check:** tests pass and acceptance criteria AC-01 and AC-07 can be demonstrated.

### Phase 3 – Frontend shell
- **Goals:** a usable analyst interface without AI yet.
- **Deliverables:** work queue, case detail, role-aware navigation, generated API types, component tests.
- **Exit check:** an analyst can browse the queue and open a case.

### Phase 4 – ML model (XGBoost)
- **Goals:** learn the end-to-end ML workflow honestly.
- **Deliverables:** feature pipeline, baseline model, XGBoost model, precision/recall/PR-AUC/calibration report, model card stating the data is synthetic and the labels rule-generated, and an API endpoint for scoring.
- **Exit check:** metrics are recorded in the doc 06 template as *measured* values with the dataset version, and are not over-claimed.

### Phase 5 – Local LLM and RAG
- **Goals:** grounded, cited policy answers.
- **Deliverables:** Ollama setup, chunking and ingestion, ChromaDB index with metadata filters, retrieval endpoint, citation checker, retrieval metrics (Recall@5, MRR), groundedness check.
- **Exit check:** retrieval and groundedness are measured against the first test cases (T-01, T-06, T-07, T-11).

### Phase 6 – Agents with LangGraph
- **Goals:** build up in steps rather than all at once.
- **Deliverables:** (6a) one drafting workflow as a graph, (6b) add the validation agent, (6c) add claims, policy and denial analysis agents, (6d) add supervisor and orchestrator. State schema, bounded retries, checkpointing.
- **Exit check:** at each step we compare against the simpler previous version and keep the added complexity only if it improves measured results.

### Phase 7 – MCP tool layer
- **Goals:** move tools behind MCP with permissions and logging.
- **Deliverables:** MCP servers for claims queries, policy search and tickets, per-agent tool allow-lists, tool-call logging, tool accuracy tests.
- **Exit check:** agents work only through MCP tools, and an unauthorised tool call is refused.

### Phase 8 – Human approval and simulated integrations
- **Goals:** make the approval rules real.
- **Deliverables:** approval state machine (doc 07, section 4), separation of author and approver, mock ServiceNow service, simulated Qlik export, simulated Clarity/Snowflake/SharePoint adapters with failure modes.
- **Exit check:** AC-04, AC-05, AC-06 and AC-10 pass. Integration failure tests (T-12) pass.

### Phase 9 – Evaluation harness
- **Goals:** repeatable, versioned evaluation.
- **Deliverables:** test-case files, runner, report generator, held-out set, hard gates (zero hallucinated citations, zero approval bypass), regression comparison.
- **Exit check:** one command produces a report that fills the doc 06 reporting table with real measurements.

### Phase 10 – Security hardening and observability
- **Goals:** treat the system as if it handled sensitive data.
- **Deliverables:** RBAC enforcement, tamper-evident audit log, prompt-injection and red-team tests, secrets handling, tracing and metrics, structured logs.
- **Exit check:** security requirements SEC-01 to SEC-11 are each either demonstrated or explicitly listed as not met.

### Phase 11 – Docker
- **Goals:** reproducible local deployment.
- **Deliverables:** Dockerfiles, Docker Compose (API, UI, vector store, mock services, Ollama), documented one-command start.
- **Exit check:** a clean machine can run the stack from the README.

### Phase 12 – CI/CD
- **Goals:** automated quality gates.
- **Deliverables:** pipeline for lint, type checks, unit tests, evaluation smoke tests, dependency and image scanning, image build.
- **Exit check:** a deliberately broken change is caught by the pipeline.

### Phase 13 – Optional AWS design validation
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
