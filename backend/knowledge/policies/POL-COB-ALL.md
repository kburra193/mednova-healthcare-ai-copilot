---
policy_id: POL-COB-ALL
title: Coordination of Benefits
payer_id: ALL
effective_date: 2025-01-01
version: 1
category: Coordination of Benefits
fictional: true
---
# Coordination of Benefits

> FICTIONAL TRAINING DOCUMENT. Invented for a software-engineering demo. It does not describe any real insurer and must never be used for real insurance, coverage, billing or clinical decisions.

## Primary and Secondary Payer
When a patient has more than one plan, the primary payer must be billed first. Billing the wrong payer first results in a COORD_BENEFITS denial.

## Medicare Advantage and Medicaid
For Pioneer Senior Advantage (P04) members with other coverage and for Harbor State Medicaid (P05) members, Medicaid is the payer of last resort. Confirm other coverage during eligibility verification and record the primary payer's explanation of benefits before billing the secondary payer.
