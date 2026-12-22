"""Reproducible synthetic claims generator.

All data is fictional. Given the same `seed` and `n_claims`, output is identical.
See docs/10-synthetic-data-assumptions.md for every modelling assumption.
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import insert, text
from sqlalchemy.engine import Engine

from app.constants import AuthorizationStatus, ClaimStatus
from app.models import (
    CLAIM_FEATURES_VIEW_SQL, Base, Claim, ClaimOutcome, DenialReason, Hospital, Payer, Procedure,
)
from app.synthetic import reference_data as ref

DEFAULT_SEED = 42
DEFAULT_N_CLAIMS = 50_000
TARGET_DENIAL_RATE = 0.10           # share of ALL claims that end up DENIED
AS_OF_DATE = date(2026, 6, 30)      # fixed "today" for the dataset so output is reproducible
WINDOW_DAYS = 365                   # submissions span the 12 months ending at AS_OF_DATE
PENDING_WINDOW_DAYS = 14            # only recent claims may still be PENDING
PENDING_PROBABILITY = 0.5           # chance a recent claim has not been adjudicated yet
MAX_DENIAL_PROBABILITY = 0.85
BATCH = 5_000


@dataclass(frozen=True)
class GenerationSummary:
    seed: int
    n_claims: int
    denied: int
    pending: int
    paid: int

    @property
    def denial_rate(self) -> float:
        return self.denied / self.n_claims


def _weighted(rng: random.Random, items, weights):
    return rng.choices(items, weights=weights, k=1)[0]


def _solve_scale(raw: list[float], target_mean: float) -> float:
    """Find k so that mean(min(k*raw, cap)) == target_mean (bisection; deterministic)."""
    lo, hi = 0.0, 100.0
    for _ in range(60):
        mid = (lo + hi) / 2
        mean = sum(min(mid * r, MAX_DENIAL_PROBABILITY) for r in raw) / len(raw)
        if mean < target_mean:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def _submission_lag(rng: random.Random) -> int:
    """Days from service to submission: mostly prompt, with a long late tail."""
    r = rng.random()
    if r < 0.88:
        return rng.randint(0, 14)
    if r < 0.97:
        return rng.randint(15, 60)
    return rng.randint(61, 200)


def _reason_weights(auth: str, late: bool, category: str, payer_type: str) -> dict[str, float]:
    w = {
        "AUTH_MISSING": 0.0, "MED_NECESSITY": 0.20, "CODING_ERROR": 0.18, "ELIGIBILITY": 0.14,
        "TIMELY_FILING": 0.0, "DUPLICATE_CLAIM": 0.06, "MISSING_DOCS": 0.14, "COORD_BENEFITS": 0.07,
    }
    if auth == AuthorizationStatus.NOT_OBTAINED.value:
        w["AUTH_MISSING"] = 2.5
    if late:
        w["TIMELY_FILING"] = 2.0
    if category in {"Imaging", "Surgery", "Oncology", "Cardiology", "Inpatient"}:
        w["MED_NECESSITY"] *= 1.8
    if payer_type.startswith("Medicaid"):
        w["ELIGIBILITY"] *= 1.8
    return w


def create_schema(engine: Engine) -> None:
    from app import models_agent, models_ops  # noqa: F401  (registers operational tables on Base.metadata)
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(text(CLAIM_FEATURES_VIEW_SQL))
        for ddl in models_ops.AUDIT_TRIGGERS:
            conn.execute(text(ddl))


def drop_schema(engine: Engine) -> None:
    from app import models_agent, models_ops  # noqa: F401
    with engine.begin() as conn:
        conn.execute(text("DROP VIEW IF EXISTS claim_features"))
        conn.execute(text("DROP TRIGGER IF EXISTS trg_audit_no_update"))
        conn.execute(text("DROP TRIGGER IF EXISTS trg_audit_no_delete"))
    Base.metadata.drop_all(engine)


def generate(engine: Engine, n_claims: int = DEFAULT_N_CLAIMS, seed: int = DEFAULT_SEED) -> GenerationSummary:
    """Create schema (if missing) and populate it. Caller is responsible for starting from an empty DB."""
    rng = random.Random(seed)
    create_schema(engine)

    hospitals = ref.HOSPITALS
    payers = ref.PAYERS
    procs = ref.PROCEDURES
    proc_cat = {p[0]: p[2] for p in procs}
    payer_info = {p[0]: p for p in payers}

    # ---- 1. Pre-submission features -------------------------------------------------------
    start = AS_OF_DATE - timedelta(days=WINDOW_DAYS - 1)
    claims: list[dict] = []
    raw_risk: list[float] = []
    pending_flags: list[bool] = []
    patient_pool = max(1000, n_claims * 3 // 5)

    for i in range(1, n_claims + 1):
        h = _weighted(rng, hospitals, [x[4] for x in hospitals])
        py = _weighted(rng, payers, [x[4] for x in payers])
        pr = _weighted(rng, procs, [x[6] for x in procs])
        code, _desc, category, needs_auth, lo, hi, _w, proc_mult = pr

        if needs_auth:
            auth = (AuthorizationStatus.NOT_OBTAINED if rng.random() < 0.12
                    else AuthorizationStatus.OBTAINED).value
        else:
            auth = AuthorizationStatus.NOT_REQUIRED.value

        # Right-skewed amount within the procedure's range, whole cents.
        frac = rng.betavariate(2, 3)
        amount_cents = int(round((lo + (hi - lo) * frac) * 100))

        submission = start + timedelta(days=rng.randint(0, WINDOW_DAYS - 1))
        lag = _submission_lag(rng)
        service = submission - timedelta(days=lag)
        late = lag > payer_info[py[0]][3]

        risk = 0.10 * h[5] * py[5] * proc_mult
        if auth == AuthorizationStatus.NOT_OBTAINED.value:
            risk *= 4.0
        if late:
            risk *= 5.0
        if amount_cents > 1_500_000:      # > $15,000: more scrutiny
            risk *= 1.2

        recent = (AS_OF_DATE - submission).days < PENDING_WINDOW_DAYS
        pending = recent and rng.random() < PENDING_PROBABILITY

        claims.append({
            "claim_id": f"CLM-{i:07d}",
            "hospital_id": h[0], "payer_id": py[0], "procedure_code": code,
            "patient_id": f"PT-{rng.randint(1, patient_pool):07d}",
            "patient_age_band": _weighted(rng, [a for a, _ in ref.AGE_BANDS], [w for _, w in ref.AGE_BANDS]),
            "diagnosis_code": rng.choice(ref.DIAGNOSIS_CODES),
            "place_of_service": _weighted(rng, [a for a, _ in ref.PLACES_OF_SERVICE],
                                          [w for _, w in ref.PLACES_OF_SERVICE]),
            "billed_amount_cents": amount_cents,
            "date_of_service": service, "submission_date": submission,
            "authorization_status": auth,
        })
        raw_risk.append(risk)
        pending_flags.append(pending)

    # ---- 2. Calibrate denial probability so ~10% of ALL claims are denied -------------------
    adjudicated_idx = [i for i, p in enumerate(pending_flags) if not p]
    target_mean = TARGET_DENIAL_RATE * n_claims / max(1, len(adjudicated_idx))
    k = _solve_scale([raw_risk[i] for i in adjudicated_idx], target_mean)

    # ---- 3. Outcomes (generated AFTER and separately from features) --------------------------
    outcomes: list[dict] = []
    for i, c in enumerate(claims):
        if pending_flags[i]:
            outcomes.append({"claim_id": c["claim_id"], "claim_status": ClaimStatus.PENDING.value,
                             "denial_reason_code": None, "adjudication_date": None,
                             "paid_amount_cents": None})
            continue
        adjudicated = min(c["submission_date"] + timedelta(days=rng.randint(7, 35)), AS_OF_DATE)
        if rng.random() < min(k * raw_risk[i], MAX_DENIAL_PROBABILITY):
            lag = (c["submission_date"] - c["date_of_service"]).days
            late = lag > payer_info[c["payer_id"]][3]
            weights = _reason_weights(c["authorization_status"], late, proc_cat[c["procedure_code"]],
                                      payer_info[c["payer_id"]][2])
            reason = _weighted(rng, list(weights), list(weights.values()))
            outcomes.append({"claim_id": c["claim_id"], "claim_status": ClaimStatus.DENIED.value,
                             "denial_reason_code": reason, "adjudication_date": adjudicated,
                             "paid_amount_cents": 0})
        else:
            paid = int(round(c["billed_amount_cents"] * rng.uniform(0.55, 0.90)))
            outcomes.append({"claim_id": c["claim_id"], "claim_status": ClaimStatus.PAID.value,
                             "denial_reason_code": None, "adjudication_date": adjudicated,
                             "paid_amount_cents": paid})

    # ---- 4. Persist --------------------------------------------------------------------------
    with engine.begin() as conn:
        conn.execute(insert(Hospital), [dict(hospital_id=h[0], name=h[1], region=h[2], facility_type=h[3])
                                        for h in hospitals])
        conn.execute(insert(Payer), [dict(payer_id=p[0], name=p[1], payer_type=p[2], timely_filing_days=p[3])
                                     for p in payers])
        conn.execute(insert(Procedure), [dict(procedure_code=p[0], description=p[1], service_category=p[2],
                                              requires_authorization=p[3]) for p in procs])
        conn.execute(insert(DenialReason), [dict(reason_code=r[0], description=r[1], category=r[2])
                                            for r in ref.DENIAL_REASONS])
        for s in range(0, n_claims, BATCH):
            conn.execute(insert(Claim), claims[s:s + BATCH])
        for s in range(0, n_claims, BATCH):
            conn.execute(insert(ClaimOutcome), outcomes[s:s + BATCH])

    denied = sum(o["claim_status"] == "DENIED" for o in outcomes)
    pending = sum(pending_flags)
    return GenerationSummary(seed=seed, n_claims=n_claims, denied=denied, pending=pending,
                             paid=n_claims - denied - pending)
