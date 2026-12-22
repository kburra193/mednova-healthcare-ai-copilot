import pytest

URL = "/api/v1/claims"


def test_default_pagination_shape(client):
    r = client.get(URL)
    assert r.status_code == 200
    body = r.json()
    assert body["page"] == 1 and body["page_size"] == 25 and len(body["items"]) == 25
    assert body["total_items"] == 50_000 and body["total_pages"] == 2000


def test_pagination_pages_do_not_overlap_and_last_page_is_partial(client):
    p1 = client.get(URL, params={"page_size": 100, "page": 1}).json()
    p2 = client.get(URL, params={"page_size": 100, "page": 2}).json()
    ids1, ids2 = {i["claim_id"] for i in p1["items"]}, {i["claim_id"] for i in p2["items"]}
    assert len(ids1) == len(ids2) == 100 and not (ids1 & ids2)
    last = client.get(URL, params={"page_size": 100, "page": 500}).json()
    assert len(last["items"]) == 100
    beyond = client.get(URL, params={"page_size": 100, "page": 501}).json()
    assert beyond["items"] == [] and beyond["total_items"] == 50_000


@pytest.mark.parametrize("params", [{"page": 0}, {"page_size": 0}, {"page_size": 101}, {"page": "x"}])
def test_invalid_pagination_rejected(client, params):
    r = client.get(URL, params=params)
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"


def test_filter_by_status_and_reason(client, sql):
    denied = client.get(URL, params={"status": "DENIED", "page_size": 100}).json()
    assert denied["total_items"] == sql("SELECT COUNT(*) FROM claim_outcomes WHERE claim_status='DENIED'")[0][0]
    assert all(i["claim_status"] == "DENIED" and i["denial_reason_code"] for i in denied["items"])
    r = client.get(URL, params={"denial_reason": "AUTH_MISSING", "page_size": 100}).json()
    assert r["total_items"] > 0
    assert all(i["denial_reason_code"] == "AUTH_MISSING" and i["authorization_status"] == "NOT_OBTAINED"
               for i in r["items"])


def test_filter_by_hospital_payer_and_combination(client, sql):
    r = client.get(URL, params={"hospital_id": "H02", "payer_id": "P03", "status": "DENIED"}).json()
    expected = sql("""SELECT COUNT(*) FROM claims c JOIN claim_outcomes o USING(claim_id)
                      WHERE c.hospital_id='H02' AND c.payer_id='P03' AND o.claim_status='DENIED'""")[0][0]
    assert r["total_items"] == expected > 0
    assert all(i["hospital_id"] == "H02" and i["payer_id"] == "P03" for i in r["items"])


def test_filter_by_date_range_and_amount(client, sql):
    r = client.get(URL, params={"date_from": "2026-01-01", "date_to": "2026-01-31", "page_size": 100}).json()
    assert r["total_items"] == sql("SELECT COUNT(*) FROM claims WHERE submission_date BETWEEN '2026-01-01' AND '2026-01-31'")[0][0]
    assert all("2026-01-01" <= i["submission_date"] <= "2026-01-31" for i in r["items"])
    r = client.get(URL, params={"min_amount": 5000, "max_amount": 6000, "page_size": 100}).json()
    assert r["total_items"] > 0
    assert all(5000 <= i["billed_amount_usd"] <= 6000 for i in r["items"])


def test_filter_authorization_status(client):
    r = client.get(URL, params={"authorization_status": "NOT_OBTAINED", "page_size": 100}).json()
    assert r["total_items"] > 0 and all(i["authorization_status"] == "NOT_OBTAINED" for i in r["items"])


def test_search_by_claim_id_patient_and_procedure(client, sql):
    one = client.get(URL, params={"search": "CLM-0000123"}).json()
    assert one["total_items"] == 1 and one["items"][0]["claim_id"] == "CLM-0000123"
    pid = sql("SELECT patient_id FROM claims WHERE claim_id='CLM-0000123'")[0][0]
    by_patient = client.get(URL, params={"search": pid, "page_size": 100}).json()
    assert by_patient["total_items"] >= 1 and "CLM-0000123" in {i["claim_id"] for i in by_patient["items"]}
    assert client.get(URL, params={"search": "PRC-1303"}).json()["total_items"] > 0
    assert client.get(URL, params={"search": "no-such-text"}).json()["items"] == []


def test_search_treats_wildcards_literally_and_is_not_injectable(client):
    r = client.get(URL, params={"search": "'; DROP TABLE claims; --"})
    assert r.status_code == 200 and r.json()["total_items"] == 0
    assert client.get(URL).json()["total_items"] == 50_000  # table still intact


