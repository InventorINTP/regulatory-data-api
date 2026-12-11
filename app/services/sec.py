"""SEC EDGAR Form D / filings / XBRL (vendored actor core, live SEC).

The SEC asks for a descriptive User-Agent carrying a monitored address, so the
address is configuration (SEC_USER_AGENT_EMAIL), never a request parameter.
"""
from __future__ import annotations

from ..provenance import source_error
from ..schemas import SecRequest
from ..vendor.sec.core import Config as SecConfig
from ..vendor.sec.core import collect
from ..vendor.sec.edgar import EdgarClient, EdgarError, build_user_agent
from . import ApiError, Ctx

UNITS_LABEL = "filings"


async def run(payload: SecRequest, ctx: Ctx) -> tuple[dict, int]:
    cap = int(getattr(ctx.settings, "max_sec_items", 200))
    raw = payload.model_dump(exclude_none=True)
    if raw.get("maxItems") and int(raw["maxItems"]) > cap:
        raise ApiError(422, "too_many_items",
                       f"maxItems is capped at {cap} per request; narrow sinceDate or raise MAX_SEC_ITEMS.")
    try:
        cfg = SecConfig.from_input(raw)
    except ValueError as exc:
        raise ApiError(422, "invalid_input", str(exc)) from exc

    email = getattr(ctx.settings, "sec_contact_email", None)
    client = EdgarClient(build_user_agent(email), transport=ctx.sec_transport)
    items: list[dict] = []
    try:
        async with client:
            async for item in collect(client, cfg):
                items.append(item)
                if len(items) >= (cfg.max_items or cap):
                    break
    except (EdgarError, ValueError) as exc:
        # EdgarError = transport/parse failure; ValueError here = the company or ticker has no
        # submissions, which is an upstream data problem rather than a malformed request.
        raise ApiError(502, "upstream_error", f"SEC EDGAR: {exc}") from exc

    gaps = sorted({gap for item in items for gap in (item.get("data_gaps") or [])})
    data = {
        "summary": {
            "mode": cfg.mode,
            "requested": cfg.max_items,
            "returned": len(items),
            "since_date": cfg.since_date.isoformat(),
            "forms": cfg.forms,
            "data_gaps": gaps,
            "note": "public EDGAR data; credit the SEC as the source. Form D names individuals - "
                    "treat them as personal data for outreach.",
        },
        "sourceErrors": [source_error("SEC EDGAR", "data_gap", str(gap), severity="warning")
                         for gap in gaps],
        "items": items,
    }
    return data, len(items)
