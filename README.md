# MedNova Healthcare AI Operations Copilot (Revenue Cycle Multi-Agent System)

> **Status:** Phase 0 – Documentation and discovery only. **No application code exists yet.** Awaiting approval before Phase 1.

## Purpose

This is a hands-on learning project. We act as a Senior AI Engineering Consultant designing an enterprise **multi-agent AI system** for the revenue cycle (RCM) operations of **MedNova Health**, a **fictional** five-hospital network. The focus is claim denial management: understanding why claims are denied, finding the applicable payer policy, and drafting appeals, with humans approving the output.

## Ground Rules

- **Synthetic data only.** MedNova Health, its people, payers, patients and claims are all fictional. No real PHI or PII will be used at any point.
- **One phase at a time.** Each phase is finished, reviewed and understood before the next begins.
- **All figures are assumptions.** Numbers in the docs are working assumptions to be validated in discovery. They are not facts.
- **Human in the loop.** Nothing is submitted to a payer without human approval.
- **No invented results.** Targets are labelled *proposed*, and measurements are labelled *measured* only when they exist. Today there are none.
- **Simulated and planned are labelled.** Epic Clarity, Snowflake, SharePoint, Qlik and ServiceNow are **simulated**. The AWS deployment is **proposed** and not provisioned.

## Fictional Client Assumptions

| Assumption | Value |
|---|---|
| Hospitals | 5 (fictional) |
| Monthly insurance claims | 50,000 |
| Monthly denied claims | ~5,000 (about 10%) |
| Revenue cycle analysts | 25 |

See [docs/01-client-profile.md](docs/01-client-profile.md).

## Documentation Index

| Doc | Description |
|---|---|
| [docs/01-client-profile.md](docs/01-client-profile.md) | Who MedNova Health is, with assumed scale figures |
| [docs/02-business-problem.md](docs/02-business-problem.md) | Current workflow, stakeholders, pain points |
| [docs/03-discovery-questions.md](docs/03-discovery-questions.md) | Questions to validate assumptions and shape scope |
| [docs/04-requirements.md](docs/04-requirements.md) | Functional and non-functional requirements, roles, acceptance criteria, human approval, security |
| [docs/05-data-integration.md](docs/05-data-integration.md) | Claims data, payer policies, SQL, APIs, RAG, MCP, simulated enterprise integrations |
| [docs/06-evaluation-strategy.md](docs/06-evaluation-strategy.md) | KPIs, ML, RAG and agent metrics, failure handling, test cases (targets vs. measured) |
| [docs/07-architecture.md](docs/07-architecture.md) | Mermaid diagrams, proposed AWS deployment, architecture decisions and trade-offs |
| [docs/08-implementation-plan.md](docs/08-implementation-plan.md) | Incremental phases from skeleton to CI/CD |
| [docs/09-interview-star-guide.md](docs/09-interview-star-guide.md) | Beginner-friendly STAR study guide and interview Q&A |

## Proposed Technology Stack (nothing installed yet)

| Area | Proposed choice |
|---|---|
| Frontend | React, TypeScript |
| Backend | Python, FastAPI |
| Structured data | SQLite (synthetic) |
| ML | XGBoost |
| LLM runtime | Ollama (local models) |
| Embeddings / vector store | Local embeddings, ChromaDB |
| Agent orchestration | LangGraph |
| Tool protocol | MCP |
| Simulated integrations | Epic Clarity, Snowflake, SharePoint, Qlik, ServiceNow (all simulated) |
| Packaging and delivery | Docker, CI/CD (GitHub Actions proposed) |
| Cloud (design only) | AWS, not deployed |

## Target Architecture (eventual, not built)

| Layer | Component |
|---|---|
| Coordination | Master Orchestrator |
| Domain | Healthcare Domain Supervisor |
| Specialist agents | Claims, Payer Policy, Denial Analysis, Appeal Drafting, Validation |
| Governance | Human Approval workflow |
| Platform | Enterprise integrations, Observability, Security |

Diagrams are in [docs/07-architecture.md](docs/07-architecture.md). The design is a hypothesis, and we will test it against simpler baselines.

## Implementation Roadmap (proposed)

Details and exit checks are in [docs/08-implementation-plan.md](docs/08-implementation-plan.md).

| Phase | Focus | Status |
|---|---|---|
| 0 | Documentation and discovery | **Complete, awaiting approval** |
| 1 | Project skeleton and synthetic data | Not started |
| 2 | FastAPI backend and SQLite | Not started |
| 3 | React + TypeScript frontend shell | Not started |
| 4 | XGBoost overturn model | Not started |
| 5 | Ollama, local embeddings, ChromaDB RAG | Not started |
| 6 | LangGraph agents | Not started |
| 7 | MCP tool layer | Not started |
| 8 | Human approval and simulated integrations (incl. ServiceNow) | Not started |
| 9 | Evaluation harness | Not started |
| 10 | Security hardening and observability | Not started |
| 11 | Docker | Not started |
| 12 | CI/CD | Not started |
| 13 | Optional AWS design validation | Not started |

## Project Layout

```
01-healthcare-revenue-cycle/
├── README.md
└── docs/
    ├── 01-client-profile.md
    ├── 02-business-problem.md
    ├── 03-discovery-questions.md
    ├── 04-requirements.md
    ├── 05-data-integration.md
    ├── 06-evaluation-strategy.md
    ├── 07-architecture.md
    ├── 08-implementation-plan.md
    └── 09-interview-star-guide.md
```
