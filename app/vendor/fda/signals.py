"""Rule-based `risk_or_catalyst_signal`. Every threshold is configurable; nothing is statistical.

Precedence when a rule set could match several: RECALL_ALERT > SERIOUS_ADVERSE_TREND > NEW_CLEARANCE > NORMAL.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .constants import (
    SIGNAL_NEW_CLEARANCE,
    SIGNAL_NORMAL,
    SIGNAL_PRIORITY,
    SIGNAL_RECALL_ALERT,
    SIGNAL_SERIOUS_ADVERSE_TREND,
)


@dataclass(frozen=True)
class SignalConfig:
    catalyst_window_days: int = 90        # clearance/approval counts as "new" for this long
    trend_window_days: int = 90           # MAUDE "recent" window; the prior window has equal length
    serious_event_threshold: int = 5      # min deaths+injuries in the recent window
    trend_ratio_threshold: float = 1.5    # recent serious / prior serious must reach this (or prior == 0)
    recall_window_days: int = 180         # recall posted within this window and not terminated


def apply_signal(item: dict[str, Any], signal: str, reasons: list[str]) -> dict[str, Any]:
    item["risk_or_catalyst_signal"] = signal
    item["signal_priority"] = SIGNAL_PRIORITY[signal]
    item["signal_reasons"] = reasons
    return item


def clearance_signal(item: dict[str, Any], cfg: SignalConfig) -> tuple[str, list[str]]:
    code = (item.get("decision_code") or "").upper()
    age = item.get("days_since_primary_date")
    if age is None or age < 0 or age > cfg.catalyst_window_days:
        return SIGNAL_NORMAL, []
    if item["record_type"] == "510k_clearance":
        cleared = code.startswith("SE")  # SESE, SESK, SESU, ... = substantially equivalent
        label = "510(k) clearance"
    else:
        cleared = code == "APPR" and bool(item.get("is_original_pma"))  # original PMA approvals only
        label = "original PMA approval"
    if not cleared:
        return SIGNAL_NORMAL, []
    return SIGNAL_NEW_CLEARANCE, [f"{label} {age} days ago (decision code {code or 'n/a'})"]


def recall_signal(item: dict[str, Any], cfg: SignalConfig) -> tuple[str, list[str]]:
    age = item.get("days_since_primary_date")
    if age is None or age < 0 or age > cfg.recall_window_days or not item.get("is_active", True):
        return SIGNAL_NORMAL, []
    reasons = [f"recall posted {age} days ago, status '{item.get('recall_status') or 'unknown'}'"]
    if item.get("severity_keywords"):
        reasons.append("severity terms in reason: " + ", ".join(item["severity_keywords"]))
    return SIGNAL_RECALL_ALERT, reasons


def maude_signal(summary: dict[str, Any], cfg: SignalConfig) -> tuple[str, list[str]]:
    """`summary` carries recent_* / prior_* counts (see pipeline.aggregate_maude)."""
    recent = int(summary.get("recent_serious_events") or 0)
    prior = int(summary.get("prior_serious_events") or 0)
    if recent < cfg.serious_event_threshold:
        return SIGNAL_NORMAL, []
    if prior > 0 and recent / prior < cfg.trend_ratio_threshold:
        return SIGNAL_NORMAL, []
    ratio_txt = "no serious events in prior window" if prior == 0 else f"{recent / prior:.2f}x prior window ({prior})"
    reasons = [
        f"{recent} serious (death+injury) reports in the last {cfg.trend_window_days} days, {ratio_txt}"
    ]
    if int(summary.get("recent_deaths") or 0) > 0:
        reasons.append(f"{summary['recent_deaths']} death report(s) in recent window")
    return SIGNAL_SERIOUS_ADVERSE_TREND, reasons


def score_item(item: dict[str, Any], cfg: SignalConfig) -> dict[str, Any]:
    """Apply the right rule for the item's record_type (maude summaries are scored in the pipeline)."""
    rt = item.get("record_type")
    if rt in {"510k_clearance", "pma_approval"}:
        sig, reasons = clearance_signal(item, cfg)
    elif rt == "device_recall":
        sig, reasons = recall_signal(item, cfg)
    else:
        return item
    return apply_signal(item, sig, reasons)
