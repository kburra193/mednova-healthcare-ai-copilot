# 10 – Synthetic Data Generation Assumptions (Phase 1)

> **All data is fictional and synthetic.** No real patient, payer, hospital or claim information is used. Every probability, multiplier and amount below is an **invented modelling assumption** chosen to make the dataset useful for learning. None of it is calibrated to real-world statistics, and conclusions drawn from this data do not transfer to real hospitals.

Code: [backend/app/synthetic/generator.py](../backend/app/synthetic/generator.py) and [reference_data.py](../backend/app/synthetic/reference_data.py).

## 1. Reproducibility

| Setting | Value |
|---|---|
| Random seed | `42` (`random.Random(seed)`, standard library only) |
| Claims generated | `50,000` |
| "As-of" date | `2026-06-30` (fixed, so output does not depend on today's date) |
| Submission window | 365 days ending on the as-of date (2025-07-01 to 2026-06-30) |

Same seed and size give identical data. This is covered by an automated test. Rebuild with `python -m scripts.init_db --reset`. The database file is generated locally and never committed.

**Scale note.** Doc 01 assumes 50,000 claims *per month*. Phase 1 generates 50,000 claims *in total*, spread over 12 months (about 4,100 a month). It is a development-sized sample, not the full assumed volume. The generator takes a `--claims` argument if you want more.

## 2. Units and Valid Values

| Item | Convention |
|---|---|
| Money in the database | Integer **US-dollar cents** (`*_cents`). No floating-point money is stored. |
| Money in the API | USD number with two decimals (`*_usd`) |
| Dates | ISO 8601 calendar dates (`YYYY-MM-DD`), no time zones |
| `claim_status` | `PAID`, `DENIED`, `PENDING` (enforced by a database CHECK constraint) |
| `authorization_status` | `NOT_REQUIRED`, `OBTAINED`, `NOT_OBTAINED` (CHECK constraint) |
| Denial reasons | `AUTH_MISSING`, `MED_NECESSITY`, `CODING_ERROR`, `ELIGIBILITY`, `TIMELY_FILING`, `DUPLICATE_CLAIM`, `MISSING_DOCS`, `COORD_BENEFITS` |

Status meanings:
- `PAID`: adjudicated and paid. Paid amount is 55–90% of billed (uniform), standing in for contracted rates.
- `DENIED`: adjudicated and denied. Paid amount is 0. A denial reason is always present.
- `PENDING`: submitted but not yet adjudicated. No adjudication date, paid amount or reason.

Database constraints enforce: denied ⇔ has a reason, pending ⇔ no adjudication date, billed amount > 0, and submission date ≥ date of service.

**Denial rate definitions** (both shown by the API):
- `denial_rate` = denied ÷ **all** claims (this is the generator's ~10% target).
- `adjudicated_denial_rate` = denied ÷ (paid + denied). It is slightly higher because pending claims are excluded.

## 3. Entities (all fictional)

- **5 hospitals** (`H01`–`H05`), with claim-volume weights 28/24/20/16/12% and a denial-risk multiplier of 1.00 / 0.90 / 1.05 / 1.25 / 0.85. The multipliers are invented so hospitals differ visibly.
- **6 payers** (`P01`–`P06`): three commercial, one Medicare-Advantage-like, one Medicaid-like and one more commercial. All fictional. Each has a timely-filing limit (60–180 days), a volume weight and a risk multiplier (0.85–1.30).
- **24 procedures** with **synthetic codes** `PRC-xxxx`. These are *not* CPT/HCPCS codes. Each has a category, a billed-amount range, whether prior authorization is required, and a risk multiplier. Diagnosis codes are synthetic `DX-1xx` tokens.
- **Patients** are only tokens (`PT-0000123`) plus an age band. There are no names, dates of birth, addresses or other identifiers. The pool has about 30,000 patients, so some have several claims.

## 4. How Pre-Submission Features Are Generated

For each claim, independently drawn from the weights above:
1. Hospital, payer and procedure (weighted random choice).
2. Authorization: if the procedure requires it, **12%** are `NOT_OBTAINED` and the rest `OBTAINED`. Otherwise `NOT_REQUIRED`.
3. Billed amount: a Beta(2,3) draw scaled into the procedure's range, so amounts skew low with a long tail.
4. Submission date uniform over the window. Service-to-submission lag is 0–14 days (88%), 15–60 (9%) or 61–200 (3%).
5. Place of service, age band and diagnosis code from simple fixed distributions.

## 5. How Outcomes Are Generated (separately, afterwards)

1. **Pending:** only claims submitted in the last 14 days may be pending, each with probability 50% (about 2% of all claims).
2. **Denial probability** for each adjudicated claim, starting from a 10% base:

   `p = 0.10 × hospital × payer × procedure multipliers`, then ×4 if authorization was required but not obtained, ×5 if the submission lag exceeded the payer's timely-filing limit, and ×1.2 if billed over $15,000.
3. **Calibration:** all probabilities are scaled by one constant (found by bisection, capped at 85%) so that **about 10% of all claims** are denied. The generator targets 10%, and actual output is close to that (seed 42: see the README for measured values).
4. **Denial reason** is drawn from weights: `AUTH_MISSING` only when authorization was not obtained, `TIMELY_FILING` only when the claim was late, medical necessity weighted up for imaging, surgery, oncology, cardiology and inpatient, and eligibility weighted up for Medicaid-like payers.
5. Adjudication date is 7–35 days after submission, capped at the as-of date.

**Consequence:** denials are partly predictable from pre-submission fields *by construction*. A future model trained on this data will learn these invented rules and will look better than it would on real data. That is acceptable for learning the workflow, and results must be labelled synthetic.

## 6. Leakage Control (for future ML)

| Table / view | Contents | ML use |
|---|---|---|
| `claims` | Only facts known at submission | Features |
| `claim_features` (view) | `claims` plus procedure/payer attributes and `submission_lag_days` | **The only sanctioned feature source** |
| `claim_outcomes` | Status, denial reason, adjudication date, paid amount | Labels only, never features |

Automated tests assert that neither `claims` nor `claim_features` contains any outcome column. The claim detail API also returns these as two separate blocks (`submission_features` and `outcome`).

Known remaining leakage risks for later phases: random train/test splits would let the same patient or date appear on both sides (use time-based splits), and `authorization_status` is only a legitimate feature if it is truly known at submission, which the generator assumes.

## 7. Indexes

| Table | Indexes (purpose) |
|---|---|
| `claims` | hospital, payer, procedure, submission date, authorization status, patient, billed amount, (hospital, submission date) |
| `claim_outcomes` | status, denial reason, (status, denial reason) |

Free-text search uses `LIKE '%term%'` over claim ID, patient ID and procedure code. That cannot use an index, which is fine for 50,000 rows but would need full-text search or a prefix-only rule at larger scale.

## 8. Limitations

- Invented rates, multipliers and distributions, not real denial statistics.
- No claim lines, adjustments, partial denials, resubmissions or appeals. One claim has one outcome.
- No time-varying payer behaviour or policy changes.
- Patients, providers and diagnoses are minimal tokens.
