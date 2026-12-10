"""Request models.

Field names mirror the Apify Actor inputs on purpose: a buyer who already runs the
actors can move over without translating their payload, and the MCP `inputSchema`
that these models generate is the same schema shown in /docs.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Limit = Field(default=None, description="Max items to return (server cap applies).")


class ProductIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, description="Product name as you want it in the report")
    brand: str | None = None
    url: str | None = None
    id: str | None = Field(default=None, description="Your own reference / SKU")
    inci: str | list[str] | None = Field(
        default=None,
        description="Ingredient list: one comma/newline separated string, or an array of names "
                    "(Korean ingredient names are also accepted)",
    )
    ingredients: str | list[str] | None = None


class MfdsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    products: list[ProductIn] = Field(default_factory=list, description="Batch of products to screen")
    inciText: str | None = Field(default=None, description="Single product: whole INCI text")
    ingredients: str | list[str] | None = Field(default=None, description="Single product: ingredient list")
    productName: str | None = Field(default=None, description="Single product: name for the row")
    includeIngredientList: bool = Field(
        default=True, description="Echo the normalised ingredient list into each result row")


class FdaRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Literal["aesthetic_radar", "maude_adverse_events", "new_510k_clearances", "device_recalls"] = Field(
        default="aesthetic_radar", description="aesthetic_radar merges clearances, MAUDE and recalls")
    aestheticPresets: list[str] = Field(
        default_factory=list,
        description="dermal_fillers, skin_boosters_injectors, laser_devices, rf_devices, "
                    "hifu_ultrasound, body_contouring, hair_removal, general_plastic_surgery_all")
    keywords: list[str] = Field(default_factory=list, description="Device-name keywords, one watch each")
    productCodes: list[str] = Field(default_factory=list, description="FDA product codes, e.g. GEX, LMH")
    manufacturers: list[str] = Field(default_factory=list, description="Applicant / manufacturer names")
    advisoryCommittees: list[str] = Field(default_factory=list, description="Panel codes, e.g. SU")
    daysBack: int | None = Field(default=None, ge=1, le=3650)
    startDate: str | None = Field(default=None, description="YYYY-MM-DD")
    endDate: str | None = Field(default=None, description="YYYY-MM-DD")
    maxItems: int | None = Field(default=None, ge=1, le=1000)
    includePma: bool | None = None
    maudeOutput: Literal["aggregated", "events"] | None = Field(
        default=None, description="aggregated = one row per watch/brand, events = one row per report")
    maudeGroupBy: Literal["query", "brand", "manufacturer", "product_code"] | None = None
    maxGroups: int | None = Field(default=None, ge=1, le=50)
    includeNarratives: bool | None = None
    onlySignals: bool | None = Field(default=None, description="Drop rows whose signal is NORMAL")


class SecRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Literal["form_d_deals", "company_filings", "xbrl_financials"] = Field(
        default="form_d_deals", description="Form D private placements, company filings, or XBRL metrics")
    query: str | None = Field(default=None, description="Keyword, industry or company name")
    cikOrTicker: str | None = Field(default=None, description="e.g. 320193 or AAPL")
    forms: list[str] | str = Field(default_factory=lambda: ["D", "D/A"], description="EDGAR form types")
    sinceDate: str | None = Field(default=None, description="YYYY-MM-DD (default: last 7 days)")
    maxItems: int | None = Field(default=None, ge=1, le=2000)
    enrichXbrl: bool = Field(default=False, description="Also fetch submissions + XBRL per CIK")


class Meta(BaseModel):
    request_id: str
    elapsed_ms: float
    units: int
    units_label: str
    tool: str
    version: str


class Envelope(BaseModel):
    ok: bool = True
    tool: str
    data: dict
    meta: Meta


class ErrorBody(BaseModel):
    code: str
    message: str
    request_id: str | None = None


class ErrorEnvelope(BaseModel):
    ok: bool = False
    error: ErrorBody
