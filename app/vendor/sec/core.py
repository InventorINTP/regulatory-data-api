"""Apify Actor entrypoint + `--local` CLI for SEC EDGAR Form D Radar."""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import re
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any, AsyncIterator, Optional

try:  # package execution: python -m src
    from .edgar import (
        DEFAULT_CONTACT, FORM_D_TYPES, EdgarClient, EdgarError, build_user_agent,
        extract_xbrl_metrics, filing_index_url, pad_cik,
    )
except ImportError:  # script execution: python src/main.py
    from edgar import (  # type: ignore
        DEFAULT_CONTACT, FORM_D_TYPES, EdgarClient, EdgarError, build_user_agent,
        extract_xbrl_metrics, filing_index_url, pad_cik,
    )

log = logging.getLogger("sec_edgar_radar")

MODES = ("form_d_deals", "company_filings", "xbrl_financials")
MAX_ITEMS_CAP = 2000
EVENT_NAME = "result-item"  # Pay-Per-Event event: $0.005 per row => $5.00 / 1,000
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# --------------------------------------------------------------------------
# Config
# --------------------------------------------------------------------------
@dataclass
class Config:
    mode: str = "form_d_deals"
    query: Optional[str] = None
    cik_or_ticker: Optional[str] = None
    forms: list[str] = field(default_factory=lambda: ["D", "D/A"])
    since_date: date = field(default_factory=lambda: date.today() - timedelta(days=7))
    max_items: int = 100
    user_agent_email: Optional[str] = None
    enrich_xbrl: bool = False

    @classmethod
    def from_input(cls, raw: Optional[dict], today: Optional[date] = None) -> "Config":
        raw = raw or {}
        today = today or datetime.now(timezone.utc).date()

        mode = raw.get("mode") or "form_d_deals"
        if mode not in MODES:
            raise ValueError(f"Invalid mode {mode!r}; expected one of {MODES}")

        forms_raw = raw.get("forms") or ["D", "D/A"]
        if isinstance(forms_raw, str):
            forms_raw = forms_raw.split(",")
        forms = [str(f).strip().upper() for f in forms_raw if str(f).strip()] or ["D", "D/A"]

        since_raw = (raw.get("sinceDate") or "").strip() if isinstance(raw.get("sinceDate"), str) \
            else raw.get("sinceDate")
        try:
            since = date.fromisoformat(since_raw) if since_raw else today - timedelta(days=7)
        except ValueError as exc:
            raise ValueError(f"sinceDate must be YYYY-MM-DD, got {since_raw!r}") from exc
        if since > today:
            raise ValueError("sinceDate is in the future")

        try:
            max_items = int(raw.get("maxItems") or 100)
        except (TypeError, ValueError) as exc:
            raise ValueError("maxItems must be an integer") from exc
        max_items = max(1, min(max_items, MAX_ITEMS_CAP))

        email = (raw.get("userAgentEmail") or "").strip() or os.environ.get("SEC_USER_AGENT_EMAIL")
        if email and not _EMAIL_RE.match(email):
            raise ValueError("userAgentEmail does not look like an email address")

        cfg = cls(
            mode=mode,
            query=(raw.get("query") or "").strip() or None,
            cik_or_ticker=str(raw.get("cikOrTicker") or "").strip() or None,
            forms=forms,
            since_date=since,
            max_items=max_items,
            user_agent_email=email or None,
            enrich_xbrl=bool(raw.get("enrichXbrl", False)),
        )
        if cfg.mode in ("company_filings", "xbrl_financials") and not (cfg.query or cfg.cik_or_ticker):
            raise ValueError(f"Mode {cfg.mode!r} requires `query` or `cikOrTicker`")
        return cfg


# --------------------------------------------------------------------------
# Record helpers
# --------------------------------------------------------------------------
def blank_record(cik: Optional[str]) -> dict:
    return {
        "cik": cik,
        "company_name": None,
        "ticker": None,
        "form_type": None,
        "filing_date": None,
        "accession_number": None,
        "filing_url": None,
        "industry_group": None,
        "state": None,
        "offering_amount_usd": None,
        "amount_sold_usd": None,
        "remaining_usd": None,
        "min_investment_usd": None,
        "investors_count": None,
        "executives": [],
        "sic": None,
        "sic_description": None,
        "latest_revenue_usd": None,
        "latest_net_income_usd": None,
        "latest_cash_usd": None,
        "latest_assets_usd": None,
        "financials_period_end": None,
        "scraped_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_gaps": [],
    }


