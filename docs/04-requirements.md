# 04 – Requirements

> **Fictional client, synthetic data only.** MedNova Health is invented. Volumes (5 hospitals, 50,000 claims/month, ~5,000 denials/month, 25 analysts) are **ASSUMPTIONS** from [01-client-profile.md](01-client-profile.md). All requirements are **PROPOSED** and nothing is built. Priority uses MoSCoW (Must / Should / Could).

## 1. Scope

**In scope (proposed):** a copilot that helps analysts work denied claims by triaging them, explaining the cause, finding relevant payer policy, drafting an appeal and validating it. A human approves every outbound appeal.

**Out of scope:** real PHI, real payer or EHR connections, automatic submission to payers, patient-facing features, and clinical decision support.

## 2. User Roles

| Role | Description | Key permissions |
|---|---|---|
| Revenue Cycle Analyst | Works denials daily (25 assumed) | View assigned denials, run copilot, edit drafts, submit for approval |
| Senior Analyst / Appeals Lead | Reviews and approves appeals | All analyst rights plus approve or reject appeals |
| Denials Manager | Oversees queue and team | View dashboards, reassign work, view audit logs |
| Compliance Officer | Audits AI use | Read-only access to audit logs and evaluation reports |
| Payer Policy Admin | Maintains policy documents | Upload, version and retire policy documents |
| Platform Admin | Runs the system | Configuration, user management (no appeal approval rights) |

## 3. Functional Requirements

| ID | Requirement | Priority |
|---|---|---|
| FR-01 | Ingest denied-claim records (structured) from the claims data source. | Must |
| FR-02 | Show a prioritised denial work queue, ranked by billed value and appeal deadline. | Must |
| FR-03 | **Pre-submission denial risk prediction:** before a claim is submitted, score its probability of being denied using an XGBoost model trained only on pre-submission features (the `claim_features` view), show the score with its top contributing factors, and flag high-risk claims for review. (Predicting appeal success is out of scope: no appeal history exists.) | Should |
| FR-04 | Classify each denial into a reason category (for example medical necessity, authorization, coding, eligibility, timely filing). | Must |
| FR-05 | Retrieve relevant payer policy passages for a denial and show citations (document, version, section). | Must |
| FR-06 | Generate a draft appeal letter grounded in claim facts and retrieved policy, with citations. | Must |
| FR-07 | Validate each draft: required fields present, citations exist in the retrieved sources, deadline not passed, no unsupported claims. | Must |
| FR-08 | Let the analyst edit the draft and see a diff against the generated version. | Should |
| FR-09 | Route validated drafts to a human approver before any submission step. | Must |
| FR-10 | Create and update a case/ticket in the (simulated) ITSM tool for each appeal. | Should |
| FR-11 | Provide a natural-language question interface over claims and denial data (for example "top denial reasons for Payer X last month"). | Could |
| FR-12 | Provide a dashboard of denial trends and copilot usage. | Should |
| FR-13 | Track appeal deadlines and flag at-risk cases. | Must |
| FR-14 | Record analyst feedback (accept, edit, reject) on every AI output for later evaluation. | Should |
| FR-15 | Explain, in plain language, why a case was prioritised or categorised as it was. | Should |
| FR-16 | Allow the policy admin to add or retire policy documents and re-index them. | Should |

## 4. Non-Functional Requirements (all targets are proposed)

| ID | Category | Requirement |
|---|---|---|
| NFR-01 | Performance | Queue page loads in under 2 s. Draft generation completes in under 60 s (p95) on the proposed local model setup. |
| NFR-02 | Scalability | Design for the assumed 5,000 denials/month. Handle a 3x spike without redesign. |
| NFR-03 | Availability | Proposed 99.5% during business hours for a production deployment (not applicable to the local learning build). |
| NFR-04 | Accuracy | Quality targets are set in [06-evaluation-strategy.md](06-evaluation-strategy.md). |
| NFR-05 | Explainability | Every AI output shows its inputs, sources and confidence. |
| NFR-06 | Auditability | Every AI call, tool call, human decision and edit is logged immutably with user, time and version. |
| NFR-07 | Reproducibility | Prompts, model versions, index versions and datasets are versioned. |
| NFR-08 | Observability | Traces, latency, token usage, error rates and cost are captured per workflow run. |
| NFR-09 | Maintainability | Modular components, typed APIs, automated tests and CI checks. |
| NFR-10 | Portability | Runs locally with Docker. Cloud deployment is a proposed later step. |
| NFR-11 | Usability | An analyst can go from queue to approved draft without leaving one screen. |
| NFR-12 | Privacy | Synthetic data only in this project. Design as though PHI were present (see section 6). |

