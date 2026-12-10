"""Input parsing, per-mode collection, ranking. No Apify imports - shared by Actor and --local CLI."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any

from .constants import (
    ADVISORY_COMMITTEES,
    MODE_510K,
    MODE_MAUDE,
    MODE_RADAR,
    MODE_RECALLS,
    MODES,
    SIGNAL_NORMAL,
    SIGNAL_SERIOUS_ADVERSE_TREND,
)
from .normalize import (
    base_item,
    clean_product_code,
    days_between,
    normalize_510k,
    normalize_event,
    normalize_event_type,
    normalize_pma,
    normalize_recall,
    parse_date,
    search_safe_term,
)
from .openfda import OpenFDAClient, OpenFDAError, public_url
from .presets import DEFAULT_PRESET_KEYS, PRESETS, Watch
from .queries import build_search, build_subject_search, date_range
from .signals import SignalConfig, apply_signal, maude_signal, score_item

log = logging.getLogger("fda_radar.pipeline")

MAX_WATCHES = 25
GROUP_FIELDS = {
    "brand": "device.brand_name.exact",
    "manufacturer": "device.manufacturer_d_name.exact",
    "product_code": "device.device_report_product_code.exact",
}
GROUP_BY_VALUES = ("query", *GROUP_FIELDS)
MAUDE_OUTPUTS = ("aggregated", "events")


@dataclass(frozen=True)
class Config:
    mode: str
    watches: tuple[Watch, ...]
    start: date
    end: date
    max_items: int = 100
    include_pma: bool = False
    include_pma_supplements: bool = False
    maude_output: str = "aggregated"
    group_by: str = "query"
    max_groups: int = 10
    include_narratives: bool = False
    only_signals: bool = False
    signal: SignalConfig = field(default_factory=SignalConfig)


@dataclass
class RunReport:
    items: list[dict[str, Any]] = field(default_factory=list)
    queries: list[dict[str, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    requests: int = 0


# --------------------------------------------------------------------------------------------
# Input parsing
# --------------------------------------------------------------------------------------------

def _str_list(value: Any, name: str, limit: int = 50) -> tuple[str, ...]:
    if value is None or value == "":
        return ()
    if isinstance(value, str):
        value = re.split(r"[,\n]", value)
    if not isinstance(value, (list, tuple)):
        raise ValueError(f"'{name}' must be a list of strings")
    out = list(dict.fromkeys(str(v).strip() for v in value if str(v).strip()))
    if len(out) > limit:
        raise ValueError(f"'{name}' accepts at most {limit} entries")
    return tuple(out)


def _int(raw: dict[str, Any], key: str, default: int, lo: int, hi: int) -> int:
    value = raw.get(key, default)
    if value is None or value == "":
        value = default
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"'{key}' must be an integer") from None
    if not lo <= number <= hi:
        raise ValueError(f"'{key}' must be between {lo} and {hi}")
    return number


def _float(raw: dict[str, Any], key: str, default: float, lo: float, hi: float) -> float:
    value = raw.get(key, default)
    if value is None or value == "":
        value = default
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"'{key}' must be a number") from None
    if not lo <= number <= hi:
        raise ValueError(f"'{key}' must be between {lo} and {hi}")
    return number


def _iso_date(raw: dict[str, Any], key: str) -> date | None:
    text = raw.get(key)
    if text is None or str(text).strip() == "":
        return None
    parsed = parse_date(text)
    if not parsed:
        raise ValueError(f"'{key}' must be a date like 2025-01-31")
    return date.fromisoformat(parsed)


def parse_input(raw: dict[str, Any] | None, *, today: date | None = None) -> Config:
    raw = dict(raw or {})
    today = today or datetime.now(timezone.utc).date()

    mode = raw.get("mode") or MODE_RADAR
    if mode not in MODES:
        raise ValueError(f"'mode' must be one of {', '.join(MODES)}")

    presets = _str_list(raw.get("aestheticPresets"), "aestheticPresets")
    unknown = [p for p in presets if p not in PRESETS]
    if unknown:
        raise ValueError(f"Unknown preset(s): {', '.join(unknown)}. Valid: {', '.join(PRESETS)}")
    keywords = _str_list(raw.get("keywords"), "keywords")
    codes = tuple(c for c in (clean_product_code(c) for c in _str_list(raw.get("productCodes"), "productCodes")) if c)
    manufacturers = _str_list(raw.get("manufacturers"), "manufacturers")
    committees = tuple(c.upper() for c in _str_list(raw.get("advisoryCommittees"), "advisoryCommittees"))
    bad = [c for c in committees if c not in ADVISORY_COMMITTEES]
    if bad:
        raise ValueError(f"Unknown advisory committee code(s): {', '.join(bad)}. Valid: {', '.join(ADVISORY_COMMITTEES)}")

    watches: list[Watch] = [PRESETS[p].to_watch(manufacturers, committees) for p in presets]
    for kw in keywords:
        watches.append(Watch(kw, keywords=(kw,), manufacturers=manufacturers, committees=committees))
    for code in codes:
        watches.append(Watch(f"product_code:{code}", product_codes=(code,), manufacturers=manufacturers, committees=committees))
    if not keywords and not codes:
        if manufacturers and not presets:
            watches.extend(Watch(f"manufacturer:{m}", manufacturers=(m,), committees=committees) for m in manufacturers)
        elif committees and not presets:
            watches.append(Watch("committee:" + "+".join(committees), committees=committees))
    if not watches:
        watches = [PRESETS[k].to_watch() for k in DEFAULT_PRESET_KEYS]
    if len(watches) > MAX_WATCHES:
        raise ValueError(f"Too many search targets ({len(watches)}); the maximum is {MAX_WATCHES}")

    end = min(_iso_date(raw, "endDate") or today, today)
    start = _iso_date(raw, "startDate") or end - timedelta(days=_int(raw, "daysBack", 365, 1, 3650))
    if start > end:
        raise ValueError("'startDate' must not be after 'endDate'")

    maude_output = raw.get("maudeOutput") or "aggregated"
    group_by = raw.get("maudeGroupBy") or "query"
    if maude_output not in MAUDE_OUTPUTS:
        raise ValueError(f"'maudeOutput' must be one of {', '.join(MAUDE_OUTPUTS)}")
    if group_by not in GROUP_BY_VALUES:
        raise ValueError(f"'maudeGroupBy' must be one of {', '.join(GROUP_BY_VALUES)}")

    signal = SignalConfig(
        catalyst_window_days=_int(raw, "catalystWindowDays", 90, 1, 3650),
        trend_window_days=_int(raw, "trendWindowDays", 90, 7, 1095),
        serious_event_threshold=_int(raw, "seriousEventThreshold", 5, 1, 100000),
        trend_ratio_threshold=_float(raw, "trendRatioThreshold", 1.5, 1.0, 100.0),
        recall_window_days=_int(raw, "recallWindowDays", 180, 1, 3650),
    )
    return Config(
        mode=mode,
        watches=tuple(watches),
        start=start,
        end=end,
        max_items=_int(raw, "maxItems", 100, 1, 10000),
        include_pma=bool(raw.get("includePma", False)) or mode == MODE_RADAR,
        include_pma_supplements=bool(raw.get("includePmaSupplements", False)),
        maude_output=maude_output,
        group_by=group_by,
        max_groups=_int(raw, "maxGroups", 10, 1, 50),
        include_narratives=bool(raw.get("includeNarratives", False)),
        only_signals=bool(raw.get("onlySignals", False)),
        signal=signal,
    )


# --------------------------------------------------------------------------------------------
# Collection
# --------------------------------------------------------------------------------------------

def _windows(cfg: Config) -> dict[str, date]:
    n = cfg.signal.trend_window_days
    recent_start = cfg.end - timedelta(days=n - 1)
    prior_end = recent_start - timedelta(days=1)
    return {
        "recent_start": recent_start,
        "recent_end": cfg.end,
        "prior_start": prior_end - timedelta(days=n - 1),
        "prior_end": prior_end,
    }


def _log_query(report: RunReport, source: str, watch: Watch, endpoint: str, search: str | None, **params: Any) -> None:
    report.queries.append({"source": source, "watch": watch.label, "url": public_url(endpoint, search, **params)})


async def _fetch_clearances(client: OpenFDAClient, cfg: Config, watch: Watch, endpoint: str,
                            today: date, ts: str, report: RunReport) -> list[dict[str, Any]]:
    search = build_search(endpoint, watch, cfg.start, cfg.end)
    if search is None:
        return []
    _log_query(report, endpoint, watch, endpoint, search, sort="decision_date:desc", limit=100)
    norm = normalize_510k if endpoint == "510k" else normalize_pma
    keep_supplements = endpoint == "pma" and cfg.include_pma_supplements
    # PMA supplements are numerous; scan deeper so dropping them still leaves up to max_items originals.
    scan_cap = cfg.max_items if endpoint == "510k" or keep_supplements else min(cfg.max_items * 5, 5000)
    items: list[dict[str, Any]] = []
    async for raw in client.iter_records(endpoint, search, max_records=scan_cap, sort="decision_date:desc"):
        item = norm(raw, today=today, retrieved_at=ts)
        if endpoint == "pma" and not keep_supplements and not item["is_original_pma"]:
            continue
        item["matched_watches"] = [watch.label]
        items.append(score_item(item, cfg.signal))
        if len(items) >= cfg.max_items:
            break
    return items


async def _fetch_recalls(client: OpenFDAClient, cfg: Config, watch: Watch,
                         today: date, ts: str, report: RunReport) -> list[dict[str, Any]]:
    search = build_search("recall", watch, cfg.start, cfg.end)
    if search is None:
        return []
    _log_query(report, "recall", watch, "recall", search, sort="event_date_posted:desc", limit=100)
    items = []
    async for raw in client.iter_records("recall", search, max_records=cfg.max_items, sort="event_date_posted:desc"):
        item = normalize_recall(raw, today=today, retrieved_at=ts)
        item["matched_watches"] = [watch.label]
        items.append(score_item(item, cfg.signal))
    return items


async def _event_type_counts(client: OpenFDAClient, search: str) -> dict[str, int]:
    out = {"DEATH": 0, "INJURY": 0, "MALFUNCTION": 0, "OTHER": 0, "UNKNOWN": 0}
    for row in await client.count("event", search, "event_type.exact", limit=50):
        out[normalize_event_type(row.get("term"))] += int(row.get("count") or 0)
    return out


async def _top_terms(client: OpenFDAClient, search: str, field_name: str, report: RunReport, n: int = 10) -> list[dict[str, Any]]:
    try:
        rows = await client.count("event", search, field_name, limit=n)
    except OpenFDAError as exc:
        report.warnings.append(f"{field_name} counts unavailable: {exc}")
        return []
    return [{"term": r.get("term"), "count": int(r.get("count") or 0)} for r in rows[:n] if r.get("term")]


async def _aggregate_group(client: OpenFDAClient, cfg: Config, watch: Watch, subject: str, extra: str | None,
                           group_key: str, today: date, ts: str, report: RunReport) -> dict[str, Any] | None:
    w = _windows(cfg)

    def search_for(start: date, end: date) -> str:
        parts = [subject, date_range("date_received", start, end)]
        if extra:
            parts.append(extra)
        return " AND ".join(parts)

    full = search_for(cfg.start, cfg.end)
    total_counts = await _event_type_counts(client, full)
    total = sum(total_counts.values())
    if total == 0:
        return None
    recent = await _event_type_counts(client, search_for(w["recent_start"], w["recent_end"]))
    prior = await _event_type_counts(client, search_for(w["prior_start"], w["prior_end"]))
    patient_problems = await _top_terms(client, full, "patient.patient_problems.exact", report)
    device_problems = await _top_terms(client, full, "product_problems.exact", report)
    latest, _ = await client.search("event", full, limit=3, sort="date_received:desc")
    latest_date = parse_date(latest[0].get("date_received")) if latest else None

    by = cfg.group_by
    label = watch.label if by == "query" else group_key
    item = base_item(
        "maude_summary",
        source_id=f"{watch.label}|{by}:{group_key or '*'}",
        detail_url=None,
        device_name=label if by in {"query", "brand"} else None,
        company=group_key if by == "manufacturer" else None,
        product_code=group_key if by == "product_code" else None,
        primary_date=latest_date,
        endpoint="device/event.json",
        today=today,
        retrieved_at=ts,
    )
    recent_serious = recent["DEATH"] + recent["INJURY"]
    prior_serious = prior["DEATH"] + prior["INJURY"]
    item.update(
        group_by=by,
        group_key=group_key or watch.label,
        window_start=cfg.start.isoformat(),
        window_end=cfg.end.isoformat(),
        recent_window_start=w["recent_start"].isoformat(),
        recent_window_end=w["recent_end"].isoformat(),
        prior_window_start=w["prior_start"].isoformat(),
        prior_window_end=w["prior_end"].isoformat(),
        total_reports=total,
        deaths=total_counts["DEATH"],
        injuries=total_counts["INJURY"],
        malfunctions=total_counts["MALFUNCTION"],
        other_events=total_counts["OTHER"] + total_counts["UNKNOWN"],
        serious_events=total_counts["DEATH"] + total_counts["INJURY"],
        recent_total_reports=sum(recent.values()),
        recent_deaths=recent["DEATH"],
        recent_injuries=recent["INJURY"],
        recent_malfunctions=recent["MALFUNCTION"],
        recent_serious_events=recent_serious,
        prior_total_reports=sum(prior.values()),
        prior_serious_events=prior_serious,
        serious_trend_ratio=round(recent_serious / prior_serious, 2) if prior_serious else None,
        top_patient_problems=patient_problems,
        top_device_problems=device_problems,
        latest_report_date=latest_date,
        example_report_numbers=[r.get("report_number") for r in latest if r.get("report_number")],
        matched_watches=[watch.label],
    )
    sig, reasons = maude_signal(item, cfg.signal)
    return apply_signal(item, sig, reasons)


async def _group_extras(client: OpenFDAClient, cfg: Config, watch: Watch, subject: str, report: RunReport) -> list[tuple[str, str | None]]:
    if cfg.group_by == "query":
        return [("", None)]
    field_name = GROUP_FIELDS[cfg.group_by]
    full = f"{subject} AND {date_range('date_received', cfg.start, cfg.end)}"
    rows = await client.count("event", full, field_name, limit=cfg.max_groups)
    extras: list[tuple[str, str | None]] = []
    for row in rows[: cfg.max_groups]:
        term = str(row.get("term") or "")
        # The label keeps the original text; only the query phrase is sanitised.
        safe = search_safe_term(term)
        if not term or not safe:
            continue
        extras.append((term, f'{field_name}:"{safe}"'))
    return extras


async def _fetch_maude_summaries(client: OpenFDAClient, cfg: Config, watch: Watch,
                                 today: date, ts: str, report: RunReport) -> list[dict[str, Any]]:
    subject = build_subject_search("event", watch)
    if subject is None:
        return []
    _log_query(report, "event", watch, "event", f"{subject} AND {date_range('date_received', cfg.start, cfg.end)}", count="event_type.exact")
    items = []
    for key, extra in await _group_extras(client, cfg, watch, subject, report):
        try:
            item = await _aggregate_group(client, cfg, watch, subject, extra, key, today, ts, report)
        except OpenFDAError as exc:
            # One unparseable brand/manufacturer term must not discard the whole watch.
            report.warnings.append(f"MAUDE group '{key}' skipped: {exc}")
            continue
        if item:
            items.append(item)
    return items


async def _fetch_maude_events(client: OpenFDAClient, cfg: Config, watch: Watch,
                              today: date, ts: str, report: RunReport) -> list[dict[str, Any]]:
    subject = build_subject_search("event", watch)
    if subject is None:
        return []
    full = f"{subject} AND {date_range('date_received', cfg.start, cfg.end)}"
    _log_query(report, "event", watch, "event", full, sort="date_received:desc", limit=100)
    # Watch-level trend context (query-level, regardless of group_by) so serious events can carry the signal.
    summary = await _aggregate_group(client, replace_group(cfg), watch, subject, None, "", today, ts, report)
    trend = summary is not None and summary["risk_or_catalyst_signal"] == SIGNAL_SERIOUS_ADVERSE_TREND
    recent_start = _windows(cfg)["recent_start"].isoformat()
    items = []
    async for raw in client.iter_records("event", full, max_records=cfg.max_items, sort="date_received:desc"):
        item = normalize_event(raw, today=today, retrieved_at=ts, include_narrative=cfg.include_narratives)
        item["matched_watches"] = [watch.label]
        if trend and item["serious"] and (item["date_received"] or "") >= recent_start:
            apply_signal(item, SIGNAL_SERIOUS_ADVERSE_TREND, [f"serious report inside a flagged watch: {r}" for r in summary["signal_reasons"]])
        items.append(item)
    return items


def replace_group(cfg: Config) -> Config:
    """Copy of cfg with group_by='query' (watch-level aggregation)."""
    from dataclasses import replace

    return replace(cfg, group_by="query")


def _sources_for(cfg: Config) -> list[str]:
    if cfg.mode == MODE_510K:
        return ["510k", "pma"] if cfg.include_pma else ["510k"]
    if cfg.mode == MODE_MAUDE:
        return ["event"]
    if cfg.mode == MODE_RECALLS:
        return ["recall"]
    return ["510k", "pma", "event", "recall"]


async def collect(cfg: Config, client: OpenFDAClient, *, today: date | None = None) -> RunReport:
    today = today or datetime.now(timezone.utc).date()
    ts = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    report = RunReport()
    sources = _sources_for(cfg)
    raw_items: list[dict[str, Any]] = []

    for watch in cfg.watches:
        for source in sources:
            try:
                if source in {"510k", "pma"}:
                    raw_items += await _fetch_clearances(client, cfg, watch, source, today, ts, report)
                elif source == "recall":
                    raw_items += await _fetch_recalls(client, cfg, watch, today, ts, report)
                elif cfg.mode == MODE_MAUDE and cfg.maude_output == "events":
                    raw_items += await _fetch_maude_events(client, cfg, watch, today, ts, report)
                else:
                    raw_items += await _fetch_maude_summaries(client, cfg, watch, today, ts, report)
            except OpenFDAError as exc:
                message = f"{source} / {watch.label}: {exc}"
                log.warning("Source failed: %s", message)
                report.errors.append(message)

    report.items = rank(merge_items(raw_items))
    report.warnings += client.warnings
    report.requests = client.requests_made
    return report


# --------------------------------------------------------------------------------------------
# Merge / rank / select
# --------------------------------------------------------------------------------------------

def merge_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Dedupe records matched by several watches; keep one row listing all matching watches."""
    merged: dict[tuple[str, str], dict[str, Any]] = {}
    out: list[dict[str, Any]] = []
    for item in items:
        sid = item.get("source_id")
        if not sid:
            out.append(item)
            continue
        key = (item["record_type"], sid)
        if key in merged:
            existing = merged[key]
            existing["matched_watches"] = list(dict.fromkeys([*existing["matched_watches"], *item["matched_watches"]]))
            continue
        merged[key] = item
        out.append(item)
    return out


