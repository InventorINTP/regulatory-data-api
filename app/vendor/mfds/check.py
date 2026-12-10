#!/usr/bin/env python3
"""MFDS Cosmetics Compliance Check (Apify Actor) — entry point.

Runs on Apify (apify SDK present) or standalone:
    python src/main.py --input input.json --output output.json [--meta meta.json]

Input (see .actor/input_schema.json): one English/Korean INCI list, or many products.
Output: one dataset row per product with the MFDS verdict, the matching annex
entries (limit, section, CAS, regulatory reference) and the ingredients that no
annex row covers.

No network access, no API key, no scraping: the regulation table is bundled.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

pass  # vendored: no sys.path juggling

from .inci import parse_inci
from .core import MfdsIndex

MAX_PRODUCTS = 1000
INCI_KEYS = ("inci", "ingredients", "ingredients_inci", "inciText", "inci_text", "ingredient_list")
UNMATCHED_CAP = 200


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _collect_products(inp: dict) -> list[dict]:
    """Normalise every accepted input shape into [{name, brand, url, inci:[...]}]."""
    raw = inp.get("products")
    if isinstance(raw, str):
        raw = json.loads(raw) if raw.strip() else []
    products: list[dict] = []
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        value = next((item[k] for k in INCI_KEYS if item.get(k)), None)
        products.append(
            {
                "product_name": item.get("name") or item.get("product_name") or item.get("title"),
                "brand": item.get("brand"),
                "url": item.get("url"),
                "reference_id": item.get("id") or item.get("reference_id") or item.get("sku"),
                "ingredients": parse_inci(value),
            }
        )

    single = parse_inci(inp.get("ingredients")) + parse_inci(inp.get("inciText"))
    if single:
        products.append(
            {
                "product_name": inp.get("productName") or None,
                "brand": None,
                "url": None,
                "reference_id": None,
                "ingredients": parse_inci(single),
            }
        )
    return [p for p in products if p["ingredients"]][:MAX_PRODUCTS]


def build_rows(inp: dict) -> tuple[list[dict], dict]:
    index = MfdsIndex(path=inp.get("tablePath") or None)
    echo = inp.get("includeIngredientList", True)
    products = _collect_products(inp)
    if not products:
        raise ValueError("No ingredients found. Provide `ingredients`, `inciText` or `products`.")

    checked_at = _now_iso()
    rows: list[dict] = []
    for product in products:
        flags = index.classify(product["ingredients"])
        count = len(product["ingredients"])
        unmatched = flags["unmatched"]
        row = {
            "product_name": product["product_name"],
            "brand": product["brand"],
            "url": product["url"],
            "reference_id": product["reference_id"],
            "verdict": index.verdict(flags, count),
            "ingredients_count": count,
            "matched_count": count - len(unmatched),
            "coverage_pct": round(100 * (count - len(unmatched)) / count, 1) if count else 0.0,
            "prohibited_count": len(flags["prohibited"]),
            "restricted_count": len(flags["restricted"]),
            "allergen_count": len(flags["allergens"]),
            "prohibited_ingredients": flags["prohibited"],
            "restricted_ingredients": flags["restricted"],
            "fragrance_allergens": flags["allergens"],
            "by_section": index.by_section(flags),
            "unmatched_count": len(unmatched),
            "unmatched_ingredients": unmatched[:UNMATCHED_CAP],
            "regulation_reference": index.meta["regulatory_source"],
            "checked_at": checked_at,
        }
        if echo:
            row["ingredient_list"] = product["ingredients"]
        rows.append(row)

    meta = {
        "products_checked": len(rows),
        "verdict_counts": _count_verdicts(rows),
        "checked_at": checked_at,
        "regulation_reference": index.meta["regulatory_source"],
        "table_coverage": index.meta["coverage"],
        "licence": index.meta["licence"],
        "source_urls": index.meta["source_urls"],
        "limits_note": (
            "limit 은 '한국에서 이 성분을 이 농도까지만 쓸 수 있다'는 규정값입니다. "
            "제품의 실제 배합 농도는 공개되지 않으므로 초과 여부는 판정하지 않습니다."
        ),
        "matching_note": (
            "정규화 후 정확히 일치하는 항목만 플래그합니다(부분·유사 매칭 없음). "
            "별표에 영문 INCI가 없어 매칭되지 않은 성분은 unmatched_ingredients에 남습니다."
        ),
    }
    return rows, meta


def _count_verdicts(rows: list[dict]) -> dict[str, int]:
    out: dict[str, int] = {}
    for row in rows:
        out[row["verdict"]] = out.get(row["verdict"], 0) + 1
    return out


async def _run_actor() -> None:
    from apify import Actor  # type: ignore

    async with Actor:
        inp = dict(await Actor.get_input() or {})
        rows, meta = build_rows(inp)
        for row in rows:
            await Actor.push_data(row)
        await Actor.set_value("RUN_META", meta)
        await Actor.set_value("CHECK_SUMMARY", {k: meta[k] for k in ("products_checked", "verdict_counts")})
        for event in ["apify-actor-start"] + ["product-checked"] * len(rows):
            try:
                await Actor.charge(event)
            except TypeError:
                try:
                    await Actor.charge(event_name=event)
                except Exception:  # noqa: BLE001 - pricing is configured on the platform
                    break
            except Exception:  # noqa: BLE001
                break
        Actor.log.info(f"checked {len(rows)} product(s): {meta['verdict_counts']}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input")
    ap.add_argument("--output")
    ap.add_argument("--meta")
    args = ap.parse_args()

    if args.input is None:
        try:
            import asyncio

            asyncio.run(_run_actor())
            return
        except SystemExit:
            raise
        except Exception as exc:  # noqa: BLE001 - no Actor context: fall through to CLI
            print(f"[warn] Actor context unavailable ({type(exc).__name__}); reading no input", file=sys.stderr)

    inp = json.loads(Path(args.input).read_text(encoding="utf-8")) if args.input else {}
    try:
        rows, meta = build_rows(inp)
    except ValueError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        raise SystemExit(2) from exc
    payload = json.dumps(rows, ensure_ascii=False, indent=2)
    if args.output:
        Path(args.output).write_text(payload, encoding="utf-8")
    else:
        print(payload)
    if args.meta:
        Path(args.meta).write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[done] products={len(rows)} verdicts={meta['verdict_counts']}", file=sys.stderr)


if __name__ == "__main__":
    main()
