---
policy_id: POL-AUTH-ALL
title: Prior Authorization: Which Services Need It (all payers)
payer_id: ALL
effective_date: 2025-01-01
version: 1
category: Authorization
fictional: true
---
# Prior Authorization: Which Services Need It (all payers)

> FICTIONAL TRAINING DOCUMENT. Invented for a software-engineering demo. It does not describe any real insurer and must never be used for real insurance, coverage, billing or clinical decisions.

## Services Requiring Authorization
All six MedNova payers require prior authorization for: PRC-1302 MRI, brain without contrast; PRC-1303 CT scan, abdomen with contrast; PRC-1304 MRI, lower extremity joint; PRC-1402 Cardiac stress test; PRC-1403 Cardiac catheterization; PRC-1501 Knee arthroscopy; PRC-1502 Laparoscopic cholecystectomy; PRC-1503 Total hip replacement; PRC-1504 Hernia repair, outpatient; PRC-1701 Chemotherapy infusion, initial hour; PRC-1702 Radiation therapy planning; PRC-1801 Inpatient stay, medical, per day; PRC-1802 Inpatient stay, surgical, per day. The authorization must be valid on the date of service and match the procedure on the claim.

## Services Not Requiring Authorization
No prior authorization is required for: PRC-1001 Emergency department visit, moderate severity; PRC-1002 Emergency department visit, high severity; PRC-1101 Primary care office visit, established; PRC-1102 Annual wellness examination; PRC-1201 Routine blood panel; PRC-1202 Specialty pathology analysis; PRC-1301 Chest X-ray, two views; PRC-1401 Echocardiogram, complete; PRC-1601 Physical therapy session; PRC-1602 Occupational therapy evaluation; PRC-1901 Outpatient behavioral health session.

## Claim Submission
The authorization status (obtained, not obtained, or not required) must be recorded before submission. A claim for an authorization-required service with no authorization on file is expected to be denied with reason AUTH_MISSING. Payers differ on exceptions and lead times; see each payer policy.
