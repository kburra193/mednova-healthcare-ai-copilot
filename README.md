# MedNova Healthcare AI Operations Copilot (Revenue Cycle Multi-Agent System)

> **Status:** Phase 1 (full-stack foundation) is implemented and approved. Phase 0 documentation is commit `28ef0fe`. Phase 2 has not started.
>
> This is a learning project, **not production-ready**. It has no authentication, is read-only, and runs only on a local machine with synthetic data.

## Purpose

This is a hands-on learning project. We act as a Senior AI Engineering Consultant designing an enterprise **multi-agent AI system** for the revenue cycle (RCM) operations of **MedNova Health**, a **fictional** five-hospital network. The focus is claim denial management: understanding why claims are denied, finding the applicable payer policy, and drafting appeals, with humans approving the output.

## Ground Rules

- **Synthetic data only.** MedNova Health, its people, payers, patients and claims are all fictional. No real PHI or PII will be used at any point.
- **One phase at a time.** Each phase is finished, reviewed and understood before the next begins.
- **All figures are assumptions.** Numbers in the docs are working assumptions to be validated in discovery. They are not facts.
- **Human in the loop.** Nothing is submitted to a payer without human approval.
- **No invented results.** Targets are labelled *proposed*, and measurements are labelled *measured* only when they exist.
- **Simulated and planned are labelled.** Epic Clarity, Snowflake, SharePoint, Qlik and ServiceNow are **simulated** (and not yet built). The AWS deployment is **proposed** and not provisioned.

## Fictional Client Assumptions

| Assumption | Value |
|---|---|
| Hospitals | 5 (fictional) |
| Monthly insurance claims | 50,000 per month (**enterprise assumption**) |
| Monthly denied claims | ~5,000 per month (about 10%) |
| Revenue cycle analysts | 25 |

See [docs/01-client-profile.md](docs/01-client-profile.md).

> **Enterprise assumption vs. demonstration dataset.** The fictional enterprise is *assumed* to handle **50,000 claims every month** (about 600,000 a year). The local demonstration database is **much smaller**: **50,000 claims in total, spread over 12 months** (about 4,100 a month), roughly 1/12 of the assumed annual volume. It is a development-sized sample. Dashboard totals describe this sample, not the assumed enterprise. The generator can create more with `--claims`.

## What Phase 1 Delivers

A working full-stack foundation: a reproducible synthetic claims database, a read-only REST API and an operations dashboard.

| Component | Technology (versions verified in Phase 1) |
|---|---|
| Frontend | React 19, TypeScript, Vite 8, React Router, Recharts |
| Backend | Python 3.14, FastAPI, SQLAlchemy 2, Pydantic 2 |
| Database | SQLite (generated locally, never committed) |
| Backend tests | pytest (56 tests) |

### Implemented vs. planned

| Feature | Status |
|---|---|
| Synthetic demonstration dataset: 50,000 claims over 12 months, 5 hospitals, 6 payers, ~10% denied, fixed seed | **Implemented** |
| Pre-submission features kept separate from outcomes (leakage control) | **Implemented** |
| FastAPI: health, KPIs, denials by hospital / reason / month, claims explorer, claim detail | **Implemented** |
| Consistent error format, input validation, restricted CORS | **Implemented** |
| Dashboard, claims table (search, filters, sort, pagination), claim detail | **Implemented** |
| Loading, empty and error states, responsive layout | **Implemented** |
| Authentication / roles, writes, audit log | Planned (Phase 8, not built) |
| Pre-submission denial risk prediction (XGBoost) | Planned (Phase 2, not built) |
| LLMs, RAG, payer policy search (Phase 3), LangGraph agents (Phase 4), MCP (Phase 5) | Planned (not built) |
| Appeal drafting (Phase 4), human approval workflow (Phase 6) | Planned (not built) |
| Simulated Epic Clarity / Snowflake / SharePoint / Qlik / ServiceNow | Planned (Phase 6, not built) |
| Frontend automated tests (Phases 7 and 10), Docker (Phase 9), CI/CD (Phase 10), AWS design (Phase 11) | Planned (not built) |

## Windows Setup

**Prerequisites:** Python 3.11+ (verified on 3.14.2), Node.js 20+ (verified on 26.14.0) and npm. Commands are for PowerShell, starting in the project root.

### 1. Backend: install and initialise the database

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m scripts.init_db --reset
```

If script execution is blocked, run `Set-ExecutionPolicy -Scope Process Bypass` first.

`init_db` creates `backend/data/mednova.db` and takes about 8 seconds. Options: `--claims N` (default 50000), `--seed N` (default 42), `--reset` (drop and rebuild; required if the database already exists). Without the flags it refuses to overwrite an existing database.

### 2. Start the backend (terminal 1)

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --port 8000
```

API: http://localhost:8000 · Interactive docs: http://localhost:8000/docs

### 3. Start the frontend (terminal 2)

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. The top bar shows "API connected" when the backend is reachable.

### 4. Tests and build

```powershell
# Backend (from backend/, venv active)
pytest

# Frontend production build + type check (from frontend/)
npm run build
```

### Configuration (optional)

Defaults work with no configuration. Copy [backend/.env.example](backend/.env.example) to `backend/.env` to change the database path or allowed CORS origins, and [frontend/.env.example](frontend/.env.example) to `frontend/.env` to change the API URL. No secrets are used in Phase 1.

## API Endpoints

Base URL `http://localhost:8000`. All endpoints are `GET` and read-only. Money is USD with two decimals. Dashboard endpoints accept the same filters as the claims list (below).

