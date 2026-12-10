"""Test fixtures.

The app is built with explicit settings and fake HTTP transports, so the suite
never touches openFDA or the SEC and never needs a real API key.
"""
from __future__ import annotations

import os
from datetime import date, timedelta

# Set before importing app.* so the module-level create_app() in app.main finds a
# test configuration instead of refusing to start.
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("API_SECRET_KEY", "test-key-0123456789abcdef")

import httpx  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402

API_KEY = "test-key-0123456789abcdef"


def _recent(days: int) -> str:
    return (date.today() - timedelta(days=days)).isoformat()


K510_RECORD = {
    "k_number": "K260001",
    "decision_date": _recent(10),
    "date_received": _recent(110),
    "device_name": "Test Picosecond Laser System",
    "applicant": "Example Aesthetics Co., Ltd.",
    "product_code": "GEX",
    "decision_code": "SESE",
    "decision_description": "Substantially Equivalent",
    "clearance_type": "Traditional",
    "advisory_committee": "SU",
    "advisory_committee_description": "General, Plastic Surgery",
    "device_class": "2",
    "regulation_number": "878.4810",
    "third_party_review": "N",
    "city": "Seoul",
    "state": "",
    "country": "KR",
    "statement_or_summary": "Summary",
}


def openfda_handler(request: httpx.Request) -> httpx.Response:
    params = request.url.params
    path = request.url.path
    if "count" in params:
        field = params["count"]
        if field == "event_type.exact":
            rows = [{"term": "INJURY", "count": "3"}, {"term": "MALFUNCTION", "count": "2"}]
        else:
            rows = [{"term": "Burn", "count": "4"}]
        return httpx.Response(200, json={"results": rows})
    if path.endswith("510k.json"):
        return httpx.Response(200, json={
            "meta": {"results": {"skip": 0, "limit": 100, "total": 1}},
            "results": [K510_RECORD],
        })
    return httpx.Response(200, json={"meta": {"results": {"skip": 0, "limit": 100, "total": 0}},
                                     "results": []})


SUBMISSIONS = {
    "cik": "320193",
    "name": "Example Devices Inc.",
    "tickers": ["EXDV"],
    "sic": "3841",
    "sicDescription": "Surgical & Medical Instruments",
    "filings": {"recent": {
        "form": ["10-K", "8-K", "D"],
        "filingDate": [_recent(30), _recent(20), _recent(5)],
        "accessionNumber": ["0000320193-26-000001", "0000320193-26-000002", "0000320193-26-000003"],
        "primaryDocument": ["exdv-10k.htm", "exdv-8k.htm", "primary_doc.xml"],
        "reportDate": [_recent(45), _recent(20), _recent(5)],
    }},
}

COMPANYFACTS = {
    "cik": 320193,
    "facts": {"us-gaap": {"Revenues": {"units": {"USD": [
        {"start": _recent(400), "end": _recent(35), "val": 12_500_000, "fy": 2026, "fp": "FY", "form": "10-K", "filed": _recent(30)},
    ]}}}},
}


def sec_handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if "/submissions/" in path:
        return httpx.Response(200, json=SUBMISSIONS)
    if "/companyfacts/" in path:
        return httpx.Response(200, json=COMPANYFACTS)
    if path.endswith("company_tickers.json"):
        return httpx.Response(200, json={"0": {"cik_str": 320193, "ticker": "EXDV",
                                               "title": "Example Devices Inc."}})
    return httpx.Response(404, json={"error": "not in test fixture"})


def failing_handler(request: httpx.Request) -> httpx.Response:
    # 400 is non-retryable for both clients; openFDA treats 404 as "no matches", so it
    # would not exercise the failure path.
    return httpx.Response(400, json={"error": {"code": "INVALID", "message": "bad request"}})


@pytest.fixture()
def settings() -> Settings:
    return Settings(
        api_keys=(API_KEY,),
        env="test",
        openfda_min_interval=0.0,
        sec_contact_email="ops@example.com",
        max_mfds_products=200,
        max_fda_items=200,
        max_sec_items=200,
    )


def _client(settings: Settings, *, openfda=openfda_handler, sec=sec_handler) -> TestClient:
    app = create_app(settings, openfda_transport=httpx.MockTransport(openfda),
                     sec_transport=httpx.MockTransport(sec))
    return TestClient(app)


@pytest.fixture()
def client(settings: Settings) -> TestClient:
    with _client(settings) as c:
        c.headers.update({"X-API-Key": API_KEY})
        yield c


@pytest.fixture()
def anon_client(settings: Settings) -> TestClient:
    with _client(settings) as c:
        yield c


@pytest.fixture()
def failing_client(settings: Settings) -> TestClient:
    with _client(settings, openfda=failing_handler, sec=failing_handler) as c:
        c.headers.update({"X-API-Key": API_KEY})
        yield c
