# 01 – Client Profile: MedNova Health

> **Fictional client.** All names, figures and details are invented for a learning exercise. Every number below is an **ASSUMPTION** to be validated in discovery.

## Overview

MedNova Health is a fictional regional hospital network providing inpatient, outpatient and emergency care. Its revenue cycle organization manages billing, claims submission, payment posting, denials and appeals across all facilities.

## Key Assumptions

| # | Metric | Assumed value | Status |
|---|---|---|---|
| A1 | Hospitals in network | 5 | Assumption |
| A2 | Claims submitted per month | 50,000 | Assumption |
| A3 | Denied claims per month | 5,000 | Assumption |
| A4 | Revenue cycle analysts | 25 | Assumption |

### Derived figures (also assumptions)

| Derived metric | Calculation | Value |
|---|---|---|
| Denial rate | 5,000 / 50,000 | 10% |
| Claims per hospital per month | 50,000 / 5 | ~10,000 (assuming even spread) |
| Denials per analyst per month | 5,000 / 25 | ~200 (if all analysts worked denials, which is unlikely) |

**Caveats**
- A 10% initial denial rate is on the high side of commonly cited industry ranges. We chose it to make the problem meaningful, and discovery should confirm or correct it.
- Analysts likely also handle billing, follow-up and posting, so real denial capacity per analyst is lower than 200.
- Claims will not be spread evenly across hospitals.

## Enterprise Assumption vs. Local Demonstration Dataset

The figures above describe the **fictional enterprise**: about **50,000 claims every month**. The Phase 1 demonstration database is far smaller: **50,000 claims in total across 12 months** (about 4,100 a month, roughly 1/12 of the assumed annual volume), with about 10% denied. It is a development-sized synthetic sample. Totals shown in the application describe that sample, not the assumed enterprise. See [10-synthetic-data-assumptions.md](10-synthetic-data-assumptions.md).

## Organization Snapshot (assumed)

- **Facilities:** five hospitals under one corporate revenue cycle function. Whether the function is centralized or per-site is an open question.
- **Payer mix:** a blend of commercial insurers, government programs and self-pay. The actual mix is unknown. All payers are fictional.
- **Systems:** an EHR, a practice or patient accounting system, and a clearinghouse are likely. None are confirmed.

## Why MedNova Is a Good Learning Client

- Enough volume to make automation worthwhile.
- Enough complexity (multiple payers, policies, sites) to justify multiple specialized agents.
- A regulated setting that forces real attention to security, auditability and human approval.

## Out of Scope for This Document

Financial figures such as average claim value, dollars at risk and appeal success rates are intentionally omitted. They are discovery items. See [03-discovery-questions.md](03-discovery-questions.md).
