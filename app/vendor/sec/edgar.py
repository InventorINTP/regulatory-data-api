"""SEC EDGAR client + parsers for the keyless public APIs.

Endpoints used:
  * https://efts.sec.gov/LATEST/search-index      (full-text / form search)
  * https://data.sec.gov/submissions/CIK##########.json
  * https://data.sec.gov/api/xbrl/companyfacts/CIK##########.json
  * https://www.sec.gov/Archives/edgar/data/...   (Form D primary_doc.xml)
  * https://www.sec.gov/files/company_tickers.json (ticker -> CIK)

SEC fair-access policy: descriptive User-Agent, max 10 requests/second.
This client enforces >= 0.2 s between requests and retries 429/5xx.
"""
from __future__ import annotations

import asyncio
import re
import time
import xml.etree.ElementTree as ET
from datetime import date
from typing import Any, AsyncIterator, Awaitable, Callable, Optional

import httpx

EFTS_SEARCH_URL = "https://efts.sec.gov/LATEST/search-index"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik10}.json"
COMPANYFACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik10}.json"
COMPANY_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
ARCHIVES_BASE = "https://www.sec.gov/Archives/edgar/data"

MIN_INTERVAL = 0.2  # seconds between requests (=> max 5 req/s, SEC limit is 10)
# 429 (rate limit) plus 5xx: EFTS answers a transient HTTP 500 for queries that
# succeed a moment later, so a single server error must not kill a whole run.
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
PAGE_SIZE = 100
EFTS_MAX_OFFSET = 10_000
FORM_D_TYPES = frozenset({"D", "D/A"})
DEFAULT_CONTACT = "contact@example.com"

# XBRL concepts (us-gaap), in priority order.
XBRL_CONCEPTS: dict[str, tuple[list[str], bool]] = {
    # key: (concepts, is_flow)  flow = duration fact (needs ~annual period)
    "revenue": (
        [
            "Revenues",
            "RevenueFromContractWithCustomerExcludingAssessedTax",
            "RevenueFromContractWithCustomerIncludingAssessedTax",
            "SalesRevenueNet",
        ],
        True,
    ),
    "net_income": (["NetIncomeLoss", "ProfitLoss"], True),
    "cash": (
        [
            "CashAndCashEquivalentsAtCarryingValue",
            "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
        ],
        False,
    ),
    "assets": (["Assets"], False),
}


class EdgarError(Exception):
    """Raised when SEC returns an unrecoverable error."""


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------
def build_user_agent(email: Optional[str] = None) -> str:
    return f"SecEdgarRadar/1.0 ({(email or DEFAULT_CONTACT).strip()})"


def pad_cik(value: Any) -> str:
    digits = str(value).strip()
    if digits.upper().startswith("CIK"):
        digits = digits[3:]
    if not digits.isdigit() or len(digits) > 10:
        raise ValueError(f"Invalid CIK: {value!r}")
    return digits.zfill(10)


def accession_nodash(accession: str) -> str:
    return accession.replace("-", "")


def filing_index_url(cik: str, accession: str) -> str:
    return f"{ARCHIVES_BASE}/{int(cik)}/{accession_nodash(accession)}/{accession}-index.htm"


def form_d_xml_url(cik: str, accession: str) -> str:
    return f"{ARCHIVES_BASE}/{int(cik)}/{accession_nodash(accession)}/primary_doc.xml"


def parse_money(value: Any) -> tuple[Optional[float], Optional[str]]:
    """Return (number, note). 'Indefinite' -> (None, 'indefinite')."""
    if value is None:
        return None, None
    text = str(value).strip()
    if not text:
        return None, None
    if text.lower() in {"indefinite", "n/a", "na"}:
        return None, text.lower()
    try:
        num = float(text.replace(",", "").replace("$", ""))
    except ValueError:
        return None, "unparseable"
    return (int(num) if num.is_integer() else num), None


def _to_int(value: Any) -> Optional[int]:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


_CIK_SUFFIX_RE = re.compile(r"\s*\(CIK\s*\d+\)\s*$")
_TICKER_RE = re.compile(r"\s*\(([A-Z][A-Z0-9.\-]{0,5}(?:,\s*[A-Z][A-Z0-9.\-]{0,5})*)\)\s*$")


