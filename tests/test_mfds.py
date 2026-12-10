"""MFDS tool: real rule table, real verdicts, real limits."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_single_ingredient_text_gets_a_verdict(client: TestClient):
    r = client.post("/v1/mfds/compliance-check",
                    json={"productName": "Draft", "inciText": "Water, Glycerin, Phenoxyethanol"})
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True and body["tool"] == "mfds.compliance_check"
    row = body["data"]["results"][0]
    assert row["verdict"] == "restricted"
    hit = row["restricted_ingredients"][0]
    assert hit["ingredient"] == "Phenoxyethanol"
    assert hit["limit"] == "1.0%"
    assert hit["reference"].endswith("별표 2")
    assert body["meta"]["units"] == 1
    assert body["meta"]["units_label"] == "products_checked"


def test_prohibited_ingredient_in_korean_is_flagged(client: TestClient):
    r = client.post("/v1/mfds/compliance-check", json={"inciText": "정제수, 글리세린, 히드로퀴논"})
    row = r.json()["data"]["results"][0]
    assert row["verdict"] == "prohibited"
    assert row["prohibited_ingredients"][0]["name_ko"] == "히드로퀴논"
    assert row["prohibited_ingredients"][0]["cas"] == ["123-31-9"]


def test_batch_returns_one_row_per_product_and_counts_units(client: TestClient):
    payload = {"products": [
        {"name": "Sun", "inci": "Water, Ethylhexyl Methoxycinnamate, Phenoxyethanol"},
        {"name": "Toner", "inci": ["Water", "Butylene Glycol"]},
    ]}
    body = client.post("/v1/mfds/compliance-check", json=payload).json()
    assert len(body["data"]["results"]) == 2
    assert body["meta"]["units"] == 2
    assert body["data"]["report"]["products_checked"] == 2
    limits = {h["ingredient"]: h["limit"] for h in body["data"]["results"][0]["restricted_ingredients"]}
    assert limits["Ethylhexyl Methoxycinnamate"] == "7.5%"


def test_empty_input_is_422(client: TestClient):
    r = client.post("/v1/mfds/compliance-check", json={"products": []})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_input"


def test_product_cap_is_enforced(settings: Settings):
    small = Settings(api_keys=settings.api_keys, env="test", max_mfds_products=2)
    app = create_app(small)
    client = TestClient(app)
    client.headers.update({"X-API-Key": settings.api_keys[0]})
    payload = {"products": [{"name": f"P{i}", "inci": "Water"} for i in range(3)]}
    r = client.post("/v1/mfds/compliance-check", json=payload)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "too_many_products"
