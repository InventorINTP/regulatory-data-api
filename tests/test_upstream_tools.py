"""openFDA radar and SEC EDGAR tools against fake upstream transports."""
from __future__ import annotations

from fastapi.testclient import TestClient


def test_fda_clearance_carries_a_signal(client: TestClient):
    r = client.post("/v1/fda/aesthetic-radar",
                    json={"mode": "new_510k_clearances", "keywords": ["picosecond laser"],
                          "daysBack": 180, "maxItems": 10})
    assert r.status_code == 200, r.text
    body = r.json()
    items = body["data"]["items"]
    assert len(items) == 1
    assert items[0]["k_number"] == "K260001"
    assert items[0]["risk_or_catalyst_signal"] == "NEW_CLEARANCE"
    assert body["data"]["summary"]["mode"] == "new_510k_clearances"
    assert body["meta"]["units"] == 1
    # the query that produced the rows is returned so the buyer can reproduce it
    assert body["data"]["queries"][0]["url"].startswith("https://api.fda.gov/device/510k.json")


def test_fda_invalid_preset_is_422(client: TestClient):
    r = client.post("/v1/fda/aesthetic-radar", json={"aestheticPresets": ["not_a_preset"]})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_input"


def test_fda_max_items_cap(settings, client: TestClient):
    r = client.post("/v1/fda/aesthetic-radar", json={"mode": "new_510k_clearances", "maxItems": 500})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "too_many_items"


def test_fda_upstream_failure_is_502(failing_client: TestClient):
    r = failing_client.post("/v1/fda/aesthetic-radar",
                            json={"mode": "new_510k_clearances", "keywords": ["laser"]})
    assert r.status_code == 502
    assert r.json()["error"]["code"] == "upstream_error"


def test_sec_company_filings_and_xbrl(client: TestClient):
    r = client.post("/v1/sec/edgar",
                    json={"mode": "company_filings", "cikOrTicker": "EXDV",
                          "forms": ["10-K", "8-K"], "sinceDate": "2025-01-01", "maxItems": 10})
    assert r.status_code == 200, r.text
    body = r.json()
    items = body["data"]["items"]
    assert len(items) == 2
    assert {i["form_type"] for i in items} == {"10-K", "8-K"}
    assert items[0]["cik"] == "0000320193"
    assert body["data"]["summary"]["returned"] == 2
    assert body["meta"]["units_label"] == "filings"


def test_sec_invalid_mode_is_422(client: TestClient):
    r = client.post("/v1/sec/edgar", json={"mode": "not_a_mode"})
    assert r.status_code == 422


def test_sec_upstream_failure_is_502(failing_client: TestClient):
    r = failing_client.post("/v1/sec/edgar", json={"mode": "company_filings", "cikOrTicker": "EXDV"})
    assert r.status_code == 502
