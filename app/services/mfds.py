"""MFDS ingredient compliance (vendored actor core, runs offline).

No network and no API key: the regulation annexes ship inside the package, so a
call is pure CPU. A batch is capped by MAX_MFDS_PRODUCTS (default 200) to keep a
single request inside a few hundred milliseconds.

The vendored core is left untouched (``tools/vendor_actors.py`` overwrites it); the
provenance fields are added here:

* every flagged ingredient carries ``legal_basis``
* ``data.legal_basis`` lists the instruments the request was screened against, even
  when nothing was flagged
* ``data.sourceErrors`` says when a clean result is less trustworthy than it looks
  (see ``app/provenance.py``)
"""
from __future__ import annotations

import json

import anyio

from ..provenance import flag_basis, mfds_instruments, mfds_source_errors
from ..schemas import MfdsRequest
from ..vendor.mfds.check import build_rows
from . import ApiError, Ctx

UNITS_LABEL = "products_checked"

_FLAG_LISTS = (("prohibited_ingredients", "prohibited"),
               ("restricted_ingredients", "restricted"),
               ("fragrance_allergens", "allergen"))

# The vendored allergen flag cites Annex 2 of the safety-standard notice, but allergen
# declaration comes from the labelling notice, so the cited reference is corrected here.
_ALLERGEN_REFERENCE = "화장품 사용할 때의 주의사항 및 알레르기 유발성분 표시에 관한 규정 (표시 의무)"


def _actor_input(payload: MfdsRequest) -> dict:
    products = []
    for item in payload.products:
        row = {k: v for k, v in item.model_dump().items() if v not in (None, "", [])}
        if row:
            products.append(row)
    raw: dict = {"includeIngredientList": payload.includeIngredientList}
    if products:
        raw["products"] = products
    if payload.inciText:
        raw["inciText"] = payload.inciText
    if payload.ingredients:
        raw["ingredients"] = payload.ingredients
    if payload.productName:
        raw["productName"] = payload.productName
    return raw


def _annotate(rows: list[dict], meta: dict) -> dict:
    edition = meta.get("regulation_reference")
    urls = meta.get("source_urls") or {}
    for row in rows:
        for list_key, kind in _FLAG_LISTS:
            for flag in row.get(list_key, []):
                flag["legal_basis"] = flag_basis(kind, edition, urls)
                if kind == "allergen":
                    flag["reference"] = _ALLERGEN_REFERENCE
    return {
        "report": meta,
        "results": rows,
        "legal_basis": mfds_instruments(edition, urls),
        "sourceErrors": mfds_source_errors(rows, edition),
    }


async def run(payload: MfdsRequest, ctx: Ctx) -> tuple[dict, int]:
    cap = int(getattr(ctx.settings, "max_mfds_products", 200))
    if len(payload.products) > cap:
        raise ApiError(422, "too_many_products",
                       f"At most {cap} products per request; split the batch or raise MAX_MFDS_PRODUCTS.")
    raw = _actor_input(payload)
    try:
        # CPU-bound and cached table: keep it off the event loop.
        rows, meta = await anyio.to_thread.run_sync(build_rows, raw)
    except json.JSONDecodeError as exc:   # must precede ValueError, which it subclasses
        raise ApiError(503, "rule_table_unavailable",
                       "The bundled MFDS rule table could not be parsed; this is a service "
                       "fault, not a verdict. Retry later.") from exc
    except OSError as exc:
        raise ApiError(503, "rule_table_unavailable",
                       "The bundled MFDS rule table could not be read; this is a service "
                       "fault, not a verdict. Retry later.") from exc
    except ValueError as exc:
        raise ApiError(422, "invalid_input", str(exc)) from exc
    return _annotate(rows, meta), len(rows)