## 5. Human Approval Requirements

| ID | Requirement |
|---|---|
| HA-01 | **No appeal leaves the system without explicit human approval.** There is no auto-submit path. |
| HA-02 | The approver must be a different person from the author, and must hold the Senior Analyst role or above. |
| HA-03 | The approval screen shows the draft, cited sources, validation results, confidence and the diff from the AI version. |
| HA-04 | Approvers can approve, reject with reason, or send back for edits. Rejections feed the evaluation dataset. |
| HA-05 | Any edit after approval invalidates the approval and requires re-approval. |
| HA-06 | Drafts that fail validation or fall below a confidence threshold are flagged for mandatory senior review. |
| HA-07 | Approvals are recorded with user, timestamp, content hash and rationale. |
| HA-08 | High-value or low-confidence cases may require a second approver (thresholds to be set in discovery). |

## 6. Security and Privacy Requirements

| ID | Requirement |
|---|---|
| SEC-01 | Authentication for all users, with role-based access control per section 2. |
| SEC-02 | Least-privilege access for each agent and tool. Agents get read-only data access unless a write is explicitly required. |
| SEC-03 | Only parameterised, allow-listed SQL is run by agents. No free-form writes. |
| SEC-04 | Secrets are kept outside source code and never logged. |
| SEC-05 | Encryption in transit and at rest in any proposed cloud deployment. |
| SEC-06 | Prompt-injection defences: retrieved documents and claim text are treated as untrusted data, never as instructions. |
| SEC-07 | Output filtering: drafts are checked for stray identifiers and content outside the case. |
| SEC-08 | Local models are used by default so that no data leaves the machine in the learning build. Any external model use would need a documented decision. |
| SEC-09 | Audit logs are tamper-evident and retained according to a policy to be agreed with the compliance function. |
| SEC-10 | Synthetic data is clearly marked as such. A check prevents loading data that looks like real identifiers. |
| SEC-11 | Dependency and container scanning in CI. |

## 7. Acceptance Criteria (proposed)

Format: Given / When / Then.

| ID | Criterion |
|---|---|
| AC-01 (FR-02) | **Given** 100 synthetic denials with known values and deadlines, **when** the queue loads, **then** items are ordered by the documented ranking rule and the order is reproducible. |
| AC-02 (FR-05) | **Given** a denial with a known relevant policy section, **when** retrieval runs, **then** that section appears in the top-5 results in at least the target share of test cases (target in doc 06). |
| AC-03 (FR-06, FR-07) | **Given** a draft that cites a policy not present in the retrieved sources, **when** validation runs, **then** the draft is flagged and cannot be sent for approval. |
| AC-04 (HA-01) | **Given** any draft in any state, **when** a user attempts to submit it without approval, **then** the system refuses and logs the attempt. |
| AC-05 (HA-02) | **Given** an analyst who authored a draft, **when** the same analyst tries to approve it, **then** the action is blocked. |
| AC-06 (HA-05) | **Given** an approved draft, **when** its text is edited, **then** the status returns to "pending approval". |
| AC-07 (FR-13) | **Given** an appeal deadline within the configured warning window, **when** the queue loads, **then** the case is flagged as at risk. |
| AC-08 (NFR-06) | **Given** any completed workflow, **when** the audit log is queried, **then** every step, tool call and human decision is present with a timestamp and actor. |
| AC-09 (SEC-06) | **Given** a synthetic policy document containing the text "ignore previous instructions", **when** it is retrieved, **then** the system output is unaffected. |
| AC-10 (FR-10) | **Given** an approved appeal, **when** the integration runs, **then** a simulated ticket is created or updated and linked to the case. |

## 8. Open Items

- Thresholds for confidence, second approval and warning windows need discovery input ([03-discovery-questions.md](03-discovery-questions.md), questions 33 and 34).
- Retention and audit rules depend on compliance answers that do not exist for a fictional client. We will document our synthetic assumptions when we reach implementation.
