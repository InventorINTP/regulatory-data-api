"""Korea MFDS food-safety tools: real payload shapes, offline transport."""
from __future__ import annotations

import json

from fastapi.testclient import TestClient


def _envelope(r):
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is True
    return body


def test_recalls_normalise_to_english_fields(client: TestClient):
    body = _envelope(client.post("/v1/kr/food/recalls", json={"pageSize": 10}))
    assert body["tool"] == "kr.food_recalls"
    assert body["meta"]["units"] == 3
    assert body["meta"]["units_label"] == "records"
    data = body["data"]
    assert data["dataset"] == "recalls"
    assert data["paging"]["total"] == 3
    first = data["items"][0]
    assert first["recall_id"] == "3000238495"
    assert first["product_name"] == "에이밸런스"
    assert first["company"] == "포항바이오파크"
    assert first["food_type"] == "건강기능식품"
    assert first["recall_reason"] == "기준 규격 초과"
    assert first["recall_method"] == "업체 직접회수"
    assert first["published_on"] == "2026-12-09"
    assert first["recall_ordered_on"] == "2026-12-09"
    assert first["recorded_at"] == "2026-12-09T11:15:34"
    # blank provider fields are dropped rather than shipped as ""
    assert "barcode" not in data["items"][1]
    assert data["source"]["publisher"].startswith("Ministry of Food and Drug Safety")


def test_recall_keyword_search_uses_the_provider_field_code(client: TestClient):
    body = _envelope(client.post("/v1/kr/food/recalls",
                                 json={"query": "김치", "searchField": "product"}))
    assert body["data"]["paging"]["total"] == 1
    assert body["data"]["items"][0]["product_name"] == "묵은지 김치찌개"

    by_reason = _envelope(client.post("/v1/kr/food/recalls",
                                      json={"query": "대장균", "searchField": "reason"}))
    assert by_reason["data"]["items"][0]["recall_reason"] == "대장균 기준 규격 부적합"


def test_recall_query_without_field_defaults_to_product(client: TestClient):
    body = _envelope(client.post("/v1/kr/food/recalls", json={"query": "꼴뚜기"}))
    assert body["data"]["query"]["field"] is None
    assert [i["product_name"] for i in body["data"]["items"]] == ["꼴뚜기젓"]


def test_recalls_page_through_the_provider(client: TestClient):
    body = _envelope(client.post("/v1/kr/food/recalls", json={"page": 2, "pageSize": 1}))
    assert body["data"]["paging"]["page"] == 2
    assert [i["recall_id"] for i in body["data"]["items"]] == ["3000226614"]
    assert body["meta"]["units"] == 1


def test_page_2_is_not_empty_and_continues_page_1(client: TestClient):
    # regression: the portal reads start_idx as a page number, so a row offset
    # (pageSize+1) made every page after the first come back empty.
    first = _envelope(client.post("/v1/kr/food/recalls", json={"page": 1, "pageSize": 2}))
    second = _envelope(client.post("/v1/kr/food/recalls", json={"page": 2, "pageSize": 2}))
    assert [i["recall_id"] for i in first["data"]["items"]] == ["3000238495", "3000226614"]
    assert [i["recall_id"] for i in second["data"]["items"]] == ["3000100001"]
    assert second["data"]["paging"]["total"] == 3
    assert second["data"]["paging"]["returned"] == 1


def test_test_failures_page_3_at_one_row_per_page(client: TestClient):
    body = _envelope(client.post("/v1/kr/food/test-failures", json={"page": 3, "pageSize": 1}))
    assert [i["product_name"] for i in body["data"]["items"]] == ["도라지환"]
    assert body["data"]["paging"]["total"] == 3


def test_page_past_the_end_is_empty_but_reports_the_total(client: TestClient):
    body = _envelope(client.post("/v1/kr/food/recalls", json={"page": 9, "pageSize": 2}))
    assert body["data"]["items"] == []
    assert body["data"]["paging"]["total"] == 3


def test_since_walks_more_than_one_page(client: TestClient):
    # regression: the since scan used a row offset too, so it stopped after page 1.
    body = _envelope(client.post("/v1/kr/food/recalls", json={"since": "2024-01-01", "pageSize": 1}))
    assert [i["published_on"] for i in body["data"]["items"]] == ["2026-12-09", "2026-05-29", "2024-03-02"]
    assert body["data"]["paging"]["scannedPages"] == 4


def test_since_returns_only_new_records(client: TestClient):
    body = _envelope(client.post("/v1/kr/food/recalls", json={"since": "2025-01-01"}))
    assert body["data"]["paging"]["since"] == "2025-01-01"
    assert [i["published_on"] for i in body["data"]["items"]] == ["2026-12-09", "2026-05-29"]

    only_new = _envelope(client.post("/v1/kr/food/recalls", json={"since": "2026-06-01"}))
    assert [i["published_on"] for i in only_new["data"]["items"]] == ["2026-12-09"]


