# 12 – Operational Writeback: Saved Predictions and Human Review (Phase 2 enhancement)

> **Status legend.** **Implemented** = built and tested in this repository. **Simulated** = stands in for something real (synthetic reviewers). **Planned** = not built.
> All data is synthetic. This is a learning project, not a production system.

## 1. What was added

| Area | Status |
|---|---|
| Both models (logistic regression and XGBoost) scored on the same validated input; `POST /ml/denial-risk/compare` | Implemented |
| Independent SHAP additivity check, global SHAP (seeded 600-claim test sample), beeswarm | Implemented |
| ROC / PR / calibration curves from held-out predictions (built from the saved model, no retraining) | Implemented |
| Saved predictions (`ml_prediction_runs`, `ml_prediction_results`), history, filters, CSV export, summary | Implemented |
| Human review queue, decisions, assignment, comments, append-only audit, KPIs | Implemented |
| Synthetic reviewer identities | **Simulated** |
| Authentication, server-enforced RBAC, SSO | **Planned (not implemented)** |
| LangGraph / MCP tools, LLMs, RAG, external ticketing, insurer contact | **Planned (not built, Phase 3+)** |

## 2. Model comparison methodology

Both models were trained on the same chronological 60/20/20 split (purged for outcome availability), with thresholds chosen by max-F1 on **validation only** and Platt calibration fitted on **validation only**. The test period is scored once. Curves and metrics on the page come from those saved test predictions; `build_extras` asserts that the ROC-AUC recomputed from the curve inputs equals the stored metric.

Measured on the 9,897-claim test period (1,062 denied; no-skill PR-AUC 0.107), model `denial-risk-v1-0a9cb281`:

| | Logistic regression | XGBoost |
|---|---|---|
| Decision threshold | 0.2432 | 0.1885 |
| Accuracy | 89.3% | 87.9% |
| Precision | 50.1% | 41.3% |
| Recall | 27.0% | 29.7% |
| F1 | 0.351 | 0.345 |
| ROC-AUC | 0.717 | 0.713 |
| PR-AUC | 0.343 | 0.328 |
| Brier (calibrated) | 0.0837 | 0.0840 |
| ECE | 0.0069 | 0.0059 |

**Conclusion (engineering, not marketing).** Logistic regression performed comparably or slightly better on ranking metrics. XGBoost did **not** outperform it. XGBoost remains the serving/demo model (native TreeSHAP, the architecture this project extends) and logistic regression is the baseline to beat; XGBoost was **not** chosen for being better. The proposed recall target of 0.60 was **missed** (0.297). Accuracy is nearly meaningless here: 89.3% of test claims are paid, so a model that flags nothing scores 89.3%.

## 3. SHAP concepts and integrity

* Values are TreeSHAP contributions in **log-odds before calibration**. They are not percentage points.
* Display: base value + sum of contributions = **raw model output** (log-odds); the **calibrated probability** is a separate, later step.
* Integrity: the raw output is computed independently with XGBoost `output_margin=True`, not as `base + sum`. Measured additivity error is about 3e-8 for one claim and at most 1.8e-6 over the 600-claim sample. An earlier test compared `base + sum` with itself; it was replaced by this independent check.
* Global importance (mean |SHAP|) is not XGBoost gain or permutation importance, and none of these are causal. Correlated features share credit.
* One-hot columns are summed back to the 15 original features. Beeswarm colour uses within-sample percentile for numeric features; categorical features are grey.

## 4. Persistence architecture

```
claims (1) ──< ml_prediction_runs (1) ──< ml_prediction_results   (one row per model: logistic_regression, xgboost)
                       │
                       └── (1:0..1) claim_reviews (1) ──< claim_review_audit   (append-only)
claims (1) ──< claim_reviews
```

