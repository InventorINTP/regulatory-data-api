"""Tool registry shared by the REST routes and the MCP server.

One definition per actor keeps `/docs`, `/v1/actors` and `tools/list` from drifting:
the JSON Schema MCP hands a model is generated from the same pydantic model the
HTTP endpoint validates against.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Awaitable, Callable, Type

from pydantic import BaseModel

from .schemas import FdaRequest, KrEnforcementRequest, KrRecallsRequest, KrTestFailuresRequest, MfdsRequest, SecRequest
from .services import Ctx
from .services import fda as fda_service
from .services import kr_food as kr_food_service
from .services import mfds as mfds_service
from .services import sec as sec_service

Handler = Callable[[BaseModel, Ctx], Awaitable[tuple[dict, int]]]


@dataclass(frozen=True)
class ToolSpec:
    name: str
    title: str
    path: str
    description: str
    model: Type[BaseModel]
    handler: Handler
    units_label: str


TOOLS: tuple[ToolSpec, ...] = (
    ToolSpec(
        name="mfds.compliance_check",
        title="Korea MFDS cosmetic ingredient compliance",
        path="/v1/mfds/compliance-check",
        description=(
            "Screen cosmetic INCI lists (or Korean ingredient names) against the annexes of Korea's "
            "화장품 안전기준 등에 관한 규정 (MFDS Notice 2026-19). Returns a verdict per product, every "
            "Annex 1 (prohibited) and Annex 2 (restricted, with limit %) hit, the 26 fragrance "
            "allergens, and a coverage figure so a low match rate is not mistaken for a pass. "
            "Korean and English ingredient names both match (English names are tied to each annex row "
            "by CAS number; Annex 1 coverage is partial and the response says so). "
            "Every flag carries `legal_basis` (instrument, annex, parent article); `sourceErrors` "
            "says when a clean result is less trustworthy than it looks (e.g. an unmatched English "
            "name, or the table trailing the current notice). "
            "Offline rule table: no API key, no network, deterministic."
        ),
        model=MfdsRequest,
        handler=mfds_service.run,
        units_label=mfds_service.UNITS_LABEL,
    ),
    ToolSpec(
        name="fda.aesthetic_radar",
        title="FDA aesthetic device radar (510k / PMA / MAUDE / recalls)",
        path="/v1/fda/aesthetic-radar",
        description=(
            "Collects openFDA device data for aesthetic devices over a date window and returns one "
            "ranked list with a risk_or_catalyst_signal per row: new 510(k)/PMA clearances, MAUDE "
            "adverse-event aggregates or individual reports, and active recalls. Counts are reports, "
            "not incidence; not medical or investment advice."
        ),
        model=FdaRequest,
        handler=fda_service.run,
        units_label=fda_service.UNITS_LABEL,
    ),
    ToolSpec(
        name="sec.edgar",
        title="SEC EDGAR Form D / filings / XBRL",
        path="/v1/sec/edgar",
        description=(
            "Turns SEC EDGAR into flat rows: Form D private placements (offering, sold, investors, "
            "executives), company filings, or latest annual XBRL financials. Keyless public data; "
            "the service sends the required contact User-Agent."
        ),
        model=SecRequest,
        handler=sec_service.run,
        units_label=sec_service.UNITS_LABEL,
    ),
    ToolSpec(
        name="kr.food_recalls",
        title="Korea food recalls and sales suspensions (MFDS)",
        path="/v1/kr/food/recalls",
        description=(
            "Korea's live recall and sales-suspension list for food, health-functional food and "
            "food additives, straight from the MFDS 식품안전나라 portal: product, company, food type, "
            "barcode, recall reason and grade, recall method, shelf life, and the order/publication "
            "dates. Search by product, company, reason or food type, page through it, or ask for "
            "everything since a date. Keyless public data — values stay in Korean, field names are English."
        ),
        model=KrRecallsRequest,
        handler=kr_food_service.run_recalls,
        units_label=kr_food_service.UNITS_LABEL,
    ),
    ToolSpec(
        name="kr.food_test_failures",
        title="Korea domestic food inspection failures (MFDS)",
        path="/v1/kr/food/test-failures",
        description=(
            "Domestic inspection failures (검사부적합) published by MFDS: product, company, food type, "
            "test category and item (pesticide residue, heavy metals, additives…), the standard it "
            "broke, the measured result, the institution that tested it, and the published date. "
            "Search by company, address, product, institution, test item or food type."
        ),
        model=KrTestFailuresRequest,
        handler=kr_food_service.run_test_failures,
        units_label=kr_food_service.UNITS_LABEL,
    ),
    ToolSpec(
        name="kr.food_enforcement",
        title="Korea food business administrative measures (MFDS)",
        path="/v1/kr/food/enforcement",
        description=(
            "Administrative measures (행정처분) against Korean food businesses: company, representative, "
            "the measure (business suspension, item manufacturing suspension, …), the date, the law "
            "broken and the violation text. Useful for supplier due diligence on a Korean manufacturer "
            "or seller."
        ),
        model=KrEnforcementRequest,
        handler=kr_food_service.run_enforcement,
        units_label=kr_food_service.UNITS_LABEL,
    ),
)

TOOLS_BY_NAME = {tool.name: tool for tool in TOOLS}


def input_schema(tool: ToolSpec) -> dict:
    """JSON Schema for MCP `tools/list` (pydantic v2)."""
    schema = tool.model.model_json_schema()
    schema.setdefault("title", tool.title)
    return schema
