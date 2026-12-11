"""`legal_basis` and `sourceErrors`: what a clean-looking answer is allowed to claim."""
from __future__ import annotations

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app import provenance
from app.provenance import CURRENT_NOTICES, mfds_source_errors, source_error
from tests.conftest import API_KEY, _client, kr_food_handler


def _kinds(data: dict) -> set[str]:
    return {e["kind"] for e in data["sourceErrors"]}


# --------------------------------------------------------------------------- MFDS
def test_restricted_flag_cites_annex_2_and_its_parent_article(client: TestClient):
    data = client.post("/v1/mfds/compliance-check",
                       json={"inciText": "Water, Glycerin, Phenoxyethanol"}).json()["data"]
    flag = data["results"][0]["restricted_ingredients"][0]
    basis = flag["legal_basis"]
    assert basis["instrument"] == "화장품 안전기준 등에 관한 규정"
    assert basis["provision"] == "별표 2"
    assert basis["parent_act"] == "화장품법 제8조제2항"
    assert basis["effect"] == "restricted"
    assert basis["table_edition"] == data["report"]["regulation_reference"]
    assert flag["reference"].endswith("별표 2")          # existing field is unchanged


def test_prohibited_flag_cites_annex_1(client: TestClient):
    data = client.post("/v1/mfds/compliance-check",
                       json={"inciText": "정제수, 글리세린, 히드로퀴논"}).json()["data"]
    basis = data["results"][0]["prohibited_ingredients"][0]["legal_basis"]
    assert (basis["provision"], basis["effect"]) == ("별표 1", "prohibited")
    assert basis["parent_act"] == "화장품법 제8조제1항"


def test_allergen_is_a_labelling_duty_not_a_safety_standard_annex(client: TestClient):
    data = client.post("/v1/mfds/compliance-check",
                       json={"inciText": "Water, Limonene"}).json()["data"]
    flag = data["results"][0]["fragrance_allergens"][0]
    assert flag["legal_basis"]["effect"] == "labelling_required"
    assert "알레르기 유발성분 표시에 관한 규정" in flag["legal_basis"]["instrument"]
    assert "별표 2" not in flag["reference"]             # was mis-cited as Annex 2 before


def test_clean_result_still_names_what_it_was_screened_against(client: TestClient):
    data = client.post("/v1/mfds/compliance-check",
                       json={"inciText": "정제수, 글리세린"}).json()["data"]
    assert data["results"][0]["verdict"] == "no_restriction_found"
    assert {i["key"] for i in data["legal_basis"]} == {"cosmetic_safety_standard", "allergen_labelling"}


def test_english_only_list_is_warned_that_annex_1_is_only_partly_covered(client: TestClient):
    data = client.post("/v1/mfds/compliance-check",
                       json={"inciText": "Water, Glycerin, Sodium Hyaluronate"}).json()["data"]
    assert data["results"][0]["verdict"] == "no_restriction_found"
    warn = next(e for e in data["sourceErrors"] if e["kind"] == "english_names_partial_annex1")
    assert warn["severity"] == "warning"
    assert warn["affected_results"] == [0]
    assert warn["annex1_entries"] == 1077
    assert 0 < warn["annex1_english_names"] < warn["annex1_entries"]


def test_english_banned_ingredient_is_flagged(client: TestClient):
    data = client.post("/v1/mfds/compliance-check",
                       json={"inciText": "Water, Hydroquinone, Glycerin"}).json()["data"]
    row = data["results"][0]
    assert row["verdict"] == "prohibited"
    flag = row["prohibited_ingredients"][0]
    assert flag["ingredient"] == "Hydroquinone"
    assert flag["legal_basis"]["provision"] == "별표 1"
    assert flag["reference"] == "MFDS 고시 제2026-19호 별표 1"
    # the flag explains itself without the Korean list
    assert "english_names_partial_annex1" not in _kinds(data)


@pytest.mark.parametrize("name,kind", [
    ("Hydroquinone", "prohibited"),          # CosIng INCI name
    ("Lead acetate", "prohibited"),           # EU Annex II wording, joined on CAS
    ("Naphthalene", "prohibited"),
    ("Phenoxyethanol", "restricted"),         # CosIng INCI, Annex 2
    ("DMDM Hydantoin", "restricted"),
    ("Not A Real Ingredient", None),          # unknown: never guessed into a flag
])
def test_english_names_match_by_cas_evidence_only(client: TestClient, name, kind):
    data = client.post("/v1/mfds/compliance-check", json={"inciText": name}).json()["data"]
    row = data["results"][0]
    if kind is None:
        assert row["verdict"] == "no_restriction_found"
        return
    assert row["verdict"] == kind


def test_korean_list_has_no_english_name_warning(client: TestClient):
    data = client.post("/v1/mfds/compliance-check",
                       json={"inciText": "정제수, 글리세린, 히드로퀴논"}).json()["data"]
    assert "english_names_partial_annex1" not in _kinds(data)
    assert "english_names_unavailable_annex1" not in _kinds(data)


