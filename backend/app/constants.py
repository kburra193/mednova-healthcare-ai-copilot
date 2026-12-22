"""Valid domain values. Single source of truth for DB constraints, API schemas and tests."""
from enum import Enum


class ClaimStatus(str, Enum):
    PAID = "PAID"        # adjudicated and paid (possibly at a contracted/allowed rate below billed)
    DENIED = "DENIED"    # adjudicated and denied; paid amount is 0
    PENDING = "PENDING"  # submitted, not yet adjudicated as of the dataset's as-of date


class AuthorizationStatus(str, Enum):
    NOT_REQUIRED = "NOT_REQUIRED"  # procedure does not need prior authorization
    OBTAINED = "OBTAINED"          # required and on file at submission
    NOT_OBTAINED = "NOT_OBTAINED"  # required but missing at submission


class SortField(str, Enum):
    claim_id = "claim_id"
    submission_date = "submission_date"
    billed_amount = "billed_amount"
    hospital = "hospital"
    payer = "payer"
    status = "status"


class SortDir(str, Enum):
    asc = "asc"
    desc = "desc"


# Monetary convention: the database stores integer US-dollar CENTS (no floating point money).
# The API exposes USD as a number with two decimal places.
CENTS_PER_USD = 100

CLAIM_ID_PATTERN = r"^CLM-\d{7}$"


class PredictionType(str, Enum):
    ORIGINAL_CLAIM = "ORIGINAL_CLAIM"  # features exactly match the stored claim
    WHAT_IF = "WHAT_IF"                # modified or hand-entered features (the database claim is never changed)


class ReviewStatus(str, Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"          # the analyst approves the PROPOSED PREVENTIVE ACTION. Not an insurer's approval.
    REJECTED = "REJECTED"          # the analyst rejects the proposed action
    NEEDS_REVIEW = "NEEDS_REVIEW"  # needs further investigation


# Allowed human-driven status changes. A "transition" to the same status is not allowed (use a comment instead).
REVIEW_TRANSITIONS: dict[str, set[str]] = {
    "PENDING": {"APPROVED", "REJECTED", "NEEDS_REVIEW"},
    "NEEDS_REVIEW": {"APPROVED", "REJECTED", "PENDING"},
    "APPROVED": {"NEEDS_REVIEW"},   # a decision can only be reopened, not flipped directly
    "REJECTED": {"NEEDS_REVIEW"},
}
