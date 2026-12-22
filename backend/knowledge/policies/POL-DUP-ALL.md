---
policy_id: POL-DUP-ALL
title: Duplicate Claims
payer_id: ALL
effective_date: 2025-01-01
version: 1
category: Duplicate Claims
fictional: true
---
# Duplicate Claims

> FICTIONAL TRAINING DOCUMENT. Invented for a software-engineering demo. It does not describe any real insurer and must never be used for real insurance, coverage, billing or clinical decisions.

## What Counts as a Duplicate
A claim with the same patient, payer, procedure code and date of service as a claim already submitted is treated as a duplicate (reason DUPLICATE_CLAIM).

## Resubmission Rules
Do not resubmit a claim that is still pending. To correct a paid or denied claim, submit a corrected claim with the original claim number referenced, not a new claim. Check claim status in the clearinghouse before resubmitting.