* `ml_prediction_runs`: UUID `run_id`, unique `idempotency_key`, nullable `claim_id` FK, `prediction_type` (`ORIGINAL_CLAIM` / `WHAT_IF`), validated `input_snapshot` (JSON), `input_hash`, UTC `created_at`. Indexes on claim, created_at, type, hospital, payer.
* `ml_prediction_results`: `run_id` FK, model name and version, calibrated probability, risk class, threshold, latency, raw log-odds, SHAP JSON (XGBoost). `UNIQUE(run_id, model_name)`.
* **The server recomputes both models on save.** The request carries only the input, an optional claim id and an idempotency key. Unknown fields (for example a client-supplied probability) are rejected with 422.
* A run is `ORIGINAL_CLAIM` only if the input exactly equals the stored claim's features; otherwise `WHAT_IF`. The claim row is never changed.
* Run and both results are written in one transaction. Same key + same payload returns the existing run (`200`); same key + different payload returns `409`.
* Schema creation is idempotent (`python -m scripts.ensure_schema`, also run at API startup) and only creates missing tables, so the 50,000-claim database is preserved (verified by a table checksum test).

## 5. Review architecture and human-in-the-loop workflow

`claim_reviews` (`review_id`, `claim_id`, unique `prediction_run_id`, `review_status`, `reviewer_id`, `assigned_analyst_id`, `decision_reason`, `latest_comment`, `proposed_action`, timestamps, `record_version`) and `claim_review_audit` (`audit_id`, `review_id`, `actor_id`, `action_type`, previous/new status, previous/new assignee, `comment`, `review_version`, UTC time). SQLite triggers abort any `UPDATE` or `DELETE` on the audit table.

Workflow: save an original-claim prediction → **Submit for review** (or the explicit "Queue high-risk predictions" action) → analyst assigns, comments, and **Approve / Reject / Needs review** with a required reason → each step is an audit row → KPIs read from the database.

* **Meaning of approval.** Approving a recommendation records that an analyst agrees with the *proposed preventive action*. It is **not** an insurer approving a claim. Nothing is submitted, no payer is contacted, no payment or external ticket is created, and claims and outcomes are never modified. Analyst decisions are **not** confirmed denial labels and must not be used as training labels.
* **Transitions** (server-enforced): PENDING → APPROVED/REJECTED/NEEDS_REVIEW; NEEDS_REVIEW → APPROVED/REJECTED/PENDING; APPROVED/REJECTED → NEEDS_REVIEW only. Same-status changes are rejected (`invalid_transition`, 409).
* **Concurrency.** Every write sends `expected_version` and runs `UPDATE … WHERE record_version = :expected`; zero rows means `409 version_conflict` and no audit row is written. A test with 6 threads shows exactly one winner; removing the guard makes that test fail.
* **Duplicates.** One review per saved prediction (unique key, idempotent), and at most one open (PENDING/NEEDS_REVIEW) review per claim.
* **Auto-queue rule (deterministic, user-triggered).** Saved ORIGINAL_CLAIM predictions with XGBoost risk HIGH, no review for that prediction and no open review for the claim are created as **PENDING** (audit action `AUTO_ENQUEUED`). Nothing is ever auto-approved.
* **Proposed action rule (stored at creation, deterministic, not an LLM):** missing required authorization → obtain it; lag over filing limit → escalate; lag ≥ 80% of limit → submit promptly; XGBoost HIGH → coding/documentation review; else routine.
* **Simulated reviewers.** `analyst_01`–`analyst_06` and `supervisor_01`, labelled "Synthetic". IDs are validated against this list to catch typos only. There is **no authentication and no RBAC**; any client can act as any reviewer. Real identity must come from the identity provider in a later phase.
* KPI definition: *reviewed* = reviews whose status is not PENDING.

## 6. API (base `http://localhost:8000/api/v1`)

| Endpoint | Purpose |
|---|---|
| `POST /ml/denial-risk/compare` | Both models on one input, with difference, latency, thresholds, raw log-odds, XGBoost SHAP. Stores nothing |
| `GET /ml/denial-risk/curves` · `GET /ml/denial-risk/shap/global` | ROC/PR curve points; global SHAP + beeswarm data (`503 evaluation_artifact_missing` if not built) |
| `POST /predictions` | Save (body: `input`, optional `claim_id`, `idempotency_key`). `201` created, `200` replay |
| `GET /predictions` | History; filters `claim_id`, `prediction_type`, `risk_level`, `hospital_id`, `payer_id`, `date_from`, `date_to`, `reviewable`; `page`, `page_size` |
| `GET /predictions/{run_id}` · `/summary` · `/export.csv` | Detail with SHAP; counts, risk distribution, volume; CSV (max 10,000 rows) |
| `POST /reviews` | Submit a saved ORIGINAL_CLAIM prediction (idempotent) |
| `POST /reviews/enqueue-high-risk` | Apply the documented rule |
| `GET /reviews` | Queue; filters `hospital_id`, `payer_id`, `risk_level`, `status`, `assignee` (or `unassigned`), `claim_id`; pagination |
| `GET /reviews/{id}` · `/audit` · `/summary` · `/reviewers` | Detail with prediction and decisions; audit events; KPIs and chart data; synthetic identities |
| `POST /reviews/{id}/status` · `/assignment` · `/comments` | Writes. Body includes `expected_version`, `actor_id`; status needs `new_status` + `reason`; comment needs `comment` (≥ 3 chars) |

