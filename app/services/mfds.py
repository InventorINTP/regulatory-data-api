"""MFDS ingredient compliance (vendored actor core, runs offline).

No network and no API key: the regulation annexes ship inside the package, so a
call is pure CPU. A batch is capped by MAX_MFDS_PRODUCTS (default 200) to keep a
single request inside a few hundred milliseconds.
"""
from __future__ import annotations

import anyio

from ..schemas import MfdsRequest
from ..vendor.mfds.check import build_rows
from . import ApiError, Ctx

UNITS_LABEL = "products_checked"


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


async def run(payload: MfdsRequest, ctx: Ctx) -> tuple[dict, int]:
    cap = int(getattr(ctx.settings, "max_mfds_products", 200))
    if len(payload.products) > cap:
        raise ApiError(422, "too_many_products",
                       f"At most {cap} products per request; split the batch or raise MAX_MFDS_PRODUCTS.")
    raw = _actor_input(payload)
    try:
        # CPU-bound and cached table: keep it off the event loop.
        rows, meta = await anyio.to_thread.run_sync(build_rows, raw)
    except ValueError as exc:
        raise ApiError(422, "invalid_input", str(exc)) from exc
    return {"report": meta, "results": rows}, len(rows)
