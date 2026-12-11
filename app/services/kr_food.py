"""Korea MFDS food-safety enforcement data (식약처 식품안전나라), keyless.

Three datasets that the MFDS publishes on the public 포털 at
``www.foodsafetykorea.go.kr``:

* ``recalls``        — 회수·판매중지 (recalls and sales suspensions)
* ``test_failures``  — 검사부적합(국내) (domestic inspection failures)
* ``enforcement``    — 행정처분 (administrative measures against food businesses)

Why this path: the official open-API gateway (``openapi.foodsafetykorea.go.kr``)
and ``apis.data.go.kr`` both refuse to return data without a registered key, and
their public ``sample`` key returns a fixed five-row preview. The portal's own
listing endpoints answer the same records as JSON with no key, no login and a
``robots.txt`` that allows crawling, so this module reads those and normalises
them to English field names.

The upstream contract is form-encoded POST + JSON, and all three datasets share
one paging model: ``start_idx`` is a **1-based page number** (the portal's own
list pager posts ``start_idx`` = the page the visitor clicked) and ``show_cnt``
is the rows per page. ``start_idx`` is *not* a row offset: a row offset such as
``51`` is read as "page 51" and comes back as an empty list, which is how
``page > 1`` used to return nothing. So ``page`` maps straight onto
``start_idx``, with ``pageSize`` as ``show_cnt``.
"""
from __future__ import annotations

import asyncio
import html
import re
import time
from dataclasses import dataclass
from datetime import date
from typing import Callable

import httpx

from ..provenance import source_error
from ..schemas import KrEnforcementRequest, KrRecallsRequest, KrTestFailuresRequest
from . import ApiError, Ctx

SOURCE_NAME = "foodsafetykorea.go.kr"

UNITS_LABEL = "records"

BASE_URL = "https://www.foodsafetykorea.go.kr"
USER_AGENT = ("Mozilla/5.0 (compatible; RegulatoryDataAPI/1.0; "
              "+https://github.com/InventorINTP/regulatory-data-api)")
# The portal renders its list on the server and fills the table from these
# endpoints; the Referer is the public page a human would be looking at.
HDR_COMMON = {
    "User-Agent": USER_AGENT,
    "X-Requested-With": "XMLHttpRequest",
    "Accept": "application/json, text/javascript, */*; q=0.01",
}
DEFAULT_MIN_INTERVAL = 0.3


# --------------------------------------------------------------------------- helpers
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"[ \t\r\f\v]+")


def _clean(value) -> str | None:
    """Strip markup, collapse whitespace, turn blanks into None."""
    if value is None:
        return None
    text = html.unescape(_TAG_RE.sub(" ", str(value)))
    text = _WS_RE.sub(" ", text.replace("\n", " ")).strip()
    return text or None


def _join(*parts) -> str | None:
    out = [p.strip() for p in (x for x in parts if x) if p and p.strip()]
    return " ".join(out) or None


def _iso_date(value) -> str | None:
    """Provider dates arrive as 20261209, 2026.12.09 or 2026-12-09 11:15:34.25422."""
    if not value:
        return None
    text = str(value).strip()
    digits = re.sub(r"\D", "", text.split(" ")[0])
    if len(digits) >= 8:
        try:
            return date(int(digits[:4]), int(digits[4:6]), int(digits[6:8])).isoformat()
        except ValueError:
            return None
    return None


def _iso_datetime(value) -> str | None:
    if not value:
        return None
    text = str(value).strip()
    m = re.match(r"(\d{4})[-.](\d{2})[-.](\d{2})[ T](\d{2}):(\d{2}):(\d{2})", text)
    if not m:
        return _iso_date(text)
    try:
        return (f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
                f"T{int(m.group(4)):02d}:{int(m.group(5)):02d}:{int(m.group(6)):02d}")
    except ValueError:
        return _iso_date(text)


def _row_date(row: dict, *keys: str) -> str | None:
    for key in keys:
        got = _iso_date(row.get(key))
        if got:
            return got
    return None


# --------------------------------------------------------------------------- normalisers
def _normalise_recall(row: dict) -> dict:
    return {
        "recall_id": row.get("rtrvldsuse_seq"),
        "product_name": _clean(row.get("prdtnm")),
        "company": _clean(row.get("bsshnm")),
        "food_type": _clean(row.get("food_type_nm")),
        "barcode": _clean(row.get("brcdno")),
        "recall_reason": _clean(row.get("rtrvlprvns")),
        "recall_grade": _clean(row.get("rtrvl_grdcd")) or None,
        "recall_method": _clean(row.get("rtrvlplandoc_rtrvlmthd")),
        "package_size": _clean(row.get("frmlcunit")),
        "shelf_life": _clean(row.get("distbtmlmt")),
        "manufactured_on": _clean(row.get("mnfdt")),
        "business_address": _join(row.get("addr"), row.get("addr_dtl")),
        "business_phone": _clean(row.get("regstr_telno")),
        "licence_no": _clean(row.get("bsn_lcns_ledgno")),
        "recall_ordered_on": _iso_date(row.get("rtrvl_cmmnddtm")),
        "published_on": (_iso_date(row.get("hmpgpblict_prcsdtm"))
                         or _iso_date(row.get("rtrvl_cmmnddtm"))
                         or _iso_date(row.get("cret_dtm"))),
        "recorded_at": _iso_datetime(row.get("cret_dtm")),
    }


