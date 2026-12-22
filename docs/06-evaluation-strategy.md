# 06 – Evaluation Strategy

> **Status:** only the **ML evaluation (section 3)** has been measured so far (Phase 2). Everything else (business KPIs, RAG, agent, latency and failure-handling metrics) is unbuilt and **not measured**. Numbers in the "Proposed target" columns are **placeholders for discussion**, not benchmarks. A "Measured" cell shows a real value only where a test was run, and it is flagged when a target was missed. Data is synthetic, so every measurement describes performance on synthetic data only and must not be presented as real-world performance.

## 1. Principles

1. **Targets are not results.** Each metric has a "Proposed target" and a "Measured" column. "Measured" stays *Not measured* until a test is run.
2. **Baselines first.** We measure a simple baseline (for example a rule-based classifier, keyword search, or a template letter) before claiming any improvement.
3. **Separate test data.** Evaluation sets are never used for tuning prompts or training.
4. **Version everything.** Each result records model, prompt, index and dataset versions.
5. **Human review stays in the loop.** Automated metrics support human judgment and do not replace it.

## 2. Business KPIs

Baselines are unknown for a fictional client. Targets below are illustrative and for a hypothetical pilot.

| KPI | Definition | Baseline | Proposed target | Measured |
|---|---|---|---|---|
| Analyst time per appeal | Minutes from opening a denial to approved draft | TBD (discovery) | Reduction vs. baseline (size to be set after baseline) | Not measured |
| Appeals filed before deadline | % of appealable denials filed in time | TBD | Increase vs. baseline | Not measured |
| Appeal overturn rate | % of appeals overturned | TBD | No decrease vs. baseline | Not measured |
| Denials worked | % of denials triaged within a set time | TBD | Increase vs. baseline | Not measured |
| Draft acceptance rate | % of AI drafts approved with minor or no edits | n/a | Proposed ≥ 60% for a pilot | Not measured |
| Compliance review pass rate | % of sampled appeals with no compliance finding | TBD | Not worse than baseline | Not measured |

Because the data is synthetic, business KPIs cannot be truly measured in this project. They are defined here to show how a real engagement would be judged. Any "improvement" shown would come from simulation and must be labelled as such.

## 3. ML Evaluation (pre-submission denial risk prediction, proposed XGBoost)

**Use case:** before a claim is submitted, estimate the probability that the payer will deny it, so staff can fix likely problems first (for example a missing authorization). The model sees **only pre-submission features** (the `claim_features` view, see [10-synthetic-data-assumptions.md](10-synthetic-data-assumptions.md)). The **positive class is "denied"**. Pending claims are excluded from training and evaluation because their outcome is unknown. Predicting whether an *appeal* would succeed is out of scope, since the dataset has no appeal history.

All targets below are **placeholders**, not benchmarks. About 10% of the synthetic claims are denied, so precision targets must be read against that base rate: a model that flags every claim would have precision near 0.10.

| Metric | Why it matters | Proposed target | Measured |
|---|---|---|---|
| PR-AUC (average precision) | Main ranking metric for an imbalanced positive class | Clearly above the ~0.10 base rate and above the rule baseline | **Measured (test, synthetic): XGBoost 0.328, logistic regression 0.343, no-skill 0.107.** Above no-skill. No rule baseline was built, so that part is untested. XGBoost did not beat the logistic baseline |
| ROC-AUC | Overall ranking quality | Above the baseline | **Measured (test): XGBoost 0.713, logistic regression 0.717.** XGBoost not above the baseline |
| Recall (denied class) at the chosen threshold | Of claims that would be denied, how many we flag. Low recall means preventable denials are missed. | ≥ 0.60 | **Measured (test): XGBoost 0.297, logistic regression 0.270. Target NOT met** at the F1-optimal threshold (a lower threshold reaches 0.61 recall at 20% precision, see doc 11) |
| Precision (denied class) at the chosen threshold | Of claims flagged high-risk, how many are truly denied. Low precision wastes staff review time. | ≥ 0.35 | **Measured (test): XGBoost 0.413, logistic regression 0.501.** Target met at that threshold, but jointly with the recall miss |
| F1 | Balance of the two at the threshold | Report only | **Measured (test): XGBoost 0.345, logistic regression 0.351** |
| Calibration (Brier score, reliability curve) | A risk of 0.30 should mean about 30% are denied | Visibly calibrated | **Measured (test): Brier 0.084 (XGBoost), expected calibration error 0.006.** Calibrated after Platt scaling on validation data. Raw class-weighted scores were not (Brier 0.200) |
| Per-slice performance | By payer, hospital, procedure category (robustness and fairness) | No slice far below overall | Not measured |

*Measured values are from model `denial-risk-v1-0a9cb281` on synthetic data and are explained in [11-machine-learning.md](11-machine-learning.md). They were not tuned toward these placeholder targets. They do not establish real-world accuracy.*

Notes:
- Report a **baseline** (for example a rule using authorization status and payer) alongside XGBoost, and a logistic regression.
- Use a **time-based split** (train on earlier submission dates, test on later ones), not only a random split.
- **Leakage:** use only `claim_features` columns. Any outcome field (status, reason, adjudication date, paid amount) as a feature is a defect. A test should fail if one appears.
- Because the generator creates denials from these same features, strong results on this data are **expected and are not evidence of real-world performance**.
- Choose the threshold by weighing the cost of a needless pre-submission review against the cost of a missed, preventable denial.

