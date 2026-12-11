#!/usr/bin/env python3
"""Attach English names to the bundled MFDS annex table, and stamp the notice edition.

Inputs
  app/vendor/mfds/data/mfds_master.json   the bundled 별표 1 / 별표 2 table
  tools/data/mfds_annex_en_map.json       per-row English names, joined on exact CAS

Output
  app/vendor/mfds/data/mfds_master.json   rows gain `inci_en` (display name) and
                                          `inci_en_aliases` ([{name, source}]); the file gains
                                          the current notice edition and honest coverage counts.

The mapping was built on 2026-12-11 from two sources, joined on CAS only:
  cosing_inci   EU CosIng INCI glossary names (EU Search API, GROWTH_COSING)
  eu_annex_ii   EU Regulation 1223/2009 Annex II English wording, cleaned to one substance
Nothing is transliterated from Korean: a name is attached only when the source lists that
CAS number for that name. See tools/README-mfds-data.md for the rules and the numbers.

Usage:  python tools/apply_mfds_en_names.py [--check]
        --check  exit 1 if the table already matches the mapping (for CI)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MASTER = ROOT / "app" / "vendor" / "mfds" / "data" / "mfds_master.json"
MAP = ROOT / "tools" / "data" / "mfds_annex_en_map.json"

NOTICE = {
    "number": "제2026-19호",
    "promulgated": "2026-03-18",
    "effective": "2026-03-18",
    "url": "https://www.mfds.go.kr/brd/m_211/view.do?seq=14956",
    "title": "화장품 안전기준 등에 관한 규정",
}
SOURCE_URLS = {
    "rule_page": "https://www.law.go.kr/LSW/admRulInfoR.do?admRulSeq=2100000276068&chrClsCd=010201",
    "annex1_prohibited": "https://www.law.go.kr/LSW/flDownload.do?flSeq=163026857",   # 별표 1, PDF
    "annex2_restricted": "https://www.law.go.kr/LSW/flDownload.do?flSeq=163026949",   # 별표 2, PDF
}


def apply(doc: dict, mapping: dict) -> dict:
    for kind in ("prohibited", "restricted"):
        names_by_id = mapping.get(kind, {})
        for row in doc.get(kind, []):
            names = names_by_id.get(row["id"], [])
            cur = row.get("inci_en")
            primary = cur
            if not primary:
                inci = [n for n in names if n["source"] == "cosing_inci"]
                primary = inci[0]["name"] if inci else None
            aliases = []
            seen = set()
            for name in ([primary] if primary else []) + [n["name"] for n in names]:
                key = name.lower()
                if key in seen:
                    continue
                seen.add(key)
                src = next((n["source"] for n in names if n["name"].lower() == key), "curated")
                aliases.append({"name": name, "source": src})
            row["inci_en"] = primary
            row["inci_en_aliases"] = aliases

    cov = mapping["_meta"]["coverage"]
    doc["notice"] = NOTICE
    doc["regulatory_source"] = (
        f"{NOTICE['title']} (식약처 고시 {NOTICE['number']}, 시행 {NOTICE['effective']})")
    doc["source_urls"] = SOURCE_URLS
    doc["coverage"] = {
        "prohibited_annex1": len(doc.get("prohibited", [])),
        "restricted_annex2": len(doc.get("restricted", [])),
        "allergens": len(doc.get("allergens", [])),
        "annex1_with_english_name": cov["prohibited"]["with_any_english"],
        "annex1_with_inci_name": cov["prohibited"]["with_inci"],
        "annex2_with_english_name": cov["restricted"]["with_any_english"],
        "annex2_with_inci_name": cov["restricted"]["with_inci"],
        "english_names_note": (
            "영문명은 CAS 번호가 일치하는 경우에만 붙였습니다(EU CosIng INCI 사전명, EU 1223/2009 별표 II "
            "영문 원문). 한글명을 영문으로 옮겨 적은 값은 없습니다. 별표 1의 나머지 항목은 의약품 성분·"
            "식물 추출물 분류처럼 INCI 표시명 자체가 없는 원료입니다."
        ),
        "edition_check": (
            "표의 별표 1·2 항목(CAS 집합)을 식약처 고시 제2026-19호 원문(PDF)과 대조해 동일함을 "
            "확인했습니다(2026-12-11). verification/mfds-2026-19-annex-check.md 참고."
        ),
    }
    doc["generated_at"] = "2026-12-11T21:30:00+09:00"
    return doc


def main() -> int:
    doc = json.loads(MASTER.read_text(encoding="utf-8"))
    mapping = json.loads(MAP.read_text(encoding="utf-8"))
    before = json.dumps(doc, ensure_ascii=False, sort_keys=True)
    doc = apply(doc, mapping)
    after = json.dumps(doc, ensure_ascii=False, sort_keys=True)
    if "--check" in sys.argv:
        if before != after:
            print("table is out of date with tools/data/mfds_annex_en_map.json")
            return 1
        print("table matches the mapping")
        return 0
    MASTER.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"updated {MASTER.relative_to(ROOT)}: "
          f"{doc['coverage']['annex1_with_english_name']}/{doc['coverage']['prohibited_annex1']} annex-1 rows "
          f"with an English name, {doc['coverage']['annex2_with_english_name']}/"
          f"{doc['coverage']['restricted_annex2']} annex-2 rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