# --------------------------------------------------------------------------
# EFTS search hit parsing
# --------------------------------------------------------------------------
def parse_search_hit(hit: dict) -> dict:
    """Normalise one EFTS `hits.hits[]` entry into a flat dict."""
    src = hit.get("_source", {}) or {}
    raw_id = str(hit.get("_id", ""))
    accession = src.get("adsh") or raw_id.split(":")[0]
    primary_doc = raw_id.split(":", 1)[1] if ":" in raw_id else None
    form = src.get("form") or src.get("file_type")
    ciks = [pad_cik(c) for c in (src.get("ciks") or []) if str(c).strip().isdigit()]

    names = src.get("display_names") or []
    name = _CIK_SUFFIX_RE.sub("", names[0]).strip() if names else None
    ticker = None
    # Only public-company forms carry a ticker in the display name; for Form D
    # a trailing "(US)" style suffix is part of the issuer name, so leave it.
    if name and form not in FORM_D_TYPES:
        m = _TICKER_RE.search(name)
        if m:
            ticker = m.group(1).split(",")[0].strip()
            name = name[: m.start()].strip()

    states = src.get("biz_states") or []
    sics = src.get("sics") or []
    return {
        "ciks": ciks,
        "cik": ciks[0] if ciks else None,
        "company_name": name,
        "ticker": ticker,
        "form_type": form,
        "filing_date": src.get("file_date"),
        "accession_number": accession,
        "primary_doc": primary_doc,
        "state": states[0] if states else None,
        "sic": str(sics[0]) if sics else None,
    }


# --------------------------------------------------------------------------
# Form D XML parsing
# --------------------------------------------------------------------------
def _strip_ns(root: ET.Element) -> ET.Element:
    for el in root.iter():
        if isinstance(el.tag, str) and "}" in el.tag:
            el.tag = el.tag.split("}", 1)[1]
    return root


def _text(node: Optional[ET.Element], path: str) -> Optional[str]:
    if node is None:
        return None
    el = node.find(path)
    if el is None or el.text is None:
        return None
    t = el.text.strip()
    return t or None


def parse_form_d_xml(xml_text: str) -> dict:
    """Parse a Form D primary_doc.xml into normalised fields + data gaps."""
    try:
        root = _strip_ns(ET.fromstring(xml_text))
    except ET.ParseError as exc:
        raise EdgarError(f"Invalid Form D XML: {exc}") from exc

    gaps: list[str] = []
    issuer = root.find("primaryIssuer")
    offering = root.find("offeringData")
    sales = offering.find("offeringSalesAmounts") if offering is not None else None

    offering_amt, offering_note = parse_money(_text(sales, "totalOfferingAmount"))
    sold_amt, sold_note = parse_money(_text(sales, "totalAmountSold"))
    remaining_amt, remaining_note = parse_money(_text(sales, "totalRemaining"))
    min_inv, _ = parse_money(_text(offering, "minimumInvestmentAccepted"))

    if offering_amt is None:
        gaps.append("offering_amount_indefinite" if offering_note == "indefinite"
                    else "offering_amount_unavailable")
    if sold_amt is None:
        gaps.append("amount_sold_unavailable")
    if remaining_amt is None and offering_amt is not None and sold_amt is not None \
            and offering_amt >= sold_amt:
        remaining_amt = offering_amt - sold_amt
    if remaining_amt is None:
        gaps.append("remaining_indefinite" if remaining_note == "indefinite"
                    else "remaining_unavailable")

    investors = _to_int(_text(offering, "investors/totalNumberAlreadyInvested"))
    if investors is None:
        gaps.append("investors_count_unavailable")

    industry = _text(offering, "industryGroup/industryGroupType")
    if industry is None:
        gaps.append("industry_group_unavailable")

    executives: list[dict] = []
    for person in root.findall("relatedPersonsList/relatedPersonInfo"):
        parts = [_text(person, f"relatedPersonName/{k}") for k in ("firstName", "middleName", "lastName")]
        name = " ".join(p for p in parts if p)
        if not name:
            continue
        rels = [r.text.strip() for r in person.findall("relatedPersonRelationshipList/relationship")
                if r.text and r.text.strip()]
        title = ", ".join(rels) or None
        clar = _text(person, "relationshipClarification")
        if clar:
            title = f"{title} ({clar})" if title else clar
        executives.append({"name": name, "title": title})
    if not executives:
        gaps.append("executives_unavailable")

    return {
        "issuer_cik": _text(issuer, "cik"),
        "issuer_name": _text(issuer, "entityName"),
        "state": _text(issuer, "issuerAddress/stateOrCountry"),
        "industry_group": industry,
        "offering_amount_usd": offering_amt,
        "amount_sold_usd": sold_amt,
        "remaining_usd": remaining_amt,
        "min_investment_usd": min_inv,
        "investors_count": investors,
        "executives": executives,
        "gaps": gaps,
    }


