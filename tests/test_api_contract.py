"""Health, service card, OpenAPI contract and auth behaviour."""
from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import ConfigError, Settings
from app.main import create_app
from tests.conftest import API_KEY, TOOL_NAMES

TOOL_PATHS = {"/v1/mfds/compliance-check", "/v1/fda/aesthetic-radar", "/v1/sec/edgar",
              "/v1/kr/food/recalls", "/v1/kr/food/test-failures", "/v1/kr/food/enforcement"}


def test_healthz_is_open_and_reports_assets(anon_client: TestClient):
    r = anon_client.get("/healthz")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["mfds_table"] is True          # the bundled rule table really shipped
    assert body["auth_required"] is True
    assert body["caps"]["mfds_products"] == 200


def test_root_lists_tools_without_auth(anon_client: TestClient):
    r = anon_client.get("/")
    assert r.status_code == 200
    names = {t["name"] for t in r.json()["tools"]}
    assert names == TOOL_NAMES


def test_openapi_has_every_route_and_security_scheme(anon_client: TestClient):
    spec = anon_client.get("/openapi.json").json()
    assert set(spec["paths"]) >= TOOL_PATHS | {"/mcp", "/mcp/messages", "/healthz"}
    schemes = spec.get("components", {}).get("securitySchemes", {})
    assert any(s.get("type") in {"apiKey", "http"} for s in schemes.values()), schemes
    # every data endpoint must advertise a security requirement
    for path in TOOL_PATHS:
        post = spec["paths"][path]["post"]
        assert post.get("security"), f"{path} has no security requirement"


def test_actors_catalogue_exposes_json_schema(client: TestClient):
    r = client.get("/v1/actors")
    assert r.status_code == 200
    tools = {t["name"]: t for t in r.json()["tools"]}
    schema = tools["mfds.compliance_check"]["input_schema"]
    assert "products" in schema["properties"]
    assert tools["fda.aesthetic_radar"]["units"] == "records"


def test_mfds_table_endpoint_reports_rule_provenance(client: TestClient):
    r = client.get("/v1/meta/mfds-table")
    body = r.json()
    assert r.status_code == 200
    assert "제2026-19호" in body["data"]["regulatory_source"]
    assert body["data"]["coverage"]["prohibited_annex1"] >= 1000


def test_missing_key_is_401(anon_client: TestClient):
    r = anon_client.post("/v1/mfds/compliance-check", json={"inciText": "Water"})
    assert r.status_code == 401
    body = r.json()
    assert body["ok"] is False and body["error"]["code"] == "unauthorized"


def test_wrong_key_is_403(anon_client: TestClient):
    r = anon_client.post("/v1/mfds/compliance-check", json={"inciText": "Water"},
                         headers={"X-API-Key": "nope-nope-nope-nope"})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "forbidden"


def test_bearer_token_is_accepted(anon_client: TestClient):
    r = anon_client.post("/v1/mfds/compliance-check", json={"inciText": "Water, Glycerin"},
                         headers={"Authorization": f"Bearer {API_KEY}"})
    assert r.status_code == 200


def test_gateway_secret_is_accepted_without_a_buyer_key():
    # RapidAPI (Firewall Settings on) stamps every proxied call with
    # X-RapidAPI-Proxy-Secret; the backend accepts it when GATEWAY_SECRETS holds it.
    settings = Settings(api_keys=(API_KEY,), gateway_secrets=("proxy-secret-0123456789",),
                        env="test", openfda_min_interval=0.0)
    app = create_app(settings, openfda_transport=httpx.MockTransport(lambda r: httpx.Response(404)))
    with TestClient(app) as c:
        ok = c.post("/v1/mfds/compliance-check", json={"inciText": "Water"},
                    headers={"X-RapidAPI-Proxy-Secret": "proxy-secret-0123456789"})
        bad = c.post("/v1/mfds/compliance-check", json={"inciText": "Water"},
                     headers={"X-RapidAPI-Proxy-Secret": "wrong-secret-0123456789"})
    assert ok.status_code == 200
    assert bad.status_code == 401



def test_no_keys_configured_fails_closed():
    # A deployment with no key must not serve data, even to a caller sending one.
    settings = Settings(api_keys=(), env="test")
    app = create_app(settings, openfda_transport=httpx.MockTransport(lambda r: httpx.Response(404)))
    with TestClient(app) as c:
        r = c.post("/v1/mfds/compliance-check", json={"inciText": "Water"},
                   headers={"X-API-Key": "anything"})
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "not_configured"


def test_production_without_key_refuses_to_build(monkeypatch, tmp_path):
    monkeypatch.delenv("API_SECRET_KEY", raising=False)
    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(ConfigError):
        Settings.from_env()


def test_short_keys_are_rejected(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("API_SECRET_KEY", "short")
    with pytest.raises(ConfigError):
        Settings.from_env()


def test_validation_error_is_compact_json(anon_client: TestClient):
    r = anon_client.post("/v1/mfds/compliance-check", json={"products": "not-a-list"},
                         headers={"X-API-Key": API_KEY})
    assert r.status_code == 422
    body = r.json()
    assert body["ok"] is False
    assert body["error"]["code"] == "invalid_request"
    assert "products" in body["error"]["message"]


def test_unknown_field_is_rejected(anon_client: TestClient):
    r = anon_client.post("/v1/mfds/compliance-check",
                         json={"inciText": "Water", "tablePath": "/etc/passwd"},
                         headers={"X-API-Key": API_KEY})
    assert r.status_code == 422  # extra="forbid" keeps internal paths out of reach