def _normalise_test_failure(row: dict) -> dict:
    # This dataset only fills cret_dtm on most rows; the publication field is usually
    # blank, so published_on falls back to it rather than being absent.
    published = _iso_date(row.get("hmpgpblict_prcsdtm")) or _iso_date(row.get("cret_dtm"))
    return {
        "record_id": row.get("rtrvldsuse_seq"),
        "product_name": _clean(row.get("prdtnm")),
        "company": _clean(row.get("bsshnm")),
        "food_type": _clean(row.get("prdlst_cd_nm")) or _clean(row.get("prdt_type_nm")),
        "test_category": _clean(row.get("l_type")),
        "test_subcategory": _clean(row.get("r_type")),
        "test_item": _clean(row.get("test_itmnm")),
        "standard": _clean(row.get("stdr_stnd")),
        "result": _clean(row.get("testanals_rslt")),
        "violation": _clean(row.get("offense_detail")),
        "institution": _clean(row.get("instt_nm")),
        "barcode": _clean(row.get("brcdno")),
        "package_size": _clean(row.get("frmlcunit")),
        "shelf_life": _clean(row.get("distbtmlmt")),
        "country_of_origin": _clean(row.get("manufac_country_name")),
        "business_address": _join(row.get("addr"), row.get("addr_dtl")),
        "institution_phone": _clean(row.get("tel_no")),
        "published_on": published,
        "recorded_at": _iso_datetime(row.get("cret_dtm")),
    }


def _normalise_enforcement(row: dict) -> dict:
    return {
        "record_id": row.get("dspsdtls_seq"),
        "company": _clean(row.get("prcscitypoint_bsshnm")),
        "representative": _clean(row.get("prcscitypoint_prsdntnm")),
        "measure": _clean(row.get("dsps_typecd_nm")),
        "measure_date": _iso_date(row.get("dsps_dcsndt")),
        "law": _clean(row.get("laword_cd_nm")),
        # Same provider value under the cross-endpoint name. Not inferred: the portal
        # states which law was broken, and only that string is passed through.
        "legal_basis": _clean(row.get("laword_cd_nm")),
        "violation": _clean(row.get("viltcn")),
    }


# --------------------------------------------------------------------------- datasets
@dataclass(frozen=True)
class Dataset:
    key: str
    label: str
    path: str
    page_url: str
    referer: str
    fields: dict[str, str]          # searchField -> provider search_type code
    normalise: Callable[[dict], dict]
    date_keys: tuple[str, ...]      # which normalised dates `since` compares against


DATASETS: dict[str, Dataset] = {
    "recalls": Dataset(
        key="recalls",
        label="회수·판매중지 (recalls and sales suspensions)",
        path="/portal/fooddanger/searchSuspensionList.do",
        page_url=BASE_URL + "/portal/fooddanger/suspension.do?menu_no=2713&menu_grp=MENU_NEW02",
        referer=BASE_URL + "/portal/fooddanger/suspension.do?menu_no=2713&menu_grp=MENU_NEW02",
        fields={"product": "01", "company": "02", "reason": "03", "food_type": "04"},
        normalise=_normalise_recall,
        date_keys=("published_on", "recall_ordered_on", "recorded_at"),
    ),
    "test_failures": Dataset(
        key="test_failures",
        label="검사부적합(국내) (domestic inspection failures)",
        path="/portal/fooddanger/searchTestUnfitDomList.do",
        page_url=BASE_URL + "/portal/fooddanger/testUnfitDom.do?menu_no=2710&menu_grp=MENU_NEW02",
        referer=BASE_URL + "/portal/fooddanger/testUnfitDom.do?menu_no=2710&menu_grp=MENU_NEW02",
        fields={"company": "01", "address": "02", "product": "03",
                "institution": "04", "test_item": "05", "food_type": "06"},
        normalise=_normalise_test_failure,
        date_keys=("published_on", "recorded_at"),
    ),
    "enforcement": Dataset(
        key="enforcement",
        label="행정처분 (administrative measures against food businesses)",
        path="/portal/fooddanger/searchAdministMeasureList.do",
        page_url=BASE_URL + "/portal/fooddanger/administMeasureList.do?menu_no=2714&menu_grp=MENU_NEW02",
        referer=BASE_URL + "/portal/fooddanger/administMeasureList.do?menu_no=2714&menu_grp=MENU_NEW02",
        fields={"company": "01", "representative": "02", "measure": "03"},
        normalise=_normalise_enforcement,
        date_keys=("measure_date",),
    ),
}