def test_batch_marks_only_the_english_product(client: TestClient):
    data = client.post("/v1/mfds/compliance-check", json={"products": [
        {"name": "KO", "inci": "정제수, 글리세린"},
        {"name": "EN", "inci": "Water, Glycerin, Sodium Hyaluronate"}]}).json()["data"]
    warn = next(e for e in data["sourceErrors"] if e["kind"] == "english_names_partial_annex1")
    assert warn["affected_results"] == [1]


def test_superseded_table_warning_clears_once_the_table_names_the_current_notice():
    stale = mfds_source_errors([], "화장품 안전기준 등에 관한 규정 (식약처 고시 제2025-63호)")
    assert [e["kind"] for e in stale] == ["rule_table_superseded"]
    assert stale[0]["current_notice"] == CURRENT_NOTICES["cosmetic_safety_standard"]["notice"]
    fresh = mfds_source_errors(
        [], f"화장품 안전기준 등에 관한 규정 (식약처 고시 {CURRENT_NOTICES['cosmetic_safety_standard']['notice']})")
    assert "rule_table_superseded" not in {e["kind"] for e in fresh}


def test_bundled_table_is_flagged_while_it_trails_the_current_notice(client: TestClient):
    # Documents today's state on purpose: this test is the reminder to refresh the table.
    data = client.post("/v1/mfds/compliance-check", json={"inciText": "정제수"}).json()["data"]
    current = CURRENT_NOTICES["cosmetic_safety_standard"]["notice"]
    table_is_current = current in data["report"]["regulation_reference"]
    assert ("rule_table_superseded" in _kinds(data)) is (not table_is_current)


@pytest.mark.parametrize("exc", [OSError("gone"), json.JSONDecodeError("bad", "{", 0)])
def test_unreadable_rule_table_is_a_503_not_a_verdict(client: TestClient, monkeypatch, exc):
    def boom(_raw):
        raise exc
    monkeypatch.setattr("app.services.mfds.build_rows", boom)
    r = client.post("/v1/mfds/compliance-check", json={"inciText": "Water"})
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "rule_table_unavailable"


# --------------------------------------------------------------------------- Korea food
def test_clean_korea_response_has_an_empty_source_error_list(client: TestClient):
    data = client.post("/v1/kr/food/recalls", json={"pageSize": 10}).json()["data"]
    assert data["sourceErrors"] == []
    assert data["paging"]["total"] == 3


def test_enforcement_rows_pass_the_provider_law_through_as_legal_basis(client: TestClient):
    items = client.post("/v1/kr/food/enforcement", json={"pageSize": 10}).json()["data"]["items"]
    assert items and all(i["legal_basis"] == i["law"] for i in items if "law" in i)


def test_since_scan_that_dies_on_page_two_returns_page_one_and_says_so(settings):
    def flaky(request: httpx.Request) -> httpx.Response:
        from urllib.parse import parse_qsl
        page = int(dict(parse_qsl(request.content.decode())).get("start_idx") or 1)
        return httpx.Response(500) if page >= 2 else kr_food_handler(request)

    with _client(settings, kr_food=flaky) as c:
        c.headers.update({"X-API-Key": API_KEY})
        r = c.post("/v1/kr/food/recalls", json={"since": "2000-01-01", "pageSize": 1})
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert len(data["items"]) == 1
    err = data["sourceErrors"][0]
    assert err["kind"] == "partial_scan" and err["retryable"] is True
    assert err["pages_read"] == 1 and err["failed_page"] == 2


def test_first_page_failure_is_still_a_502(failing_client: TestClient):
    r = failing_client.post("/v1/kr/food/recalls", json={"since": "2000-01-01"})
    assert r.status_code == 502
    assert r.json()["error"]["code"] == "upstream_error"


# --------------------------------------------------------------------------- FDA / SEC / helper
def test_clean_fda_and_sec_answers_carry_an_empty_list(client: TestClient):
    fda = client.post("/v1/fda/aesthetic-radar",
                      json={"mode": "new_510k_clearances", "keywords": ["picosecond laser"],
                            "daysBack": 180, "maxItems": 10}).json()["data"]
    assert fda["sourceErrors"] == []
    sec = client.post("/v1/sec/edgar",
                      json={"mode": "company_filings", "cikOrTicker": "EXDV",
                            "forms": ["10-K", "8-K"], "sinceDate": "2025-01-01",
                            "maxItems": 10}).json()["data"]
    assert isinstance(sec["sourceErrors"], list)


def test_source_error_shape_and_severity_guard():
    e = source_error("x", "k", "m", retryable=True, pages_read=2, nothing=None)
    assert e == {"source": "x", "kind": "k", "severity": "error", "message": "m",
                 "retryable": True, "pages_read": 2}
    with pytest.raises(ValueError):
        source_error("x", "k", "m", severity="fatal")


def test_provenance_module_reads_only_the_bundled_table():
    assert provenance.TABLE_PATH.name == "mfds_master.json" and provenance.TABLE_PATH.exists()