Errors use the standard envelope. Codes: `validation_error` 422, `unknown_reviewer` 422, `not_reviewable` 422, `claim_not_found` / `prediction_not_found` / `review_not_found` 404, `version_conflict` / `invalid_transition` / `duplicate_open_review` / `idempotency_conflict` 409, `model_not_available` 503. CORS allows only `localhost:5173`, methods `GET/POST/OPTIONS`.

## 7. Running it on Windows

```powershell
cd backend
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m scripts.init_db --reset        # only if no database yet (creates 50,000 claims)
.\.venv\Scripts\python.exe -m scripts.ensure_schema          # add prediction/review tables to an existing DB (safe to repeat)
.\.venv\Scripts\python.exe -m scripts.train_model            # model artifacts + curves + global SHAP (~20 s)
.\.venv\Scripts\python.exe -m scripts.build_eval_extras      # only to rebuild curves/SHAP for an existing model, no retraining
.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
# second terminal
cd frontend; npm.cmd install; npm.cmd run dev
```
**Restart the backend** after pulling this change; an old process keeps serving old routes.

## 8. Future agent tool design (designed, NOT implemented)

The service functions are plain Python taking a `Session` and a `ModelService`, so future LangGraph/MCP tools can wrap them without going through HTTP:

| Future tool | Existing function |
|---|---|
| `predict_denial_risk` | `ModelService.predict` |
| `compare_model_predictions` | `ModelService.compare` |
| `get_prediction_history` | `predictions_service.list_predictions` |
| `get_prediction_explanation` | `predictions_service.detail` |
| `create_review` | `reviews_service.create_review` |
| `get_review_status` | `reviews_service.get_review` |
| `get_review_history` | `reviews_service.audit_history` |

Intended flow: an agent scores a claim and **recommends** an action by creating a review (PENDING) → the graph **pauses** → a human approves or rejects in Claims Review → the agent **reads** the decision (`get_review_status`) → only if `APPROVED` does it run an allowed action, with every step in the audit trail. Rejected or NEEDS_REVIEW means no action. This requires real authentication and RBAC first, and a separately designed, allow-listed action layer.

## 9. Implementation limitations

* Synthetic data and a weak model: recall target missed; do not infer real-world performance.
* No authentication/RBAC; any client can pose as any synthetic reviewer. No rate limiting.
* SQLite: single writer; fine for a demo, not for a multi-user deployment. Timestamps are naive UTC.
* Beeswarm uses a deterministic vertical jitter, not a true swarm layout. Numeric colour is a within-sample percentile.
* The CSV export is capped at 10,000 rows. History CSV applies the current filters.
* Review workflow does not change claims, so reviewing has no measured effect on denials yet.
* Frontend e2e checks were run with a scripted headless-Edge driver outside the repository; the repository's automated tests are backend-only.

## 10. STAR explanation

**Situation.** A hospital network wants fewer preventable denials, but a single risk score invites blind trust and gives analysts nowhere to record decisions. **Task.** Compare two models honestly, explain predictions without overstating them, and add a safe human-in-the-loop workflow. **Action.** Served both models on identical inputs; replaced a tautological SHAP check with an independent raw-output comparison; stored every saved prediction with its input snapshot and server-recomputed results; built a review queue with required reasons, versioned writes, transition rules and an append-only audit trail that cannot touch claims. **Result.** 123 backend tests pass; the logistic-regression baseline matched or beat XGBoost and the 0.60 recall target was missed, and the project reports both plainly; a concurrency test shows exactly one winner among six simultaneous edits.