# --------------------------------------------------------------------------
# XBRL companyfacts parsing
# --------------------------------------------------------------------------
def _days_between(start: str, end: str) -> Optional[int]:
    try:
        return (date.fromisoformat(end) - date.fromisoformat(start)).days
    except (TypeError, ValueError):
        return None


def _best_entry(entries: list[dict], is_flow: bool) -> Optional[dict]:
    candidates = []
    for e in entries:
        if not isinstance(e.get("val"), (int, float)) or not e.get("end"):
            continue
        if is_flow:
            days = _days_between(e.get("start"), e["end"])
            if days is None or not (300 <= days <= 400):  # ~annual duration only
                continue
        candidates.append(e)
    if not candidates:
        return None
    return max(candidates, key=lambda e: (e["end"], e.get("filed") or ""))


def extract_xbrl_metrics(facts: Optional[dict]) -> dict[str, Optional[dict]]:
    """Return {revenue, net_income, cash, assets} -> {value,end,filed,accn,form,concept}|None."""
    out: dict[str, Optional[dict]] = {k: None for k in XBRL_CONCEPTS}
    if not facts:
        return out
    gaap = (facts.get("facts") or {}).get("us-gaap") or {}
    for key, (concepts, is_flow) in XBRL_CONCEPTS.items():
        best: Optional[dict] = None
        for concept in concepts:
            entries = ((gaap.get(concept) or {}).get("units") or {}).get("USD") or []
            entry = _best_entry(entries, is_flow)
            if entry and (best is None or entry["end"] > best["end"]):
                best = {
                    "value": entry["val"], "end": entry["end"], "filed": entry.get("filed"),
                    "accn": entry.get("accn"), "form": entry.get("form"), "concept": concept,
                }
        out[key] = best
    return out