def record_from_hit(hit: dict) -> dict:
    rec = blank_record(hit.get("cik"))
    rec.update(
        company_name=hit.get("company_name"),
        ticker=hit.get("ticker"),
        form_type=hit.get("form_type"),
        filing_date=hit.get("filing_date"),
        accession_number=hit.get("accession_number"),
        state=hit.get("state"),
        sic=hit.get("sic"),
    )
    if rec["cik"] and rec["accession_number"]:
        rec["filing_url"] = filing_index_url(rec["cik"], rec["accession_number"])
    else:
        rec["data_gaps"].append("filing_url_unavailable")
    return rec


def apply_form_d(rec: dict, parsed: dict) -> None:
    rec["company_name"] = parsed.get("issuer_name") or rec["company_name"]
    rec["state"] = parsed.get("state") or rec["state"]
    for k in ("industry_group", "offering_amount_usd", "amount_sold_usd", "remaining_usd",
              "min_investment_usd", "investors_count"):
        rec[k] = parsed.get(k)
    rec["executives"] = parsed.get("executives") or []
    rec["data_gaps"].extend(parsed.get("gaps") or [])
    issuer_cik = parsed.get("issuer_cik")
    if issuer_cik and issuer_cik.isdigit():  # the XML is authoritative for the issuer
        rec["cik"] = pad_cik(issuer_cik)
        if rec["accession_number"]:
            rec["filing_url"] = filing_index_url(rec["cik"], rec["accession_number"])


def apply_submissions(rec: dict, sub: Optional[dict]) -> None:
    if not sub:
        rec["data_gaps"].append("submissions_unavailable")
        return
    tickers = sub.get("tickers") or []
    rec["company_name"] = rec["company_name"] or sub.get("name")
    rec["ticker"] = rec["ticker"] or (tickers[0] if tickers else None)
    rec["sic"] = str(sub["sic"]) if sub.get("sic") else rec["sic"]
    rec["sic_description"] = sub.get("sicDescription") or rec["sic_description"]
    biz = (sub.get("addresses") or {}).get("business") or {}
    rec["state"] = rec["state"] or biz.get("stateOrCountry")


def apply_financials(rec: dict, facts: Optional[dict]) -> Optional[dict]:
    """Fill XBRL fields. Returns the 'anchor' metric entry (for filing linkage)."""
    if not facts:
        rec["data_gaps"].append("xbrl_not_available")
        return None
    m = extract_xbrl_metrics(facts)
    rec["latest_revenue_usd"] = m["revenue"]["value"] if m["revenue"] else None
    rec["latest_net_income_usd"] = m["net_income"]["value"] if m["net_income"] else None
    rec["latest_cash_usd"] = m["cash"]["value"] if m["cash"] else None
    rec["latest_assets_usd"] = m["assets"]["value"] if m["assets"] else None
    for key, label in (("revenue", "revenue"), ("net_income", "net_income"),
                       ("cash", "cash"), ("assets", "assets")):
        if m[key] is None:
            rec["data_gaps"].append(f"xbrl_{label}_unavailable")
    anchor = next((m[k] for k in ("revenue", "assets", "cash", "net_income") if m[k]), None)
    rec["financials_period_end"] = anchor["end"] if anchor else None
    return anchor


class _CompanyCache:
    """Per-run cache so each CIK costs at most one submissions + one companyfacts call."""

    def __init__(self, client: EdgarClient) -> None:
        self.client = client
        self._sub: dict[str, Optional[dict]] = {}
        self._facts: dict[str, Optional[dict]] = {}

    async def submissions(self, cik: str) -> Optional[dict]:
        if cik not in self._sub:
            self._sub[cik] = await self._safe(self.client.get_submissions, cik)
        return self._sub[cik]

    async def facts(self, cik: str) -> Optional[dict]:
        if cik not in self._facts:
            self._facts[cik] = await self._safe(self.client.get_companyfacts, cik)
        return self._facts[cik]

    @staticmethod
    async def _safe(fn: Any, cik: str) -> Optional[dict]:
        try:
            return await fn(cik)
        except EdgarError as exc:
            log.warning("Lookup failed for CIK %s: %s", cik, exc)
            return None


