"""openFDA aesthetic-device radar (vendored actor core, live openFDA).

The upstream client is reused as-is, so throttling, retries and pagination behave
exactly as in the Actor. The HTTP transport is injectable for tests.
"""
from __future__ import annotations

from ..provenance import source_error
from ..schemas import FdaRequest
from ..vendor.fda.openfda import OpenFDAClient, OpenFDAError
from ..vendor.fda.pipeline import collect, parse_input, run_summary, select_items
from . import ApiError, Ctx

UNITS_LABEL = "records"


async def run(payload: FdaRequest, ctx: Ctx) -> tuple[dict, int]:
    cap = int(getattr(ctx.settings, "max_fda_items", 200))
    raw = payload.model_dump(exclude_none=True)
    if raw.get("maxItems") and int(raw["maxItems"]) > cap:
        raise ApiError(422, "too_many_items",
                       f"maxItems is capped at {cap} per request; narrow the window or raise MAX_FDA_ITEMS.")
    try:
        cfg = parse_input(raw)
    except ValueError as exc:
        raise ApiError(422, "invalid_input", str(exc)) from exc

    client = OpenFDAClient(
        getattr(ctx.settings, "openfda_api_key", None),
        transport=ctx.openfda_transport,
        min_interval=getattr(ctx.settings, "openfda_min_interval", None),
    )
    try:
        async with client:
            report = await collect(cfg, client)
    except OpenFDAError as exc:  # non-retryable upstream failure
        raise ApiError(502, "upstream_error", f"openFDA: {exc}") from exc

    items = select_items(report.items, cfg)
    if report.errors and not items:
        raise ApiError(502, "upstream_error", "openFDA requests failed: " + "; ".join(report.errors)[:300])

    # report.errors holds per-query failures. Total failure already raised above; a partial
    # failure used to vanish into a normal-looking 200, so it is surfaced here.
    source_errors = [source_error("openFDA", "query_failed", str(msg)[:300], retryable=True)
                     for msg in report.errors]
    data = {
        "summary": run_summary(cfg, report, len(items), items=items),
        "sourceErrors": source_errors,
        "items": items,
        "queries": report.queries,
    }
    return data, len(items)