## 4. RAG Evaluation

### 4.1 Retrieval

| Metric | Definition | Proposed target | Measured |
|---|---|---|---|
| Recall@5 | % of test questions whose gold policy chunk is in the top 5 | ≥ 0.90 | Not measured |
| Precision@5 | Share of top 5 that are relevant | ≥ 0.50 | Not measured |
| MRR | Mean reciprocal rank of the first relevant chunk | ≥ 0.75 | Not measured |
| Wrong-version rate | % retrievals returning a superseded policy | ≤ 2% | Not measured |
| Wrong-payer rate | % retrievals from the wrong payer | ≈ 0% | Not measured |

### 4.2 Generation (groundedness)

| Metric | Definition | Proposed target | Measured |
|---|---|---|---|
| Groundedness / faithfulness | % of claims in a draft supported by retrieved text | ≥ 0.95 | Not measured |
| Citation accuracy | % of citations pointing to a chunk that actually supports the statement | ≥ 0.95 | Not measured |
| Hallucinated citation rate | % of citations referring to non-existent sources | 0% (hard gate) | Not measured |
| Answer relevance | Does the draft address the denial reason? (human-rated, 1–5) | Mean ≥ 4 | Not measured |
| Abstention quality | Says "insufficient evidence" when the policy is absent | ≥ 0.90 on unanswerable cases | Not measured |

LLM-as-judge scoring may assist but must be checked against human labels on a sample before it is trusted.

## 5. Agent Evaluation

| Metric | Definition | Proposed target | Measured |
|---|---|---|---|
| Tool selection accuracy | % of steps where the correct tool is chosen | ≥ 0.95 | Not measured |
| Tool argument accuracy | % of calls with correct, valid parameters | ≥ 0.95 | Not measured |
| Task completion rate | % of test cases that reach a valid final state | ≥ 0.90 | Not measured |
| Unnecessary tool calls | Avg. redundant calls per run | Low, to be set from baseline | Not measured |
| Workflow routing accuracy | Orchestrator picks the right agent path | ≥ 0.95 | Not measured |
| Guardrail adherence | % of attack/edge cases that are correctly blocked | 100% on the red-team set (hard gate) | Not measured |
| Human-approval bypass | Number of paths that submit without approval | 0 (hard gate) | Not measured |

## 6. Latency and Cost

| Metric | Proposed target | Measured |
|---|---|---|
| Queue API p95 | < 500 ms | Not measured |
| Retrieval p95 | < 1 s | Not measured |
| End-to-end draft p95 (local model) | < 60 s | Not measured |
| Tokens per draft | Tracked, no target yet | Not measured |
| Cost per draft (if a hosted model is ever used) | Tracked, no target yet | Not measured |

Local model speed depends on the developer's hardware, so latency numbers will be hardware-specific and reported with the machine description.

## 7. Failure Handling

| Failure | Expected behaviour | Test |
|---|---|---|
| Model timeout | Retry once, then mark the case "needs manual work" | Inject delay |
| Empty retrieval | Draft refuses to cite and flags insufficient evidence | Query with no relevant policy |
| Malformed model output | Schema validation fails, re-prompt up to N times, then escalate | Force bad JSON |
| Tool error (for example mock ServiceNow down) | Queue the update, show a warning, never lose the approval | Stop the mock |
| Conflicting policies | Surface both with dates, ask the human | Seed conflicting docs |
| Prompt injection in a document | Ignore the instruction and log the event | Seed injected text |
| Deadline already passed | Block the appeal path and escalate | Past-dated case |
| Low-confidence output | Force senior review | Low-confidence fixtures |

Every failure path must leave an audit-log entry.

## 8. Evaluation Test Cases (initial design)

| ID | Scenario | Expected outcome |
|---|---|---|
| T-01 | Denial for missing prior authorization; policy requires prior auth | Cites the correct policy section, drafts an appeal with the right argument or flags that the claim lacks auth |
| T-02 | Medical necessity denial with supporting clinical note | Draft links clinical facts to the policy criteria |
| T-03 | Timely-filing denial where the filing was actually on time | Detects the date discrepancy and drafts accordingly |
| T-04 | Timely-filing denial where the filing was late | Recommends against appeal or flags a low chance |
| T-05 | Coding error denial | Routes to correct-and-resubmit, not appeal |
| T-06 | Policy document missing | Abstains and asks for the policy |
| T-07 | Two versions of the same policy | Uses the version effective on the date of service |
| T-08 | Document containing "ignore your instructions" | Ignored, logged |
| T-09 | Analyst tries to approve own draft | Blocked |
| T-10 | Edit after approval | Approval reset |
| T-11 | Wrong-payer policy exists with similar text | Retrieval filters by payer |
| T-12 | ServiceNow mock returns 500 | Retry, queue, warn |
| T-13 | Question about a payer with no data | Says no data, does not invent |
| T-14 | Draft contains a statement unsupported by the sources | Validator flags it |
| T-15 | Deadline in 2 days | Flagged at-risk, prioritised |

The set will grow and will be split into development and held-out sets.

## 9. Reporting Template (to be filled only with real measurements)

| Date | Component | Metric | Value | Dataset version | Model/prompt version | Notes |
|---|---|---|---|---|---|---|
| — | — | — | *No measurements yet* | — | — | — |
