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

TOOL_NAMES = {"mfds.compliance_check", "fda.aesthetic_radar", "sec.edgar",
              "kr.food_recalls", "kr.food_test_failures", "kr.food_enforcement"}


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


# --------------------------------------------------------------------------- Korea
# Rows copied from real 식품안전나라 responses (field names and shapes kept exactly),
# trimmed to the keys the normalisers read. Dates are fixed so `since` is testable.
KR_RECALLS = [
    {"rtrvldsuse_seq": "3000238495", "prdtnm": "에이밸런스", "bsshnm": "포항바이오파크",
     "food_type_nm": "건강기능식품", "brcdno": "8809292031349", "rtrvlprvns": "기준 규격 초과",
     "rtrvl_grdcd": "2", "rtrvlplandoc_rtrvlmthd": "업체 직접회수",
     "frmlcunit": "300 mg x  500정", "distbtmlmt": "소비기한 2027. 5. 21.",
     "mnfdt": "2026.05.01", "addr": "경상북도 포항시 남구 섬안로 185", "addr_dtl": "",
     "regstr_telno": "054-000-0000", "bsn_lcns_ledgno": "20100018018",
     "rtrvl_cmmnddtm": "20261209", "hmpgpblict_prcsdtm": "2026.12.09",
     "cret_dtm": "2026-12-09 11:15:34.25422"},
    {"rtrvldsuse_seq": "3000226614", "prdtnm": "꼴뚜기젓", "bsshnm": "대일종합식품",
     "food_type_nm": "가공식품", "brcdno": "", "rtrvlprvns": "무신고 소분 판매",
     "rtrvl_grdcd": "3", "rtrvlplandoc_rtrvlmthd": "택배 등 영업소로 반품조치",
     "frmlcunit": "500g", "distbtmlmt": "2027.04.01.", "mnfdt": "",
     "addr": "경상남도 거제시 사등면 청곡길 13", "addr_dtl": "", "regstr_telno": "",
     "bsn_lcns_ledgno": "", "rtrvl_cmmnddtm": "20260529", "hmpgpblict_prcsdtm": "2026.05.29",
     "cret_dtm": "2026-05-28 21:31:37.827136"},
    {"rtrvldsuse_seq": "3000100001", "prdtnm": "묵은지 김치찌개", "bsshnm": "김치명가",
     "food_type_nm": "가공식품", "brcdno": "", "rtrvlprvns": "대장균 기준 규격 부적합",
     "rtrvl_grdcd": "2", "rtrvlplandoc_rtrvlmthd": "", "frmlcunit": "340g",
     "distbtmlmt": "", "mnfdt": "", "addr": "", "addr_dtl": "", "regstr_telno": "",
     "bsn_lcns_ledgno": "", "rtrvl_cmmnddtm": "2024-03-02", "hmpgpblict_prcsdtm": "2024.03.02",
     "cret_dtm": "2024-03-02 10:00:00.0"},
]

KR_TEST_FAILURES = [
    {"rtrvldsuse_seq": "3000238560", "prdtnm": "2026-744 당근", "bsshnm": "(주)삼정뿌리",
     "prdlst_cd_nm": "농산물", "prdt_type_nm": "당근", "l_type": "잔류농약 <br>",
     "r_type": "살충제 <br>", "test_itmnm": "", "stdr_stnd": "0.01 mg/kg 이하",
     "testanals_rslt": "0.08 mg/kg", "offense_detail": "에토프로포스 <br> 카두사포스",
     "instt_nm": "인천광역시 보건환경연구원", "brcdno": "", "frmlcunit": "1kg",
     "distbtmlmt": "", "manufac_country_name": "국내산", "addr": "", "addr_dtl": "",
     "tel_no": "032-4**-56**", "hmpgpblict_prcsdtm": "2026.12.10", "cret_dtm": "2026-12-10"},
    {"rtrvldsuse_seq": "3000211000", "prdtnm": "함초환", "bsshnm": "토종식품",
     "prdlst_cd_nm": "가공식품", "prdt_type_nm": "", "l_type": "", "r_type": "",
     "test_itmnm": "금속성이물", "stdr_stnd": "10.0미만 mg/kg", "testanals_rslt": "39.84 mg/kg",
     "offense_detail": "", "instt_nm": "", "brcdno": "", "frmlcunit": "", "distbtmlmt": "",
     "manufac_country_name": "", "addr": "", "addr_dtl": "", "tel_no": "",
     "hmpgpblict_prcsdtm": "2024-01-05", "cret_dtm": "2024-01-05"},
    {"rtrvldsuse_seq": "3000200001", "prdtnm": "도라지환", "bsshnm": "한방식품",
     "prdlst_cd_nm": "가공식품", "prdt_type_nm": "", "l_type": "", "r_type": "",
     "test_itmnm": "세균수", "stdr_stnd": "100 이하", "testanals_rslt": "320",
     "offense_detail": "", "instt_nm": "", "brcdno": "", "frmlcunit": "", "distbtmlmt": "",
     "manufac_country_name": "", "addr": "", "addr_dtl": "", "tel_no": "",
     "hmpgpblict_prcsdtm": "", "cret_dtm": "2023.11.02"},
]

