# 02 – Business Problem

> The workflow, stakeholders and pain points below are **hypotheses** based on typical hospital revenue cycles. Volumes are **ASSUMPTIONS** from [01-client-profile.md](01-client-profile.md). Everything must be validated in discovery.

## 1. Problem Statement

MedNova Health is assumed to receive about **5,000 denied claims per month** out of **50,000** submitted. About **25 analysts** work these denials mostly by hand. Each denial needs someone to find the reason, check the payer's policy, collect clinical and billing evidence, and write an appeal. This is slow, inconsistent and hard to scale. Revenue is likely lost to missed appeal deadlines, weak appeals and denials that were never worked.

## 2. Current Workflow (assumed, as-is)

1. **Claim submission.** Charges are coded and the claim goes to the payer, usually through a clearinghouse.
2. **Payer adjudication.** The payer pays, partially pays or denies, and returns a remittance advice with denial and reason codes.
3. **Denial intake.** Denials arrive through remittance files, payer portals or letters. They are logged in a work queue or spreadsheet.
4. **Triage.** An analyst reads the denial and decides whether to appeal, correct and resubmit, write off, or bill the patient.
5. **Research.** The analyst finds the reason, looks up the payer policy (often PDFs or portals) and checks the claim, coding and clinical documentation.
6. **Appeal drafting.** The analyst writes an appeal letter from memory, past letters or templates, and gathers supporting documents.
7. **Review and approval.** A senior analyst or manager may review. The depth of review is unknown.
8. **Submission and tracking.** The appeal goes to the payer by portal, fax or mail. Status is tracked manually until a decision.
9. **Outcome handling.** If it is overturned, payment is posted. If upheld, a second-level appeal or write-off follows.

## 3. Stakeholders (assumed)

| Stakeholder | Interest | Concern |
|---|---|---|
| CFO / VP Revenue Cycle | Recovered revenue, lower cost to collect | ROI, risk |
| Denials / Appeals Manager | Throughput, deadlines, team productivity | Backlog, staffing |
| Revenue cycle analysts (25) | Manageable workload, better tools | Job impact, trust in AI |
| Coding and CDI staff | Accurate coding and documentation | Rework requests |
| Clinicians / physician advisors | Medical necessity support | Time burden |
| Compliance and Privacy Officer | HIPAA, audit trail, false-claims risk | Inaccurate or unsupported appeals |
| IT / Integration team | EHR and billing system connectivity | Security, maintenance |
| InfoSec | Data protection, access control | AI data exposure |
| Payers (external) | Policy adherence, documentation | Appeal quality |
| Patients (indirect) | Accurate bills | Wrongful balance billing |

## 4. Pain Points (hypothesised)

| # | Pain point | Likely impact |
|---|---|---|
| P1 | Manual denial triage is slow and inconsistent. | Delays, uneven prioritization |
| P2 | Payer policies are scattered, long and change often. | Appeals cite outdated or wrong rules |
| P3 | Appeal letters are written by hand, so quality varies by analyst. | Lower overturn rates |
| P4 | Appeal deadlines are tracked manually. | Missed filing windows mean permanent loss |
| P5 | Denial root causes are not systematically analysed. | The same denials repeat |
| P6 | Evidence gathering spans several systems. | Time spent searching, not analysing |
| P7 | Expert knowledge sits in individual analysts' heads. | Risk when staff leave, slow onboarding |
| P8 | Low-value denials get the same effort as high-value ones. | Poor use of scarce staff time |
| P9 | The audit trail for appeals is weak. | Compliance exposure |
| P10 | Backlog grows when denial volume rises. | Aged receivables, cash flow |

## 5. Why Multiple Agents May Fit (hypothesis, not a design)

The work splits into distinct skills: reading claims, interpreting payer policy, diagnosing denials, drafting appeals and checking the result. This suggests specialized agents under an orchestrator, with human approval before anything leaves the building. Discovery may show that a simpler design is enough. We will not commit until the facts are in.

## 6. Success Measures to Validate (no targets yet)

- Denial overturn rate
- Days to work a denial
- Appeals filed before the deadline (%)
- Analyst hours per appeal
- Dollars recovered
- Appeal accuracy and compliance review pass rate

Baselines are unknown. Setting targets without them would be guesswork.

## 7. Constraints and Risks

- **Compliance:** HIPAA and the risk of inaccurate or unsupported claims. Demands human review and auditability.
- **Data:** synthetic only in this project, but real deployment would require strict PHI controls.
- **Trust and adoption:** analysts must see the system as an aid, not a threat.
- **AI errors:** hallucinated policy citations or facts in appeals would be damaging.