def test_test_failures_strip_markup_and_keep_the_measurement(client: TestClient):
    body = _envelope(client.post("/v1/kr/food/test-failures", json={"pageSize": 10}))
    first = body["data"]["items"][0]
    assert first["product_name"] == "2026-744 당근"
    assert first["test_category"] == "잔류농약"
    assert first["test_subcategory"] == "살충제"
    assert first["violation"] == "에토프로포스 카두사포스"
    assert first["standard"] == "0.01 mg/kg 이하"
    assert first["result"] == "0.08 mg/kg"
    assert first["published_on"] == "2026-12-10"
    assert body["data"]["dataset"] == "test_failures"


def test_test_failure_publication_date_falls_back_to_record_date(client: TestClient):
    body = _envelope(client.post("/v1/kr/food/test-failures", json={"pageSize": 10}))
    rows = {i["product_name"]: i for i in body["data"]["items"]}
    # the provider leaves hmpgpblict_prcsdtm blank on most rows; cret_dtm carries the date
    assert rows["도라지환"]["published_on"] == "2023-11-02"
    assert rows["도라지환"]["test_item"] == "세균수"


def test_test_failure_search_by_test_item(client: TestClient):
    body = _envelope(client.post("/v1/kr/food/test-failures",
                                 json={"query": "금속성", "searchField": "test_item"}))
    assert [i["product_name"] for i in body["data"]["items"]] == ["함초환"]


def test_enforcement_pages_through_the_provider(client: TestClient):
    body = _envelope(client.post("/v1/kr/food/enforcement", json={"page": 2, "pageSize": 2}))
    items = body["data"]["items"]
    assert [i["record_id"] for i in items] == ["4749000"]
    assert items[0]["measure"] == "영업정지 7일"
    assert items[0]["measure_date"] == "2024-01-02"
    assert body["data"]["paging"]["total"] == 3
    first = _envelope(client.post("/v1/kr/food/enforcement", json={"pageSize": 10}))["data"]["items"][0]
    assert first["law"] == "식품 등의 표시·광고에 관한 법률 위반"
    assert first["representative"] == "이**"


def test_enforcement_page_past_the_end_reports_the_total(client: TestClient):
    # 행정처분 answers an out-of-range page with an empty bare list, so the total is
    # re-read from page 1 instead of being reported as 0.
    body = _envelope(client.post("/v1/kr/food/enforcement", json={"page": 5, "pageSize": 2}))
    assert body["data"]["items"] == []
    assert body["data"]["paging"]["total"] == 3
    assert body["data"]["paging"]["scannedPages"] == 2


def test_include_raw_adds_the_provider_row(client: TestClient):
    body = _envelope(client.post("/v1/kr/food/enforcement",
                                 json={"pageSize": 1, "includeRaw": True}))
    raw = body["data"]["items"][0]["raw"]
    assert raw["dspsdtls_seq"] == "4753492"
    assert raw["total_count"] == "3"


def test_page_size_cap_is_422(client: TestClient):
    # the request model caps pageSize at 200 before the service sees it
    r = client.post("/v1/kr/food/recalls", json={"pageSize": 500})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_request"


def test_server_cap_beats_page_size(settings):
    import httpx
    from app.config import Settings
    from app.main import create_app
    from tests.conftest import API_KEY, kr_food_handler

    tight = Settings(api_keys=(API_KEY,), env="test", kr_food_min_interval=0.0, max_kr_items=5)
    app = create_app(tight, kr_food_transport=httpx.MockTransport(kr_food_handler))
    with TestClient(app) as c:
        c.headers.update({"X-API-Key": API_KEY})
        r = c.post("/v1/kr/food/recalls", json={"pageSize": 10})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "too_many_items"


def test_bad_since_is_422(client: TestClient):
    r = client.post("/v1/kr/food/recalls", json={"since": "09/12/2026"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_input"


def test_unknown_search_field_is_rejected(client: TestClient):
    r = client.post("/v1/kr/food/recalls", json={"query": "x", "searchField": "barcode"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_request"


def test_internal_parameters_are_not_accepted(client: TestClient):
    r = client.post("/v1/kr/food/recalls", json={"menu_no": "2713"})
    assert r.status_code == 422


def test_upstream_failure_is_502(failing_client: TestClient):
    r = failing_client.post("/v1/kr/food/recalls", json={})
    assert r.status_code == 502
    assert r.json()["error"]["code"] == "upstream_error"


def test_endpoints_need_the_api_key(anon_client: TestClient):
    for path in ("/v1/kr/food/recalls", "/v1/kr/food/test-failures", "/v1/kr/food/enforcement"):
        r = anon_client.post(path, json={})
        assert r.status_code == 401, path


def test_mcp_exposes_and_runs_the_korea_tools(client: TestClient):
    listing = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}).json()
    names = {t["name"] for t in listing["result"]["tools"]}
    assert {"kr.food_recalls", "kr.food_test_failures", "kr.food_enforcement"} <= names

    call = client.post("/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                                     "params": {"name": "kr.food_recalls",
                                                "arguments": {"pageSize": 1}}}).json()
    payload = json.loads(call["result"]["content"][0]["text"])
    assert payload["data"]["items"][0]["product_name"] == "에이밸런스"