def rank(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Most urgent signal first, then most recent primary_date."""
    by_date = sorted(items, key=lambda i: i.get("primary_date") or "", reverse=True)
    return sorted(by_date, key=lambda i: i.get("signal_priority", 0), reverse=True)


def select_items(items: list[dict[str, Any]], cfg: Config) -> list[dict[str, Any]]:
    chosen = [i for i in items if i.get("risk_or_catalyst_signal") != SIGNAL_NORMAL] if cfg.only_signals else list(items)
    return chosen[: cfg.max_items]


def describe_queries(cfg: Config) -> list[dict[str, str]]:
    """Offline preview of the openFDA queries a run would issue (no network)."""
    out: list[dict[str, str]] = []
    for watch in cfg.watches:
        for source in _sources_for(cfg):
            search = build_search(source, watch, cfg.start, cfg.end)
            if search is None:
                continue
            sort = {"510k": "decision_date:desc", "pma": "decision_date:desc", "recall": "event_date_posted:desc", "event": "date_received:desc"}[source]
            out.append({"source": source, "watch": watch.label, "url": public_url(source, search, sort=sort, limit=100)})
    return out


def run_summary(cfg: Config, report: RunReport, emitted: int, charged: int | None = None,
                items: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    counted = items if items is not None else report.items[: max(emitted, 0)]
    counts: dict[str, int] = {}
    for item in counted:
        counts[item["risk_or_catalyst_signal"]] = counts.get(item["risk_or_catalyst_signal"], 0) + 1
    return {
        "mode": cfg.mode,
        "window": {"start": cfg.start.isoformat(), "end": cfg.end.isoformat()},
        "watches": [w.label for w in cfg.watches],
        "found": len(report.items),
        "emitted": emitted,
        "charged_events": charged,
        "emitted_by_signal": counts,
        "openfda_requests": report.requests,
        "warnings": report.warnings,
        "errors": report.errors,
        "days_covered": days_between(cfg.start.isoformat(), cfg.end),
    }