# --------------------------------------------------------------------------- client
class FoodSafetyClient:
    """Small async client for the portal's list endpoints."""

    def __init__(self, *, transport: httpx.AsyncBaseTransport | None = None,
                 min_interval: float | None = None, timeout: float = 25.0) -> None:
        self._transport = transport
        self._min_interval = DEFAULT_MIN_INTERVAL if min_interval is None else max(0.0, min_interval)
        self._timeout = timeout
        self._last = 0.0
        self._client: httpx.AsyncClient | None = None

    async def __aenter__(self) -> "FoodSafetyClient":
        self._client = httpx.AsyncClient(base_url=BASE_URL, headers=HDR_COMMON,
                                         timeout=self._timeout, transport=self._transport,
                                         follow_redirects=True)
        return self

    async def __aexit__(self, *exc) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def _throttle(self) -> None:
        if self._min_interval <= 0:
            return
        wait = self._min_interval - (time.monotonic() - self._last)
        if wait > 0:
            await asyncio.sleep(wait)
        self._last = time.monotonic()

    async def fetch(self, dataset: Dataset, *, field_code: str, keyword: str,
                    start_idx: int, show_cnt: int) -> tuple[int | None, list[dict]]:
        """Read one portal page. ``start_idx`` is the page number, ``show_cnt`` the page size."""
        assert self._client is not None, "use FoodSafetyClient as a context manager"
        form = {
            "menu_no": "",
            "menu_grp": "MENU_NEW02",
            "menuNm": "",
            "copyUrl": "",
            "mberId": "",
            "mberNo": "",
            "favorListCnt": "",
            "start_idx": str(start_idx),
            "show_cnt": str(show_cnt),
            "search_type": field_code,
            "search_keyword": keyword,
        }
        # Every dataset's form carries one extra id field (unused when blank).
        form.update({"rtrvldsuse_seq": "", "seq": "", "search_keyword01": "", "search_keyword06": ""})

        last_error: Exception | None = None
        for attempt in range(2):
            await self._throttle()
            try:
                response = await self._client.post(dataset.path, data=form,
                                                   headers={"Referer": dataset.referer})
            except httpx.HTTPError as exc:  # network error / timeout
                last_error = exc
                continue
            if response.status_code >= 500 or response.status_code == 429:
                last_error = RuntimeError(f"HTTP {response.status_code}")
                await asyncio.sleep(0.4 * (attempt + 1))
                continue
            if response.status_code >= 400:
                raise ApiError(502, "upstream_error",
                               f"foodsafetykorea.go.kr answered HTTP {response.status_code} "
                               f"for {dataset.key}.")
            try:
                payload = response.json()
            except ValueError as exc:
                raise ApiError(502, "upstream_error",
                               f"foodsafetykorea.go.kr returned non-JSON for {dataset.key}.") from exc
            return _read_payload(dataset, payload)

        raise ApiError(502, "upstream_error",
                       f"foodsafetykorea.go.kr could not be reached for {dataset.key} ({last_error}).")


def _read_payload(dataset: Dataset, payload) -> tuple[int | None, list[dict]]:
    """Normalise the three shapes the portal uses into (total, rows).

    ``total`` is None when the payload does not carry one: 행정처분 answers with a
    bare row list whose rows each repeat ``total_count``, and an out-of-range page
    comes back as an empty list with no count at all.
    """
    if isinstance(payload, list):                       # 행정처분: bare list
        rows = [r for r in payload if isinstance(r, dict)]
        total: int | None = None
        for row in rows:
            try:
                total = int(row.get("total_count"))
                break
            except (TypeError, ValueError):
                continue
        return total, rows
    if isinstance(payload, dict):
        rows = payload.get("list")
        if isinstance(rows, list):
            total = payload.get("total_cnt")
            try:
                total = int(total)
            except (TypeError, ValueError):
                total = len(rows)
            return total, [r for r in rows if isinstance(r, dict)]
    raise ApiError(502, "upstream_error",
                   f"foodsafetykorea.go.kr returned an unexpected payload for {dataset.key} "
                   f"(the portal may have changed its listing endpoint).")


# --------------------------------------------------------------------------- run
def _search(dataset: Dataset, payload) -> tuple[str, str]:
    query = (payload.query or "").strip()
    if not query:
        return "", ""
    field = payload.searchField or next(iter(dataset.fields))
    if field not in dataset.fields:
        raise ApiError(422, "invalid_input",
                       f"searchField '{field}' is not one of {sorted(dataset.fields)} for {dataset.key}.")
    return dataset.fields[field], query


