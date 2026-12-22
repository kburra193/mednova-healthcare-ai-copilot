"""Feature definitions, leakage guard, dataset loading and chronological splitting.

Only columns known at claim SUBMISSION may be model inputs. Outcome information
(status, denial reason, adjudication date, paid amount) is never an input.
`adjudication_date` is read solely to decide which historical outcomes were already
known when a split boundary was reached (see `chronological_split`).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

CATEGORICAL = [
    "hospital_id", "payer_id", "procedure_code", "service_category", "patient_age_band",
    "place_of_service", "authorization_status", "payer_type",
]
NUMERIC = [
    "billed_amount_usd", "submission_lag_days", "timely_filing_days", "requires_authorization",
    "filing_limit_exceeded", "lag_to_limit_ratio", "missing_required_authorization",
]
FEATURE_COLUMNS = CATEGORICAL + NUMERIC

# Request-time inputs a user supplies. The rest are looked up (payer/procedure) or derived.
BASE_INPUTS = [
    "hospital_id", "payer_id", "procedure_code", "billed_amount_usd", "authorization_status",
    "submission_lag_days", "patient_age_band", "place_of_service",
]

# Anything here must NEVER be a model input (post-submission, identifier, or split-only).
FORBIDDEN_FEATURES = {
    "claim_id", "patient_id", "claim_status", "denial_reason_code", "denial_reason",
    "adjudication_date", "paid_amount_cents", "paid_amount_usd", "label",
    "submission_date", "date_of_service", "diagnosis_code",
}
EXCLUSION_NOTES = {
    "claim_id / patient_id": "identifiers: would let the model memorise rows",
    "claim_status, denial_reason_code, paid_amount, adjudication_date": "post-submission outcomes (leakage)",
    "submission_date": "used only to order the chronological split, not as a feature",
    "date_of_service": "redundant with submission_date and submission_lag_days",
    "diagnosis_code": "synthetic random token with 60 values, carries no signal by construction",
}

assert not (set(FEATURE_COLUMNS) & FORBIDDEN_FEATURES), "leakage: forbidden column among features"

_QUERY = """
SELECT f.claim_id, f.submission_date, f.hospital_id, f.payer_id, f.procedure_code, f.service_category,
       f.requires_authorization, f.patient_age_band, f.place_of_service, f.billed_amount_cents,
       f.submission_lag_days, f.authorization_status, f.timely_filing_days, f.payer_type,
       o.claim_status, o.adjudication_date
FROM claim_features f
JOIN claim_outcomes o ON o.claim_id = f.claim_id
WHERE o.claim_status IN ('PAID', 'DENIED')          -- PENDING has no known label
"""


def engineer(df: pd.DataFrame) -> pd.DataFrame:
    """Derived pre-submission features. Shared by training and serving (train/serve consistency)."""
    df = df.copy()
    df["requires_authorization"] = df["requires_authorization"].astype(int)
    df["filing_limit_exceeded"] = (df["submission_lag_days"] > df["timely_filing_days"]).astype(int)
    df["lag_to_limit_ratio"] = df["submission_lag_days"] / df["timely_filing_days"]
    df["missing_required_authorization"] = (
        (df["requires_authorization"] == 1) & (df["authorization_status"] == "NOT_OBTAINED")
    ).astype(int)
    return df


def load_labeled_claims(engine: Engine) -> pd.DataFrame:
    """Adjudicated claims with features, label (DENIED=1, PAID=0) and split-only metadata."""
    df = pd.read_sql(text(_QUERY), engine, parse_dates=["submission_date", "adjudication_date"])
    df["billed_amount_usd"] = df["billed_amount_cents"] / 100.0
    df["label"] = (df["claim_status"] == "DENIED").astype(int)
    df = engineer(df)
    return df.sort_values(["submission_date", "claim_id"]).reset_index(drop=True)


@dataclass
class Splits:
    train: pd.DataFrame
    val: pd.DataFrame
    test: pd.DataFrame
    t1: pd.Timestamp   # validation period starts
    t2: pd.Timestamp   # test period starts
    dropped_train: int
    dropped_val: int


def chronological_split(df: pd.DataFrame, train_frac: float = 0.6, val_frac: float = 0.2) -> Splits:
    """Split by submission date, respecting when outcomes became KNOWN.

    - train: submitted before T1 AND adjudicated before T1 (outcome was known when validation began)
    - val:   submitted in [T1, T2) AND adjudicated before T2
    - test:  submitted on/after T2
    Claims whose outcome was still unknown at the boundary are dropped from that split (a "purge"),
    so no label from the future leaks into an earlier split.
    """
    t1 = pd.Timestamp(df["submission_date"].quantile(train_frac, interpolation="lower")).normalize()
    t2 = pd.Timestamp(df["submission_date"].quantile(train_frac + val_frac, interpolation="lower")).normalize()
    sub, adj = df["submission_date"], df["adjudication_date"]
    train_all = df[sub < t1]
    val_all = df[(sub >= t1) & (sub < t2)]
    train = train_all[train_all["adjudication_date"] < t1]
    val = val_all[val_all["adjudication_date"] < t2]
    test = df[sub >= t2]
    return Splits(train.copy(), val.copy(), test.copy(), t1, t2,
                  dropped_train=len(train_all) - len(train), dropped_val=len(val_all) - len(val))


def xy(df: pd.DataFrame) -> tuple[pd.DataFrame, np.ndarray]:
    return df[FEATURE_COLUMNS], df["label"].to_numpy()


# Human-readable names, used by the API so every client shows the same wording.
FEATURE_LABELS = {
    "authorization_status": "Authorization status", "missing_required_authorization": "Required authorization missing",
    "lag_to_limit_ratio": "Submission lag / payer filing limit", "filing_limit_exceeded": "Payer filing limit exceeded",
    "submission_lag_days": "Submission lag (days)", "billed_amount_usd": "Billed amount (USD)",
    "procedure_code": "Procedure", "service_category": "Service category", "hospital_id": "Hospital",
    "payer_id": "Payer", "payer_type": "Payer type", "patient_age_band": "Patient age band",
    "place_of_service": "Place of service", "timely_filing_days": "Payer filing limit (days)",
    "requires_authorization": "Procedure requires authorization",
}
assert set(FEATURE_LABELS) == set(FEATURE_COLUMNS)
