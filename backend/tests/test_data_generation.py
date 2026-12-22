import re

from sqlalchemy import create_engine, inspect, text

from app.constants import AuthorizationStatus, ClaimStatus
from app.database import make_engine
from app.synthetic.generator import generate

OUTCOME_COLUMNS = {"claim_status", "denial_reason_code", "adjudication_date", "paid_amount_cents"}


def test_exactly_50000_claims_across_five_hospitals(sql):
    assert sql("SELECT COUNT(*) FROM claims")[0][0] == 50_000
    assert sql("SELECT COUNT(*) FROM claim_outcomes")[0][0] == 50_000
    assert sql("SELECT COUNT(*) FROM hospitals")[0][0] == 5
    assert sql("SELECT COUNT(DISTINCT hospital_id) FROM claims")[0][0] == 5


def test_denial_rate_is_about_ten_percent(sql):
    denied = sql("SELECT COUNT(*) FROM claim_outcomes WHERE claim_status='DENIED'")[0][0]
    assert 0.09 <= denied / 50_000 <= 0.11, f"denial rate {denied / 50_000:.4f}"


def test_every_hospital_has_meaningful_volume_and_varied_denial_rates(sql):
    rows = sql("""SELECT c.hospital_id, COUNT(*), SUM(o.claim_status='DENIED')
                  FROM claims c JOIN claim_outcomes o USING(claim_id) GROUP BY 1""")
    assert all(n > 3000 for _, n, _ in rows)
    rates = [d / n for _, n, d in rows]
    assert max(rates) - min(rates) > 0.02  # synthetic hospitals differ (by design)


def test_claim_ids_unique_and_well_formed(sql):
    ids = [r[0] for r in sql("SELECT claim_id FROM claims")]
    assert len(set(ids)) == len(ids)
    assert all(re.fullmatch(r"CLM-\d{7}", i) for i in ids)


def test_status_and_authorization_values_are_valid(sql):
    statuses = {r[0] for r in sql("SELECT DISTINCT claim_status FROM claim_outcomes")}
    assert statuses == {s.value for s in ClaimStatus}
    auths = {r[0] for r in sql("SELECT DISTINCT authorization_status FROM claims")}
    assert auths <= {a.value for a in AuthorizationStatus}


def test_outcome_consistency(sql):
    # denied <=> has reason; denied paid 0; pending has no adjudication/paid; paid has positive amount
    assert sql("SELECT COUNT(*) FROM claim_outcomes WHERE (claim_status='DENIED') != (denial_reason_code IS NOT NULL)")[0][0] == 0
    assert sql("SELECT COUNT(*) FROM claim_outcomes WHERE claim_status='DENIED' AND paid_amount_cents != 0")[0][0] == 0
    assert sql("SELECT COUNT(*) FROM claim_outcomes WHERE claim_status='PENDING' AND (adjudication_date IS NOT NULL OR paid_amount_cents IS NOT NULL)")[0][0] == 0
    assert sql("SELECT COUNT(*) FROM claim_outcomes WHERE claim_status='PAID' AND paid_amount_cents <= 0")[0][0] == 0


def test_money_is_positive_integer_cents_and_paid_never_exceeds_billed(sql):
    assert sql("SELECT COUNT(*) FROM claims WHERE billed_amount_cents <= 0")[0][0] == 0
    assert sql("SELECT COUNT(*) FROM claims WHERE typeof(billed_amount_cents) != 'integer'")[0][0] == 0
    assert sql("""SELECT COUNT(*) FROM claims c JOIN claim_outcomes o USING(claim_id)
                  WHERE o.paid_amount_cents > c.billed_amount_cents""")[0][0] == 0


def test_dates_are_logical(sql):
    assert sql("SELECT COUNT(*) FROM claims WHERE submission_date < date_of_service")[0][0] == 0
    assert sql("""SELECT COUNT(*) FROM claims c JOIN claim_outcomes o USING(claim_id)
                  WHERE o.adjudication_date < c.submission_date""")[0][0] == 0


def test_authorization_missing_denials_only_when_auth_not_obtained(sql):
    assert sql("""SELECT COUNT(*) FROM claims c JOIN claim_outcomes o USING(claim_id)
                  WHERE o.denial_reason_code='AUTH_MISSING' AND c.authorization_status != 'NOT_OBTAINED'""")[0][0] == 0


def test_no_leakage_claims_table_and_feature_view_have_no_outcome_columns(engine):
    insp = inspect(engine)
    claim_cols = {c["name"] for c in insp.get_columns("claims")}
    assert not (claim_cols & OUTCOME_COLUMNS)
    view_cols = {c["name"] for c in insp.get_columns("claim_features")}
    assert not (view_cols & OUTCOME_COLUMNS)
    assert {"authorization_status", "billed_amount_cents", "submission_lag_days"} <= view_cols


def test_indexes_exist(engine):
    claim_idx = {i["name"] for i in inspect(engine).get_indexes("claims")}
    outcome_idx = {i["name"] for i in inspect(engine).get_indexes("claim_outcomes")}
    assert {"ix_claims_hospital", "ix_claims_payer", "ix_claims_submission_date", "ix_claims_auth_status",
            "ix_claims_patient", "ix_claims_hospital_date"} <= claim_idx
    assert {"ix_outcomes_status", "ix_outcomes_reason", "ix_outcomes_status_reason"} <= outcome_idx


def test_data_looks_synthetic(sql):
    assert all(re.fullmatch(r"PT-\d{7}", r[0]) for r in sql("SELECT DISTINCT patient_id FROM claims LIMIT 500"))
    assert all(r[0].startswith("PRC-") for r in sql("SELECT procedure_code FROM procedures"))


def _fingerprint(seed: int, n: int = 1500):
    eng = create_engine("sqlite://")
    generate(eng, n_claims=n, seed=seed)
    with eng.connect() as c:
        return c.execute(text(
            "SELECT c.claim_id, c.hospital_id, c.billed_amount_cents, o.claim_status, o.denial_reason_code "
            "FROM claims c JOIN claim_outcomes o USING(claim_id) ORDER BY 1")).all()


def test_generation_is_reproducible_for_a_fixed_seed():
    assert _fingerprint(42) == _fingerprint(42)
    assert _fingerprint(42) != _fingerprint(7)