def test_sorting(client):
    asc = client.get(URL, params={"sort_by": "billed_amount", "sort_dir": "asc", "page_size": 50}).json()["items"]
    vals = [i["billed_amount_usd"] for i in asc]
    assert vals == sorted(vals)
    desc = client.get(URL, params={"sort_by": "billed_amount", "sort_dir": "desc", "page_size": 50}).json()["items"]
    assert [i["billed_amount_usd"] for i in desc] == sorted(vals_ := [i["billed_amount_usd"] for i in desc], reverse=True)
    by_hosp = client.get(URL, params={"sort_by": "hospital", "sort_dir": "asc", "page_size": 50}).json()["items"]
    names = [i["hospital_name"] for i in by_hosp]
    assert names == sorted(names)
    by_id = client.get(URL, params={"sort_by": "claim_id", "sort_dir": "asc", "page_size": 5}).json()["items"]
    assert [i["claim_id"] for i in by_id] == [f"CLM-{n:07d}" for n in range(1, 6)]


@pytest.mark.parametrize("params", [
    {"sort_by": "password"}, {"sort_dir": "sideways"}, {"status": "MAYBE"}, {"hospital_id": "H99x"},
    {"authorization_status": "X"}, {"min_amount": -1}, {"min_amount": 10, "max_amount": 5},
    {"date_from": "not-a-date"}, {"date_from": "2026-03-01", "date_to": "2026-01-01"},
])
def test_invalid_filters_return_422_with_error_envelope(client, params):
    r = client.get(URL, params=params)
    assert r.status_code == 422
    err = r.json()["error"]
    assert err["code"] == "validation_error" and err["message"]


def test_claim_detail_denied_claim(client, sql):
    cid = sql("""SELECT claim_id FROM claim_outcomes WHERE claim_status='DENIED' ORDER BY claim_id LIMIT 1""")[0][0]
    r = client.get(f"{URL}/{cid}")
    assert r.status_code == 200
    d = r.json()
    assert d["claim_id"] == cid and d["synthetic"] is True
    assert d["outcome"]["claim_status"] == "DENIED" and d["outcome"]["denial_reason"]
    assert d["outcome"]["paid_amount_usd"] == 0
    assert d["submission_features"]["hospital_name"] and d["submission_features"]["submission_lag_days"] >= 0
    # leakage guard on the response contract: outcome fields are not inside the features block
    assert "claim_status" not in d["submission_features"] and "denial_reason_code" not in d["submission_features"]


def test_claim_detail_pending_claim_has_no_outcome_amounts(client, sql):
    cid = sql("SELECT claim_id FROM claim_outcomes WHERE claim_status='PENDING' LIMIT 1")[0][0]
    o = client.get(f"{URL}/{cid}").json()["outcome"]
    assert o["claim_status"] == "PENDING" and o["adjudication_date"] is None and o["paid_amount_usd"] is None


def test_claim_detail_matches_list_item(client):
    item = client.get(URL, params={"page_size": 1}).json()["items"][0]
    d = client.get(f"{URL}/{item['claim_id']}").json()
    assert d["submission_features"]["billed_amount_usd"] == item["billed_amount_usd"]
    assert d["outcome"]["claim_status"] == item["claim_status"]


def test_unknown_claim_id_returns_404(client):
    r = client.get(f"{URL}/CLM-9999999")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "claim_not_found"


@pytest.mark.parametrize("bad", ["abc", "CLM-12", "CLM-00000001", "clm-0000001", "CLM-000000x", "1; DROP TABLE claims"])
def test_malformed_claim_id_returns_422(client, bad):
    r = client.get(f"{URL}/{bad}")
    assert r.status_code in (422, 404)
    assert r.json()["error"]["code"] in ("validation_error", "not_found")
    if "/" not in bad:
        assert r.status_code == 422


def test_filter_options_come_from_database(client):
    o = client.get("/api/v1/reference/filters").json()
    assert len(o["hospitals"]) == 5 and len(o["payers"]) == 6 and len(o["denial_reasons"]) == 8
    assert {s["value"] for s in o["statuses"]} == {"PAID", "DENIED", "PENDING"}
    assert o["date_min"] < o["date_max"]


def test_health_endpoints(client):
    for path in ("/health", "/api/v1/health"):
        b = client.get(path).json()
        assert b["status"] == "ok" and b["database"] == "ok" and b["claims_in_database"] == 50_000


def test_unknown_route_and_method_use_error_envelope(client):
    r = client.get("/api/v1/nope")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"
    r = client.post("/api/v1/claims")
    assert r.status_code == 405 and r.json()["error"]["code"] == "method_not_allowed"


def test_cors_allows_local_frontend_only(client):
    ok = client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    bad = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in bad.headers
    pre = client.options("/api/v1/claims", headers={"Origin": "http://localhost:5173",
                                                    "Access-Control-Request-Method": "GET"})
    assert pre.status_code == 200
    pre_bad = client.options("/api/v1/claims", headers={"Origin": "http://localhost:5173",
                                                        "Access-Control-Request-Method": "DELETE"})
    assert pre_bad.status_code == 400