# --------------------------------------------------------------------------
# Pipelines
# --------------------------------------------------------------------------
async def _attach_form_d(client: EdgarClient, rec: dict, candidate_ciks: list[str]) -> None:
    """Fetch + parse primary_doc.xml; try up to 3 filing-associated CIKs."""
    accession = rec["accession_number"]
    for cik in (candidate_ciks or [rec["cik"]])[:3]:
        if not cik or not accession:
            continue
        try:
            parsed = await client.get_form_d(cik, accession)
        except EdgarError as exc:
            log.warning("Form D parse failed for %s: %s", accession, exc)
            parsed = None
        if parsed:
            apply_form_d(rec, parsed)
            return
    rec["data_gaps"].append("form_d_xml_unavailable")


async def _search_mode(client: EdgarClient, cfg: Config, cache: _CompanyCache,
                       ciks: Optional[list[str]] = None) -> AsyncIterator[dict]:
    seen: set[str] = set()
    async for hit in client.search_filings(
        query=cfg.query, forms=cfg.forms, start_date=cfg.since_date,
        end_date=datetime.now(timezone.utc).date(), max_items=cfg.max_items, ciks=ciks,
    ):
        acc = hit["accession_number"]
        if not acc or acc in seen:
            continue
        seen.add(acc)
        rec = record_from_hit(hit)
        if rec["form_type"] in FORM_D_TYPES:
            await _attach_form_d(client, rec, hit["ciks"])
        if cfg.enrich_xbrl and rec["cik"]:
            apply_submissions(rec, await cache.submissions(rec["cik"]))
            apply_financials(rec, await cache.facts(rec["cik"]))
        yield rec


async def _company_filings_for_cik(client: EdgarClient, cfg: Config, cache: _CompanyCache,
                                   cik: str) -> AsyncIterator[dict]:
    sub = await cache.submissions(cik)
    if not sub:
        raise ValueError(f"No SEC submissions found for CIK {cik}")
    recent = (sub.get("filings") or {}).get("recent") or {}
    accessions = recent.get("accessionNumber") or []
    wanted = set(cfg.forms)
    facts = await cache.facts(cik)
    emitted = 0
    for i, acc in enumerate(accessions):
        form = (recent.get("form") or [None] * len(accessions))[i]
        filed = (recent.get("filingDate") or [None] * len(accessions))[i]
        if form not in wanted or not filed or filed < cfg.since_date.isoformat():
            continue
        rec = blank_record(cik)
        rec.update(form_type=form, filing_date=filed, accession_number=acc,
                   filing_url=filing_index_url(cik, acc))
        apply_submissions(rec, sub)
        if form in FORM_D_TYPES:
            await _attach_form_d(client, rec, [cik])
        apply_financials(rec, facts)
        yield rec
        emitted += 1
        if emitted >= cfg.max_items:
            return
    if emitted == 0:
        log.warning(
            "CIK %s has no %s filings since %s - widen `forms` (e.g. 10-K,10-Q,8-K,S-1) "
            "or move `sinceDate` back; the default form set is D,D/A.",
            cik, "/".join(cfg.forms), cfg.since_date.isoformat(),
        )


async def _xbrl_mode(client: EdgarClient, cfg: Config, cache: _CompanyCache) -> AsyncIterator[dict]:
    ciks: list[str] = []
    if cfg.cik_or_ticker:
        ciks = [await client.resolve_cik(cfg.cik_or_ticker)]
    else:
        async for hit in client.search_filings(
            query=cfg.query, forms=cfg.forms, start_date=cfg.since_date,
            end_date=datetime.now(timezone.utc).date(), max_items=cfg.max_items,
        ):
            for c in hit["ciks"][:1]:
                if c not in ciks:
                    ciks.append(c)
            if len(ciks) >= cfg.max_items:
                break
    for cik in ciks[: cfg.max_items]:
        sub, facts = await cache.submissions(cik), await cache.facts(cik)
        rec = blank_record(cik)
        rec["form_type"] = "XBRL"
        apply_submissions(rec, sub)
        anchor = apply_financials(rec, facts)
        if anchor:  # link the row to the filing the numbers came from
            rec["form_type"] = anchor.get("form") or "XBRL"
            rec["filing_date"] = anchor.get("filed")
            rec["accession_number"] = anchor.get("accn")
            if anchor.get("accn"):
                rec["filing_url"] = filing_index_url(cik, anchor["accn"])
        yield rec