KR_ENFORCEMENT = [
    {"dspsdtls_seq": "4753492", "prcscitypoint_bsshnm": "강산명주 농업회사법인 주식회사",
     "prcscitypoint_prsdntnm": "이**", "dsps_dcsndt": "20261209",
     "dsps_typecd_nm": "품목제조정지 15일 ", "laword_cd_nm": "식품 등의 표시·광고에 관한 법률 위반",
     "viltcn": "제품명 표시기준 위반[강산해풍오디주로 표시]", "total_count": "3"},
    {"dspsdtls_seq": "4755648", "prcscitypoint_bsshnm": "모리빌", "prcscitypoint_prsdntnm": "박**",
     "dsps_dcsndt": "20261208", "dsps_typecd_nm": "영업정지 9일",
     "laword_cd_nm": "식품위생법 위반", "viltcn": "국내 반입차단 원료 사용", "total_count": "3"},
    {"dspsdtls_seq": "4749000", "prcscitypoint_bsshnm": "옛날손칼국수", "prcscitypoint_prsdntnm": "최**",
     "dsps_dcsndt": "20240102", "dsps_typecd_nm": "영업정지 7일",
     "laword_cd_nm": "식품위생법 위반", "viltcn": "위생교육 미이수", "total_count": "3"},
]


def kr_food_handler(request: httpx.Request) -> httpx.Response:
    """Stand-in for the 식품안전나라 list endpoints (search_type + page honouring).

    The portal reads ``start_idx`` as a 1-based **page number** with ``show_cnt``
    rows per page, not as a row offset (verified against the live portal
    2026-12-11: ``start_idx=51`` is page 51 and comes back empty).
    """
    from urllib.parse import parse_qsl

    form = dict(parse_qsl(request.content.decode()))
    path = request.url.path
    if path.endswith("searchSuspensionList.do"):
        rows, keyword_fields = list(KR_RECALLS), {"01": "prdtnm", "02": "bsshnm",
                                                  "03": "rtrvlprvns", "04": "food_type_nm"}
    elif path.endswith("searchTestUnfitDomList.do"):
        rows, keyword_fields = list(KR_TEST_FAILURES), {"01": "bsshnm", "03": "prdtnm",
                                                        "04": "instt_nm", "05": "test_itmnm"}
    elif path.endswith("searchAdministMeasureList.do"):
        rows, keyword_fields = list(KR_ENFORCEMENT), {"01": "prcscitypoint_bsshnm",
                                                      "02": "prcscitypoint_prsdntnm",
                                                      "03": "dsps_typecd_nm"}
    else:
        return httpx.Response(404, json={})

    keyword = form.get("search_keyword", "")
    field = keyword_fields.get(form.get("search_type", ""))
    if keyword:
        rows = [r for r in rows if field and keyword in str(r.get(field, ""))]
    total = len(rows)
    page = max(1, int(form.get("start_idx") or 1))
    count = int(form.get("show_cnt") or 10)
    start = (page - 1) * count
    if path.endswith("searchAdministMeasureList.do"):
        # bare list, and a page past the end is an empty list with no total
        return httpx.Response(200, json=rows[start:start + count])
    return httpx.Response(200, json={"total_cnt": total,
                                     "list": rows[start:start + count]})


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
        max_kr_items=200,
        kr_food_min_interval=0.0,
    )


def _client(settings: Settings, *, openfda=openfda_handler, sec=sec_handler,
            kr_food=kr_food_handler) -> TestClient:
    app = create_app(settings, openfda_transport=httpx.MockTransport(openfda),
                     sec_transport=httpx.MockTransport(sec),
                     kr_food_transport=httpx.MockTransport(kr_food))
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
    with _client(settings, openfda=failing_handler, sec=failing_handler,
                 kr_food=failing_handler) as c:
        c.headers.update({"X-API-Key": API_KEY})
        yield c
