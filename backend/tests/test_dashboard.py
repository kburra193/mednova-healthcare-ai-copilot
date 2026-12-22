import pytest


def test_summary_reconciles_with_database(client, sql):
    s = client.get("/api/v1/dashboard/summary").json()
    total, denied, paid, pending = sql(
        """SELECT COUNT(*), SUM(claim_status='DENIED'), SUM(claim_status='PAID'), SUM(claim_status='PENDING')
           FROM claim_outcomes""")[0]
    assert s["total_claims"] == total == 50_000
    assert (s["denied_claims"], s["paid_claims"], s["pending_claims"]) == (denied, paid, pending)
    assert s["denied_claims"] + s["paid_claims"] + s["pending_claims"] == s["total_claims"]
    assert s["denial_rate"] == pytest.approx(denied / total, abs=1e-4)
    assert s["adjudicated_denial_rate"] == pytest.approx(denied / (denied + paid), abs=1e-4)
    billed = sql("SELECT SUM(billed_amount_cents) FROM claims")[0][0]
    denied_billed = sql("""SELECT SUM(c.billed_amount_cents) FROM claims c JOIN claim_outcomes o USING(claim_id)
                           WHERE o.claim_status='DENIED'""")[0][0]
    paid_amt = sql("SELECT SUM(paid_amount_cents) FROM claim_outcomes")[0][0]
    assert s["total_billed_usd"] == pytest.approx(billed / 100, abs=0.005)
    assert s["denied_billed_usd"] == pytest.approx(denied_billed / 100, abs=0.005)
    assert s["paid_amount_usd"] == pytest.approx(paid_amt / 100, abs=0.005)
    noauth = sql("""SELECT COUNT(*) FROM claims c JOIN claim_outcomes o USING(claim_id)
                    WHERE o.claim_status='DENIED' AND c.authorization_status='NOT_OBTAINED'""")[0][0]
    assert s["denied_missing_authorization"] == noauth


def test_hospital_breakdown_reconciles(client, sql):
    rows = client.get("/api/v1/dashboard/denials-by-hospital").json()
    s = client.get("/api/v1/dashboard/summary").json()
    assert len(rows) == 5
    assert sum(r["total_claims"] for r in rows) == s["total_claims"]
    assert sum(r["denied_claims"] for r in rows) == s["denied_claims"]
    assert sum(r["denied_billed_usd"] for r in rows) == pytest.approx(s["denied_billed_usd"], abs=0.05)
    expected = {h: (n, d) for h, n, d in sql(
        """SELECT c.hospital_id, COUNT(*), SUM(o.claim_status='DENIED')
           FROM claims c JOIN claim_outcomes o USING(claim_id) GROUP BY 1""")}
    for r in rows:
        n, d = expected[r["hospital_id"]]
        assert (r["total_claims"], r["denied_claims"]) == (n, d)
        assert r["denial_rate"] == pytest.approx(d / n, abs=1e-4)


def test_reason_breakdown_reconciles(client, sql):
    rows = client.get("/api/v1/dashboard/denials-by-reason").json()
    s = client.get("/api/v1/dashboard/summary").json()
    assert sum(r["denied_claims"] for r in rows) == s["denied_claims"]
    assert sum(r["share_of_denials"] for r in rows) == pytest.approx(1.0, abs=0.001)
    counts = [r["denied_claims"] for r in rows]
    assert counts == sorted(counts, reverse=True)
    expected = dict(sql("SELECT denial_reason_code, COUNT(*) FROM claim_outcomes WHERE claim_status='DENIED' GROUP BY 1"))
    assert {r["reason_code"]: r["denied_claims"] for r in rows} == expected


def test_monthly_trend_reconciles(client):
    rows = client.get("/api/v1/dashboard/denials-by-month").json()
    s = client.get("/api/v1/dashboard/summary").json()
    assert sum(r["total_claims"] for r in rows) == s["total_claims"]
    assert sum(r["denied_claims"] for r in rows) == s["denied_claims"]
    assert [r["month"] for r in rows] == sorted(r["month"] for r in rows)


def test_dashboard_filters_apply_consistently(client, sql):
    s = client.get("/api/v1/dashboard/summary", params={"hospital_id": "H01"}).json()
    total, denied = sql("""SELECT COUNT(*), SUM(o.claim_status='DENIED') FROM claims c
                           JOIN claim_outcomes o USING(claim_id) WHERE c.hospital_id='H01'""")[0]
    assert (s["total_claims"], s["denied_claims"]) == (total, denied)
    by_h = client.get("/api/v1/dashboard/denials-by-hospital", params={"hospital_id": "H01"}).json()
    assert [r["hospital_id"] for r in by_h] == ["H01"]


def test_dashboard_rejects_bad_filters(client):
    assert client.get("/api/v1/dashboard/summary", params={"hospital_id": "XX"}).status_code == 422
    r = client.get("/api/v1/dashboard/summary", params={"date_from": "2026-02-01", "date_to": "2026-01-01"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"


def test_empty_filter_result_returns_zeros_not_errors(client):
    s = client.get("/api/v1/dashboard/summary", params={"date_from": "2030-01-01"}).json()
    assert s["total_claims"] == 0 and s["denial_rate"] == 0 and s["adjudicated_denial_rate"] is None
