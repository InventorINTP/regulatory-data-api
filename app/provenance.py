"""Provenance helpers: `legal_basis` and `sourceErrors`.

Two questions a compliance buyer asks of every answer:

1. *On what legal text does this verdict rest?*  -> `legal_basis`
2. *If nothing was flagged, is that because there was nothing to flag, or because a
   source could not be read / could not evaluate my input?* -> `sourceErrors`

`sourceErrors` is a list that is **empty only when every source answered and was able
to evaluate the request**. Each entry is
``{"source", "kind", "severity", "message", "retryable", ...extra}`` where severity is
``"error"`` (part of the answer is missing) or ``"warning"`` (the answer is complete but
less trustworthy than it looks).

This module never touches the network and never edits ``app/vendor`` (that tree is
overwritten by ``tools/vendor_actors.py``).
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

TABLE_PATH = Path(__file__).resolve().parent / "vendor" / "mfds" / "data" / "mfds_master.json"

# The notices below were read off the MFDS notice pages (mfds.go.kr) on 2026-12-11.
# They are the *currency check*: if the bundled table's edition string does not mention
# the notice number listed here, the response says so. Update these when MFDS publishes
# a new full text, then refresh the table.
CURRENT_NOTICES: dict[str, dict] = {
    "cosmetic_safety_standard": {
        "notice": "제2026-19호",
        "date": "2026-03-18",
        "url": "https://www.mfds.go.kr/brd/m_211/view.do?seq=14956",
    },
    "allergen_labelling": {
        "notice": "제2026-56호",
        "date": "2026-08-05",
        "url": "https://www.mfds.go.kr/brd/m_211/view.do?seq=14985",
    },
}

_LATIN = re.compile(r"[A-Za-z]")


def source_error(source: str, kind: str, message: str, *, severity: str = "error",
                 retryable: bool = False, **extra) -> dict:
    """One `sourceErrors` entry."""
    if severity not in {"error", "warning"}:
        raise ValueError(f"severity must be 'error' or 'warning', got {severity!r}")
    entry = {"source": source, "kind": kind, "severity": severity,
             "message": message, "retryable": retryable}
    entry.update({k: v for k, v in extra.items() if v is not None})
    return entry


# --------------------------------------------------------------------------- MFDS table
@lru_cache(maxsize=1)
def _annex_name_coverage() -> dict[str, dict[str, int]]:
    """{'prohibited': {'total': n, 'english': n}, ...} read once from the bundled table."""
    doc = json.loads(TABLE_PATH.read_text(encoding="utf-8"))
    out: dict[str, dict[str, int]] = {}
    for key in ("prohibited", "restricted", "allergens"):
        rows = doc.get(key, [])
        out[key] = {
            "total": len(rows),
            "english": sum(1 for r in rows if _has_english(r)),
        }
    return out


def _has_english(row: dict) -> bool:
    if row.get("inci_en"):
        return True
    return any(isinstance(a, dict) and a.get("name") for a in row.get("inci_en_aliases") or [])


def _notice_is_current(table_edition: str | None, key: str) -> bool:
    return bool(table_edition) and CURRENT_NOTICES[key]["notice"] in table_edition


def mfds_instruments(table_edition: str | None, source_urls: dict | None) -> list[dict]:
    """Instruments the request was screened against (listed even when nothing was flagged)."""
    urls = source_urls or {}
    return [
        {
            "key": "cosmetic_safety_standard",
            "instrument": "화장품 안전기준 등에 관한 규정",
            "instrument_en": "Regulation on Safety Standards, etc. for Cosmetics",
            "issuer": "식품의약품안전처",
            "parent_act": "화장품법 제8조",
            "provisions": {"별표 1": "사용할 수 없는 원료", "별표 2": "사용상의 제한이 필요한 원료"},
            "table_edition": table_edition,
            "current_notice": CURRENT_NOTICES["cosmetic_safety_standard"],
            "table_is_current": _notice_is_current(table_edition, "cosmetic_safety_standard"),
            "source_urls": urls,
        },
        {
            "key": "allergen_labelling",
            "instrument": "화장품 사용할 때의 주의사항 및 알레르기 유발성분 표시에 관한 규정",
            "issuer": "식품의약품안전처",
            "provisions": {"알레르기 유발성분": "표시 의무(사용 금지 아님)"},
            "current_notice": CURRENT_NOTICES["allergen_labelling"],
            "table_edition": None,
            "table_is_current": None,   # the table does not record which edition its allergen rows follow
            "source_urls": {},
        },
    ]


def flag_basis(kind: str, table_edition: str | None, source_urls: dict | None) -> dict:
    """`legal_basis` for one flagged ingredient."""
    urls = source_urls or {}
    if kind == "prohibited":
        return {"instrument": "화장품 안전기준 등에 관한 규정", "provision": "별표 1",
                "parent_act": "화장품법 제8조제1항", "effect": "prohibited",
                "table_edition": table_edition, "url": urls.get("rule_page")}
    if kind == "restricted":
        return {"instrument": "화장품 안전기준 등에 관한 규정", "provision": "별표 2",
                "parent_act": "화장품법 제8조제2항", "effect": "restricted",
                "table_edition": table_edition, "url": urls.get("rule_page")}
    if kind == "allergen":
        return {"instrument": "화장품 사용할 때의 주의사항 및 알레르기 유발성분 표시에 관한 규정",
                "provision": "알레르기 유발성분", "effect": "labelling_required",
                "note": "Name must be declared on the label above the rule's concentration "
                        "thresholds; this is not a use ban.",
                "current_notice": CURRENT_NOTICES["allergen_labelling"]["notice"],
                "url": CURRENT_NOTICES["allergen_labelling"]["url"]}
    raise ValueError(f"unknown flag kind {kind!r}")


def mfds_source_errors(rows: list[dict], table_edition: str | None) -> list[dict]:
    """Warnings that make a 'nothing flagged' verdict less safe than it looks."""
    errors: list[dict] = []
    src = "mfds_rule_table"

    if not _notice_is_current(table_edition, "cosmetic_safety_standard"):
        cur = CURRENT_NOTICES["cosmetic_safety_standard"]
        errors.append(source_error(
            src, "rule_table_superseded",
            f"The bundled rule table follows '{table_edition}', but MFDS lists "
            f"고시 {cur['notice']} ({cur['date']}) as the current full text. Annex rows may "
            f"differ; confirm against the official text before relying on a clean result.",
            severity="warning", current_notice=cur["notice"], current_notice_url=cur["url"]))

    cov = _annex_name_coverage()
    total, english = cov["prohibited"]["total"], cov["prohibited"]["english"]
    if english < total:
        # Only a clean verdict is worth weakening: a product already flagged prohibited or
        # restricted needs no reminder that the annex is only partly covered in English.
        affected = [i for i, r in enumerate(rows)
                    if r.get("verdict") == "no_restriction_found"
                    and any(_LATIN.search(x or "") for x in r.get("unmatched_ingredients", []))]
        if affected:
            if english == 0:
                errors.append(source_error(
                    src, "english_names_unavailable_annex1",
                    "Annex 1 (prohibited) is matched by Korean ingredient name only: it carries no "
                    "English INCI names in this table, so an English-only list can never return "
                    "'prohibited'. Send Korean names (or both) for a complete Annex 1 screen.",
                    severity="warning", affected_results=affected,
                    annex1_entries=total, annex1_english_names=0))
            else:
                pct = round(100 * english / total, 1)
                errors.append(source_error(
                    src, "english_names_partial_annex1",
                    f"Annex 1 (prohibited) carries an English name for {english} of its "
                    f"{total} entries ({pct}%). The rest are drug substances and botanical "
                    f"categories with no INCI name, so an unmatched English ingredient may "
                    f"still be on Annex 1: send the Korean full-ingredient list (전성분) "
                    f"as well for a complete screen.",
                    severity="warning", affected_results=affected,
                    annex1_entries=total, annex1_english_names=english))

    return errors