def _validate_since(value: str | None) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError as exc:
        raise ApiError(422, "invalid_input", f"since must be YYYY-MM-DD, got {value!r}.") from exc


async def _collect(dataset: Dataset, payload, ctx: Ctx) -> dict:
    cap = int(getattr(ctx.settings, "max_kr_items", 200))
    page = max(1, int(payload.page))
    page_size = int(payload.pageSize)
    if page_size > cap:
        raise ApiError(422, "too_many_items",
                       f"pageSize is capped at {cap} per request (MAX_KR_ITEMS); use `page` to walk further.")
    since = _validate_since(payload.since)
    field_code, keyword = _search(dataset, payload)
    include_raw = bool(payload.includeRaw)

    client = FoodSafetyClient(transport=ctx.kr_food_transport,
                              min_interval=getattr(ctx.settings, "kr_food_min_interval", None))
    rows: list[dict] = []
    total: int | None = None
    scanned = 0
    source_errors: list[dict] = []
    async with client:
        if since:
            # Newest first: walk pages until a page reaches past the cutoff.
            max_scan = 40
            upstream_page = 1
            while upstream_page <= max_scan and len(rows) < cap:
                try:
                    total, page_rows = await client.fetch(dataset, field_code=field_code, keyword=keyword,
                                                          start_idx=upstream_page, show_cnt=page_size)
                except ApiError as exc:
                    if upstream_page == 1:
                        raise            # nothing read at all: that is a failure, not a result
                    # Later page failed: keep what was read and say the scan is incomplete,
                    # so a short list is not mistaken for "nothing else happened since".
                    source_errors.append(source_error(
                        SOURCE_NAME, "partial_scan",
                        f"Page {upstream_page} of {dataset.key} could not be read ({exc.message}); "
                        f"results cover only the {scanned} page(s) read before it.",
                        retryable=True, pages_read=scanned, failed_page=upstream_page))
                    break
                scanned += 1
                if not page_rows:
                    break
                fresh = [r for r in page_rows
                         if (_row_date(dataset.normalise(r), *dataset.date_keys) or "") >= since]
                rows.extend(fresh)
                if len(fresh) < len(page_rows):
                    break
                upstream_page += 1
        else:
            # start_idx is the upstream page number, so our `page` maps onto it directly.
            total, rows = await client.fetch(dataset, field_code=field_code, keyword=keyword,
                                             start_idx=page, show_cnt=page_size)
            scanned = 1
        if total is None:
            # 행정처분 carries no total outside its rows, and a page past the end is an
            # empty list, so read one row from page 1 to report the real total.
            try:
                total, _ = await client.fetch(dataset, field_code=field_code, keyword=keyword,
                                              start_idx=1, show_cnt=1)
                scanned += 1
            except ApiError as exc:
                source_errors.append(source_error(
                    SOURCE_NAME, "total_unavailable",
                    f"The rows were read but the total count could not be ({exc.message}); "
                    f"paging.total is 0 because it is unknown, not because the list is empty.",
                    retryable=True))

    items = []
    for row in rows[:cap]:
        clean = {k: v for k, v in dataset.normalise(row).items() if v not in (None, "")}
        if include_raw:
            clean["raw"] = row
        items.append(clean)

    return {
        "dataset": dataset.key,
        "dataset_label": dataset.label,
        "source": {
            "publisher": "Ministry of Food and Drug Safety (식품의약품안전처)",
            "portal": "식품안전나라 (Food Safety Korea)",
            "page": dataset.page_url,
            "note": ("Public enforcement listing, read from the portal's own JSON endpoint. "
                     "No key or account is required. Values stay in Korean exactly as published; "
                     "field names are English."),
        },
        "query": {"text": keyword or None, "field": payload.searchField},
        "paging": {"page": page if not since else 1, "pageSize": page_size,
                   "total": total or 0, "returned": len(items), "scannedPages": scanned or 1,
                   "since": since},
        "sourceErrors": source_errors,
        "items": items,
    }


async def run_recalls(payload: KrRecallsRequest, ctx: Ctx) -> tuple[dict, int]:
    data = await _collect(DATASETS["recalls"], payload, ctx)
    return data, data["paging"]["returned"]


async def run_test_failures(payload: KrTestFailuresRequest, ctx: Ctx) -> tuple[dict, int]:
    data = await _collect(DATASETS["test_failures"], payload, ctx)
    return data, data["paging"]["returned"]


async def run_enforcement(payload: KrEnforcementRequest, ctx: Ctx) -> tuple[dict, int]:
    data = await _collect(DATASETS["enforcement"], payload, ctx)
    return data, data["paging"]["returned"]