| Endpoint | Description |
|---|---|
| `/health` or `/api/v1/health` | Application and database status, claim count |
| `/api/v1/dashboard/summary` | KPIs: totals, paid/denied/pending, denial rates, billed/denied/paid dollars, denials without authorization |
| `/api/v1/dashboard/denials-by-hospital` | Claims, denials, denial rate and denied dollars per hospital |
| `/api/v1/dashboard/denials-by-reason` | Denials per reason with share and dollars (sorted by count) |
| `/api/v1/dashboard/denials-by-month` | Monthly denial trend by submission month |
| `/api/v1/claims` | Claims explorer (see below) |
| `/api/v1/claims/{claim_id}` | One claim, as `submission_features` and `outcome` blocks. ID format `CLM-0000001` |
| `/api/v1/reference/filters` | Hospitals, payers, statuses, reasons and date range for filter dropdowns |

**`/api/v1/claims` query parameters:** `search` (claim ID, patient ID or procedure code), `hospital_id` (`H01`–`H05`), `payer_id` (`P01`–`P06`), `status` (`PAID`/`DENIED`/`PENDING`), `denial_reason`, `authorization_status`, `date_from`, `date_to`, `min_amount`, `max_amount` (USD), `sort_by` (`claim_id`, `submission_date`, `billed_amount`, `hospital`, `payer`, `status`), `sort_dir` (`asc`/`desc`), `page` (≥1), `page_size` (1–100, default 25).

**Status codes:** `200` success · `404` unknown claim ID or route · `405` wrong method · `422` invalid parameter (malformed claim ID, bad enum, `page_size` > 100, `date_from` after `date_to`) · `500` unexpected error.

**Error format (all errors):**
```json
{"error": {"code": "claim_not_found", "message": "Claim CLM-9999999 was not found.", "details": null}}
```

**CORS:** only `http://localhost:5173` and `http://127.0.0.1:5173`, `GET`/`OPTIONS` only, no credentials. Change with `MEDNOVA_CORS_ORIGINS`.

## Phase 1 Verification Results

Measured on the development machine (Windows 11, Python 3.14.2, Node 26.14.0) on 2026-12-21.

| Check | Result |
|---|---|
| Backend tests (`pytest`) | **56 passed, 0 failed** (9 s on a quiet machine, 40 s on a later run) |
| Frontend production build (`npm run build`: `tsc` + Vite) | **Succeeded**, no type errors. Largest bundle 447 kB (125 kB gzip), dashboard charts loaded on demand |
| Dataset size | 50,000 claims, 5 hospitals, 6 payers, 24 procedures, 8 denial reasons |
| Denied claims | **5,045 (10.09% of all claims; 10.30% of adjudicated)**. Paid 43,951, pending 1,004 |
| Dashboard vs. database | KPIs, hospital, reason and monthly totals reconcile with independent raw SQL in tests |
| Reproducibility | Same seed gives identical data (tested); a different seed does not |
| Backend + frontend integration | Both ran together. Headless Microsoft Edge loaded the dashboard, claims explorer, claim detail, empty state, not-found state and API-down state, with live data fetched cross-origin (so CORS works) |
| Responsive layout | Checked visually at 1440 px and 500 px wide |

What the tests cover: record counts and denial rate, data consistency constraints, absence of outcome columns in feature tables, indexes, dashboard reconciliation, filtering, sorting, pagination (including beyond the last page), invalid parameters, malformed and unknown claim IDs, SQL-injection-style search text, error format and CORS allow/deny.

**Not verified / limitations:**
- There are **no automated frontend tests**. The UI was checked by a scripted browser load and by viewing screenshots, which is manual verification. Interactions such as typing in search and clicking sort headers were not exercised by an automated test.
- Only Microsoft Edge was used, and only at two widths.
- No load or performance testing. No security review. No accessibility audit beyond basic semantics.
- Results describe synthetic data only.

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
| [docs/10-synthetic-data-assumptions.md](docs/10-synthetic-data-assumptions.md) | Phase 1 data-generation assumptions, units, leakage control |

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

Details and exit checks are in [docs/08-implementation-plan.md](docs/08-implementation-plan.md), which uses the same phase numbers.

| Phase | Focus | Status |
|---|---|---|
| 0 | Documentation and discovery | Complete (commit `28ef0fe`) |
| 1 | Full-stack foundation: synthetic data, FastAPI + SQLite, React dashboard | **Implemented** |
| 2 | Pre-submission denial risk prediction (XGBoost) | Not started |
| 3 | Ollama, local embeddings, ChromaDB RAG | Not started |
| 4 | LangGraph agents | Not started |
| 5 | MCP tool layer | Not started |
| 6 | Human approval and simulated integrations (incl. ServiceNow) | Not started |
| 7 | Evaluation harness | Not started |
| 8 | Security hardening and observability | Not started |
| 9 | Docker | Not started |
| 10 | CI/CD | Not started |
| 11 | Optional AWS design validation | Not started |

The planned ML use case is **pre-submission denial risk prediction**: estimate the probability that a claim will be denied *before* it is submitted, using only pre-submission features. It does not predict appeal success, because the dataset has no appeal history.

## Project Layout

```
01-healthcare-revenue-cycle/
├── README.md
├── backend/
│   ├── app/
│   │   ├── main.py, config.py, database.py, models.py, schemas.py, errors.py, constants.py
│   │   ├── routers/        # health, dashboard, claims (+ shared query dependencies)
│   │   ├── services/       # dashboard and claims queries
│   │   └── synthetic/      # reference data + seeded generator
│   ├── scripts/init_db.py  # database initialisation CLI
│   ├── tests/              # pytest suite
│   ├── requirements.txt, pytest.ini, .env.example
│   └── data/               # generated SQLite file (git-ignored)
├── frontend/
│   ├── src/ (api/, components/, pages/, styles/)
│   ├── package.json, vite.config.ts, tsconfig.json, .env.example
└── docs/                   # 01–10
```