async def collect(client: EdgarClient, cfg: Config) -> AsyncIterator[dict]:
    """Main pipeline: yields normalised records for the configured mode."""
    cache = _CompanyCache(client)
    if cfg.mode == "xbrl_financials":
        async for rec in _xbrl_mode(client, cfg, cache):
            yield rec
    elif cfg.mode == "company_filings" and cfg.cik_or_ticker:
        cik = await client.resolve_cik(cfg.cik_or_ticker)
        async for rec in _company_filings_for_cik(client, cfg, cache, cik):
            yield rec
    else:
        ciks = [await client.resolve_cik(cfg.cik_or_ticker)] if cfg.cik_or_ticker else None
        async for rec in _search_mode(client, cfg, cache, ciks):
            yield rec


# --------------------------------------------------------------------------
# Apify Actor mode
# --------------------------------------------------------------------------
async def _charge(Actor: Any) -> bool:
    """Charge one PPE event. Returns True when the user's spending limit is reached."""
    charge = getattr(Actor, "charge", None)
    if charge is None:
        return False
    try:
        result = await charge(event_name=EVENT_NAME)
    except Exception as exc:  # never lose data because billing hiccuped
        log.warning("Charge failed: %s", exc)
        return False
    return bool(getattr(result, "event_charge_limit_reached", False))


async def actor_main() -> None:
    from apify import Actor  # imported lazily so --local and tests don't need it

    async with Actor:
        cfg = Config.from_input(await Actor.get_input())
        if not cfg.user_agent_email:
            Actor.log.warning(
                "No userAgentEmail set; using placeholder %s. SEC may throttle or block "
                "placeholder contacts - set a real address.", DEFAULT_CONTACT)
        await Actor.set_status_message(f"Running {cfg.mode} since {cfg.since_date.isoformat()}")
        count = 0
        async with EdgarClient(build_user_agent(cfg.user_agent_email)) as client:
            try:
                async for rec in collect(client, cfg):
                    await Actor.push_data(rec)
                    count += 1
                    if count % 25 == 0:
                        await Actor.set_status_message(f"{count} rows so far")
                    if await _charge(Actor):
                        Actor.log.info("Max charged results reached; stopping.")
                        break
            except EdgarError as exc:
                await Actor.set_status_message(f"SEC error after {count} rows: {exc}")
                if count == 0:
                    raise
        await Actor.set_status_message(f"Done: {count} rows")


# --------------------------------------------------------------------------
# Local CLI mode
# --------------------------------------------------------------------------
def _build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="SEC EDGAR Form D Radar (local mode)")
    p.add_argument("--local", action="store_true", help="run without the Apify platform")
    p.add_argument("--input", help="path to an Actor-style input JSON file")
    p.add_argument("--mode", choices=MODES)
    p.add_argument("--query")
    p.add_argument("--cik-or-ticker", dest="cikOrTicker")
    p.add_argument("--forms", help="comma-separated, e.g. D,D/A")
    p.add_argument("--since", dest="sinceDate", help="YYYY-MM-DD")
    p.add_argument("--max-items", dest="maxItems", type=int)
    p.add_argument("--email", dest="userAgentEmail")
    p.add_argument("--enrich-xbrl", dest="enrichXbrl", action="store_true", default=None)
    p.add_argument("--output", help="write JSON array here instead of printing JSON lines")
    return p


async def local_main(argv: Optional[list[str]] = None) -> int:
    args = _build_arg_parser().parse_args(argv)
    raw: dict[str, Any] = {}
    if args.input:
        with open(args.input, encoding="utf-8") as fh:
            raw = json.load(fh)
    for key in ("mode", "query", "cikOrTicker", "forms", "sinceDate", "maxItems",
                "userAgentEmail", "enrichXbrl"):
        val = getattr(args, key, None)
        if val is not None:
            raw[key] = val
    cfg = Config.from_input(raw)
    rows: list[dict] = []
    async with EdgarClient(build_user_agent(cfg.user_agent_email)) as client:
        async for rec in collect(client, cfg):
            if args.output:
                rows.append(rec)
            else:
                print(json.dumps(rec, ensure_ascii=False))
    if args.output:
        with open(args.output, "w", encoding="utf-8") as fh:
            json.dump(rows, fh, ensure_ascii=False, indent=2)
        print(f"Wrote {len(rows)} rows to {args.output}", file=sys.stderr)
    return 0


def entrypoint() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    if "--local" in sys.argv[1:]:
        sys.exit(asyncio.run(local_main(sys.argv[1:])))
    asyncio.run(actor_main())


if __name__ == "__main__":
    entrypoint()