# --------------------------------------------------------------------------
# HTTP client
# --------------------------------------------------------------------------
class EdgarClient:
    """Async SEC client with a global rate limit and 429/503 retry."""

    def __init__(
        self,
        user_agent: str,
        *,
        transport: Optional[httpx.AsyncBaseTransport] = None,
        min_interval: float = MIN_INTERVAL,
        max_retries: int = 5,
        sleep: Optional[Callable[[float], Awaitable[None]]] = None,
        timeout: float = 30.0,
    ) -> None:
        self.user_agent = user_agent
        self.min_interval = max(float(min_interval), MIN_INTERVAL)  # never below 0.2 s
        self.max_retries = max_retries
        self._sleep = sleep or asyncio.sleep
        self._lock = asyncio.Lock()
        self._last = 0.0
        self._tickers: Optional[dict[str, str]] = None
        self._http = httpx.AsyncClient(
            headers={"User-Agent": user_agent, "Accept-Encoding": "gzip, deflate"},
            timeout=timeout,
            transport=transport,
            follow_redirects=True,
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    async def __aenter__(self) -> "EdgarClient":
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self.aclose()

    async def _throttle(self) -> None:
        async with self._lock:
            wait = self._last + self.min_interval - time.monotonic()
            if wait > 0:
                await self._sleep(wait)
            self._last = time.monotonic()

    async def _get(self, url: str, params: Optional[dict] = None) -> Optional[httpx.Response]:
        """GET with throttle + retry. Returns None on 404."""
        last_problem = "unknown"
        for attempt in range(self.max_retries + 1):
            await self._throttle()
            try:
                resp = await self._http.get(url, params=params)
            except (httpx.TransportError, httpx.TimeoutException) as exc:
                last_problem = f"transport error: {exc!r}"
                await self._sleep(min(2 ** attempt, 30))
                continue
            if resp.status_code == 404:
                return None
            if resp.status_code in RETRY_STATUSES:
                last_problem = f"HTTP {resp.status_code}"
                retry_after = resp.headers.get("Retry-After", "")
                delay = float(retry_after) if retry_after.replace(".", "", 1).isdigit() \
                    else float(min(2 ** attempt, 30))
                await self._sleep(max(delay, self.min_interval))
                continue
            if resp.status_code >= 400:
                raise EdgarError(f"HTTP {resp.status_code} for {url}")
            return resp
        raise EdgarError(f"Giving up on {url} after {self.max_retries + 1} attempts ({last_problem})")

    async def get_json(self, url: str, params: Optional[dict] = None) -> Optional[dict]:
        resp = await self._get(url, params)
        if resp is None:
            return None
        try:
            return resp.json()
        except ValueError as exc:
            raise EdgarError(f"Invalid JSON from {url}") from exc

    async def get_text(self, url: str) -> Optional[str]:
        resp = await self._get(url)
        return None if resp is None else resp.text

    # ---- API wrappers ------------------------------------------------
    async def search_filings(
        self,
        *,
        query: Optional[str],
        forms: list[str],
        start_date: date,
        end_date: date,
        max_items: int,
        ciks: Optional[list[str]] = None,
    ) -> AsyncIterator[dict]:
        """Yield normalised EFTS hits (paginated) until max_items."""
        offset, yielded = 0, 0
        while yielded < max_items and offset < EFTS_MAX_OFFSET:
            params: dict[str, Any] = {
                "dateRange": "custom",
                "startdt": start_date.isoformat(),
                "enddt": end_date.isoformat(),
                "forms": ",".join(forms),
                "from": offset,
            }
            if query:
                params["q"] = query
            if ciks:
                params["ciks"] = ",".join(ciks)
            data = await self.get_json(EFTS_SEARCH_URL, params)
            hits_block = (data or {}).get("hits") or {}
            hits = hits_block.get("hits") or []
            if not hits:
                return
            for h in hits:
                yield parse_search_hit(h)
                yielded += 1
                if yielded >= max_items:
                    return
            offset += len(hits)
            total = hits_block.get("total")
            total = total.get("value") if isinstance(total, dict) else total
            if isinstance(total, int) and offset >= total:
                return

    async def get_submissions(self, cik: str) -> Optional[dict]:
        return await self.get_json(SUBMISSIONS_URL.format(cik10=pad_cik(cik)))

    async def get_companyfacts(self, cik: str) -> Optional[dict]:
        return await self.get_json(COMPANYFACTS_URL.format(cik10=pad_cik(cik)))

    async def get_form_d(self, cik: str, accession: str) -> Optional[dict]:
        xml_text = await self.get_text(form_d_xml_url(cik, accession))
        return parse_form_d_xml(xml_text) if xml_text else None

    async def resolve_cik(self, value: str) -> str:
        """Accept a CIK (digits / 'CIK123') or a ticker symbol."""
        text = str(value).strip()
        if not text:
            raise ValueError("Empty CIK/ticker")
        stripped = text[3:] if text.upper().startswith("CIK") else text
        if stripped.isdigit():
            return pad_cik(stripped)
        if self._tickers is None:
            data = await self.get_json(COMPANY_TICKERS_URL) or {}
            self._tickers = {
                str(v.get("ticker", "")).upper(): pad_cik(v["cik_str"])
                for v in data.values() if isinstance(v, dict) and "cik_str" in v
            }
        cik = self._tickers.get(text.upper())
        if not cik:
            raise ValueError(f"Ticker not found in SEC company_tickers.json: {text!r}")
        return cik
