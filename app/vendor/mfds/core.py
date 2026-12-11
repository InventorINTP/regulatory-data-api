"""MFDS (식약처) cosmetic ingredient checker.

Bundled table: data/mfds_master.json, built from the annexes of
「화장품 안전기준 등에 관한 규정」 (식약처 고시 제2026-19호, 시행 2026-03-18):
  [별표 1] 사용할 수 없는 원료                1,077 항목
  [별표 2] 사용상의 제한이 필요한 원료          248 항목
           (보존제 59 / 자외선차단 32 / 염모제 75 / 기타 82)
  + 향료 알레르기 유발 성분 26 항목

Matching is exact after normalisation (case, punctuation, spacing, a few INCI
synonyms). No fuzzy or partial matching: a compliance flag that fires on a
similar-looking name is worse than no flag. Korean ingredient names are matched
as well, because the annex wording is Korean and domestic submissions use it.

English names: a row carries `inci_en` (the name shown in a flag) and
`inci_en_aliases` ([{name, source}]) — every English name that source data ties
to that row's CAS number (EU CosIng INCI glossary names, EU Annex II wording).
Annex 1 rows are only partly covered (see `coverage` in the table): the rest are
drug substances and botanical categories that carry no INCI name at all, so an
English-only list cannot reach them.

No API key and no network access at run time.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parent / "data" / "mfds_master.json"

# INCI spellings that appear on labels but not in the annex wording.
SYNONYMS = {
    "aqua": "water",
    "fragrance": "parfum",
    "vitamin e": "tocopherol",
}

_NOISE = re.compile(r"[^0-9a-z가-힣]+")
_KO_JOSA = re.compile(r"(으로서|로서|및그염류|및그의염류|또는그염류)$")


def _en_names(rec: dict) -> list[str]:
    """Every English name that may flag this row: the display name plus the aliases."""
    out: list[str] = []
    for name in [rec.get("inci_en")] + list(rec.get("inci_en_aliases") or []):
        if isinstance(name, dict):
            name = name.get("name")
        if name and name not in out:
            out.append(name)
    return out


def _reference(annex: str, notice: str | None = None) -> str:
    return f"MFDS 고시 {notice} {annex}" if notice else f"MFDS {annex}"


def norm(text: str) -> str:
    """Case/space/punctuation-insensitive comparison key (keeps digits, keeps Hangul)."""
    t = (text or "").lower()
    t = t.replace("&", " and ")
    t = _NOISE.sub(" ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return SYNONYMS.get(t, t)


def _ko_key(text: str) -> str:
    """Korean annex names carry parenthetical aliases and suffixes; index them all."""
    base = norm(text)
    return _KO_JOSA.sub("", base).strip() if base else base


def _ko_variants(name_ko: str, aliases: list[str]) -> list[str]:
    """'글루타랄(펜탄-1,5-디알)' -> ['글루타랄(펜탄 1 5 디알)', '글루타랄', '펜탄 1 5 디알']"""
    out: list[str] = []
    if not name_ko:
        return out
    out.append(_ko_key(name_ko))
    for inside in re.findall(r"\(([^)]+)\)", name_ko):
        out.append(_ko_key(inside))
    out.append(_ko_key(re.sub(r"\([^)]*\)", " ", name_ko)))
    for alias in aliases or []:
        out.append(_ko_key(alias))
    return [k for k in out if len(k) >= 2]


class MfdsIndex:
    def __init__(self, path: str | Path | None = None):
        path = Path(path) if path else DEFAULT_PATH
        doc = json.loads(path.read_text(encoding="utf-8"))
        self.notice = (doc.get("notice") or {}).get("number")
        self.instrument = (doc.get("notice") or {}).get("title") or "화장품 안전기준 등에 관한 규정"
        self.meta = {
            "regulatory_source": doc.get("regulatory_source"),
            "generated_at": doc.get("generated_at"),
            "coverage": doc.get("coverage", {}),
            "licence": doc.get("licence"),
            "source_urls": doc.get("source_urls", {}),
            "notice": doc.get("notice"),
        }
        self.en: dict[str, dict] = {}
        self.ko: dict[str, dict] = {}
        self._load(doc.get("prohibited", []), "prohibited")
        self._load(doc.get("restricted", []), "restricted")
        self._load(doc.get("allergens", []), "allergen")

    def _load(self, rows: list[dict], kind: str) -> None:
        for rec in rows:
            rec = dict(rec, _kind=kind, _notice=self.notice)
            # Rows with no English name must never match an English token.
            for name in _en_names(rec):
                key = norm(name)
                if len(key) >= 3:
                    self.en.setdefault(key, rec)
            for key in _ko_variants(rec.get("name_ko") or "", rec.get("aliases_ko") or []):
                self.ko.setdefault(key, rec)

    # ------------------------------------------------------------------ match
    def classify(self, ingredient_list: list[str]) -> dict:
        hits: dict[str, list[dict]] = {"prohibited": [], "restricted": [], "allergen": []}
        unmatched: list[str] = []
        for raw in ingredient_list:
            rec = self.en.get(norm(raw)) or self.ko.get(_ko_key(raw))
            if rec is None:
                unmatched.append(raw.strip())
                continue
            kind = rec["_kind"]
            if all(f["ingredient"] != raw.strip() for f in hits[kind]):
                hits[kind].append(_flag(raw, rec, kind))
        return {
            "prohibited": hits["prohibited"],
            "restricted": hits["restricted"],
            "allergens": hits["allergen"],
            "unmatched": unmatched,
        }

    @staticmethod
    def verdict(flags: dict, ingredients_count: int) -> str:
        if ingredients_count == 0:
            return "no_ingredients_provided"
        if flags["prohibited"]:
            return "prohibited"
        if flags["restricted"]:
            return "restricted"
        return "no_restriction_found"

    @staticmethod
    def by_section(flags: dict) -> dict[str, int]:
        sections: dict[str, int] = {}
        for f in flags["restricted"]:
            key = f["section"] or "기타"
            sections[key] = sections.get(key, 0) + 1
        return sections


def _flag(raw: str, rec: dict, kind: str) -> dict:
    annex = {"prohibited": "별표 1", "restricted": "별표 2", "allergen": "별표 2(향료 알레르기 성분)"}[kind]
    return {
        "ingredient": raw.strip(),
        "matched_inci": rec.get("inci_en"),
        "name_ko": rec.get("name_ko"),
        "type": kind,
        "section": rec.get("section"),
        "limit": re.sub(r"\s*\n\s*", " ", rec.get("limit") or ""),
        "note": (rec.get("note") or "")[:400],
        "cas": rec.get("cas") or [],
        "reference": _reference(annex, rec.get("_notice")),
    }
