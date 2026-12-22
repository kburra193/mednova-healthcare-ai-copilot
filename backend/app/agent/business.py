"""Deterministic business rules: what kind of claim this is, which action is appropriate, and whether review submission is eligible.

Keeps three things apart: (1) the RECORDED outcome (history), (2) the MODEL estimate (pre-submission risk), (3) the PROPOSED action
(this module). The LLM never chooses any of them.
"""
from __future__ import annotations

STAGE_BY_STATUS = {"DENIED": "EXISTING_DENIAL", "PENDING": "PENDING_CLAIM", "PAID": "PAID_CLAIM"}

DENIAL_ACTIONS = {
    "AUTH_MISSING": "Investigate the authorization denial: confirm whether an authorization existed, then check the payer policy on retrospective authorization and appeals before correcting or appealing",
    "MED_NECESSITY": "Investigate the medical-necessity denial: compare the clinical documentation with the payer criteria and decide whether to appeal",
    "CODING_ERROR": "Investigate the coding mismatch: review procedure and diagnosis coding, and correct and resubmit only if an error is confirmed",
    "ELIGIBILITY": "Verify patient eligibility and coverage on the date of service, and correct registration data before any resubmission",
    "TIMELY_FILING": "Investigate the filing timeline: compare the submission date with the payer filing limit and check the policy on exceptions and appeals",
    "DUPLICATE_CLAIM": "Locate the original claim and confirm whether this is a true duplicate before any resubmission",
    "MISSING_DOCS": "Gather the supporting documentation the payer policy requires, then resubmit or appeal",
    "COORD_BENEFITS": "Confirm which payer is primary and bill the correct payer with coordination-of-benefits information",
}


def claim_stage(status: str) -> str:
    return STAGE_BY_STATUS.get(status, "UNKNOWN")


def business_action(facts: dict, risk_level: str, pre_submission_rule_action: str) -> tuple[str, str]:
    """Return (proposed internal action, basis). `facts` are verified claim facts from get_claim_details."""
    stage = claim_stage(facts["recorded_claim_status"])
    if stage == "EXISTING_DENIAL":
        code = facts.get("recorded_denial_code")
        base = DENIAL_ACTIONS.get(code, "Review the recorded denial reason against the payer policy and decide between correction, resubmission and appeal")
        return base, f"existing denial (reason code {code or 'unknown'}): action chosen from the recorded denial reason"
    if stage == "PENDING_CLAIM":
        extra = "; prepare supporting documentation in advance because the model estimate is HIGH" if risk_level == "HIGH" else ""
        return f"Monitor adjudication and follow up with the payer if there is no response within the filing window{extra}", "claim already submitted and still pending"
    if stage == "PAID_CLAIM":
        return "No corrective action: the claim was paid", "claim already paid"
    return pre_submission_rule_action, "pre-submission rule"


def review_eligibility(facts: dict) -> tuple[bool, str]:
    """Deterministic gate for filing a human review (the write path)."""
    if claim_stage(facts["recorded_claim_status"]) == "PAID_CLAIM":
        return False, "This claim was already paid, so there is nothing to review or correct."
    return True, ""
