"""FastAPI application: three actor tools, API-key auth, OpenAPI, MCP.

    uvicorn app.main:app --reload
    curl -H "X-API-Key: $KEY" localhost:8000/v1/mfds/compliance-check -d '{...}'

The app factory takes its settings and the two outbound HTTP transports as
arguments so the whole surface can be tested offline.
"""
from __future__ import annotations

import json
import time
import uuid
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .auth import require_api_key
from .config import ConfigError, Settings
from .mcp import SessionManager, router as mcp_router
from .schemas import Envelope, ErrorEnvelope, FdaRequest, KrEnforcementRequest, KrRecallsRequest, KrTestFailuresRequest, MfdsRequest, SecRequest
from .services import ApiError, Ctx
from .tools import TOOLS, TOOLS_BY_NAME

DESCRIPTION = """
Public-data tools for regulatory and market intelligence, wrapped so an agent or a
script can call them without writing a scraper.

* `POST /v1/mfds/compliance-check` — Korea MFDS cosmetic ingredient screening (offline, deterministic)
* `POST /v1/fda/aesthetic-radar` — openFDA 510(k) / PMA / MAUDE / recalls for aesthetic devices
* `POST /v1/sec/edgar` — SEC EDGAR Form D, company filings and XBRL metrics
* `POST /v1/kr/food/recalls` — Korea MFDS food recalls and sales suspensions (live, keyless)
* `POST /v1/kr/food/test-failures` — Korea MFDS domestic inspection failures (live, keyless)
* `POST /v1/kr/food/enforcement` — Korea MFDS administrative measures on food businesses (live, keyless)
* `POST /mcp` — the same tools over MCP (JSON-RPC 2.0)

**Auth**: every data endpoint needs `X-API-Key: <key>` (or `Authorization: Bearer <key>`).
`/healthz`, `/` and `/openapi.json` are open so a gateway can probe the service.

**Limits**: `MAX_MFDS_PRODUCTS`, `MAX_FDA_ITEMS`, `MAX_SEC_ITEMS` cap one request so it stays
inside a predictable upstream budget. Responses carry `meta.units` for usage-based billing.
"""

TAGS_META = [
    {"name": "meta", "description": "Health, tool catalogue, rule-table information"},
    {"name": "mfds", "description": "Korea MFDS cosmetic ingredient compliance (offline)"},
    {"name": "fda", "description": "openFDA aesthetic device radar (live)"},
    {"name": "sec", "description": "SEC EDGAR Form D / filings / XBRL (live)"},
    {"name": "kr", "description": "Korea MFDS food safety enforcement data (live, keyless)"},
    {"name": "mcp", "description": "MCP JSON-RPC + SSE transport"},
]


def _error(status: int, code: str, message: str, request_id: str | None) -> JSONResponse:
    body = ErrorEnvelope(ok=False, error={"code": code, "message": message, "request_id": request_id})
    return JSONResponse(body.model_dump(), status_code=status)


def create_app(settings: Settings | None = None, *,
               openfda_transport=None, sec_transport=None, kr_food_transport=None) -> FastAPI:
    settings = settings or Settings.from_env()
    servers = [{"url": settings.public_base_url}] if settings.public_base_url else None
    app = FastAPI(
        title="Regulatory Data API",
        version=settings.version,
        description=DESCRIPTION,
        summary="Korea MFDS ingredient checks and food-safety enforcement, FDA aesthetic-device radar and SEC Form D, as an API.",
        openapi_tags=TAGS_META,
        servers=servers,
        contact={"name": "Regulatory Data API"},
        license_info={"name": "Commercial API - data sources are public (MFDS, openFDA, SEC)"},
    )
    app.state.settings = settings
    app.state.ctx = Ctx(settings=settings, openfda_transport=openfda_transport,
                        sec_transport=sec_transport, kr_food_transport=kr_food_transport)
    app.state.sessions = SessionManager()

    # ------------------------------------------------------------------ plumbing
    @app.middleware("http")
    async def _request_context(request: Request, call_next):
        request_id = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
        request.state.request_id = request_id
        started = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-Id"] = request_id
        response.headers["X-Response-Time-Ms"] = f"{(time.perf_counter() - started) * 1000:.1f}"
        return response

    @app.exception_handler(ApiError)
    async def _api_error(request: Request, exc: ApiError):
        return _error(exc.status, exc.code, exc.message, getattr(request.state, "request_id", None))

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException):
        codes = {401: "unauthorized", 403: "forbidden", 404: "not_found", 429: "rate_limited",
                 503: "not_configured"}
        return _error(exc.status_code, codes.get(exc.status_code, "http_error"),
                      str(exc.detail), getattr(request.state, "request_id", None))

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError):
        detail = "; ".join(
            f"{'.'.join(str(p) for p in err['loc'][1:]) or 'body'}: {err['msg']}" for err in exc.errors())
        return _error(422, "invalid_request", detail, getattr(request.state, "request_id", None))

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception):  # noqa: BLE001
        return _error(500, "internal_error", f"Unexpected error ({type(exc).__name__})",
                      getattr(request.state, "request_id", None))

    async def run_tool(name: str, payload, request: Request) -> dict:
        spec = TOOLS_BY_NAME[name]
        started = time.perf_counter()
        data, units = await spec.handler(payload, request.app.state.ctx)
        return {
            "ok": True,
            "tool": name,
            "data": data,
            "meta": {
                "request_id": request.state.request_id,
                "elapsed_ms": round((time.perf_counter() - started) * 1000, 1),
                "units": units,
                "units_label": spec.units_label,
                "tool": name,
                "version": settings.version,
            },
        }

    # ------------------------------------------------------------------ open routes
    @app.get("/", tags=["meta"], summary="Service card")
    async def root():
        return {
            "service": "Regulatory Data API",
            "version": settings.version,
            "docs": "/docs",
            "openapi": "/openapi.json",
            "auth": "X-API-Key header (or Authorization: Bearer)",
            "tools": [{"name": t.name, "path": t.path, "units": t.units_label} for t in TOOLS],
            "mcp": {"post": "/mcp", "sse": "GET /mcp", "messages": "POST /mcp/messages?session_id=..."},
        }

    @app.get("/healthz", tags=["meta"], summary="Liveness / readiness")
    async def healthz():
        return {
            "status": "ok",
            "version": settings.version,
            "env": settings.env,
            "auth_required": settings.auth_required,
            "mfds_table": bool((Path(__file__).resolve().parent / "vendor" / "mfds" / "data"
                                / "mfds_master.json").exists()),
            "openfda_key": bool(settings.openfda_api_key),
            "caps": {"mfds_products": settings.max_mfds_products,
                     "fda_items": settings.max_fda_items,
                     "sec_items": settings.max_sec_items,
                     "kr_items": getattr(settings, "max_kr_items", 200)},
        }

    @app.get("/.well-known/mcp/server-card.json", tags=["meta"],
             summary="Static MCP server card (metadata without a scan)")
    async def mcp_server_card():
        from .tools import input_schema
        return {
            "serverInfo": {"name": "regulatory-data-api", "version": settings.version},
            "description": ("Korea MFDS cosmetic ingredient screening and food-safety enforcement "
                            "(recalls, inspection failures, administrative measures), openFDA "
                            "aesthetic-device radar (510(k)/PMA/MAUDE/recalls) and SEC EDGAR Form D "
                            "— as MCP tools."),
            "authentication": {"required": True, "schemes": ["apiKey"],
                               "headers": ["X-API-Key", "Authorization: Bearer"]},
            "tools": [{"name": t.name, "title": t.title, "description": t.description,
                       "inputSchema": input_schema(t)} for t in TOOLS],
            "resources": [],
            "prompts": [],
        }

    @app.get("/v1/actors", tags=["meta"], summary="Tool catalogue with JSON Schemas",
             dependencies=[Depends(require_api_key)])
    async def list_actors():
        from .tools import input_schema
        return {"tools": [{"name": t.name, "title": t.title, "path": t.path,
                           "description": t.description, "units": t.units_label,
                           "input_schema": input_schema(t)} for t in TOOLS]}

    @app.get("/v1/meta/mfds-table", tags=["meta"], summary="Rule table provenance and coverage",
             dependencies=[Depends(require_api_key)])
    async def mfds_table_info():
        from .vendor.mfds.core import MfdsIndex
        index = MfdsIndex()
        return {"ok": True, "data": index.meta}

    # ------------------------------------------------------------------ tools
    @app.post(TOOLS_BY_NAME["mfds.compliance_check"].path, tags=["mfds"],
              summary="Screen ingredient lists against MFDS Annex 1 & 2",
              response_model=Envelope, dependencies=[Depends(require_api_key)])
    async def mfds_compliance_check(payload: MfdsRequest, request: Request):
        return await run_tool("mfds.compliance_check", payload, request)

    @app.post(TOOLS_BY_NAME["fda.aesthetic_radar"].path, tags=["fda"],
              summary="Aesthetic device clearances, MAUDE events and recalls",
              response_model=Envelope, dependencies=[Depends(require_api_key)])
    async def fda_aesthetic_radar(payload: FdaRequest, request: Request):
        return await run_tool("fda.aesthetic_radar", payload, request)

    @app.post(TOOLS_BY_NAME["sec.edgar"].path, tags=["sec"],
              summary="Form D deals, company filings and XBRL metrics",
              response_model=Envelope, dependencies=[Depends(require_api_key)])
    async def sec_edgar(payload: SecRequest, request: Request):
        return await run_tool("sec.edgar", payload, request)

    @app.post(TOOLS_BY_NAME["kr.food_recalls"].path, tags=["kr"],
              summary="Korea food recalls and sales suspensions (MFDS)",
              response_model=Envelope, dependencies=[Depends(require_api_key)])
    async def kr_food_recalls(payload: KrRecallsRequest, request: Request):
        return await run_tool("kr.food_recalls", payload, request)

    @app.post(TOOLS_BY_NAME["kr.food_test_failures"].path, tags=["kr"],
              summary="Korea domestic food inspection failures (MFDS)",
              response_model=Envelope, dependencies=[Depends(require_api_key)])
    async def kr_food_test_failures(payload: KrTestFailuresRequest, request: Request):
        return await run_tool("kr.food_test_failures", payload, request)

    @app.post(TOOLS_BY_NAME["kr.food_enforcement"].path, tags=["kr"],
              summary="Korea food business administrative measures (MFDS)",
              response_model=Envelope, dependencies=[Depends(require_api_key)])
    async def kr_food_enforcement(payload: KrEnforcementRequest, request: Request):
        return await run_tool("kr.food_enforcement", payload, request)

    app.include_router(mcp_router)
    return app


def _misconfigured_app(reason: str) -> FastAPI:
    """Serving something is better than a boot loop: every route fails closed with the reason."""
    broken = FastAPI(title="Regulatory Data API (misconfigured)", version="0")

    @broken.get("/healthz")
    async def _healthz():
        return JSONResponse({"status": "misconfigured", "reason": reason}, status_code=503)

    @broken.api_route("/{path:path}", methods=["GET", "POST"])
    async def _refuse(path: str):
        return JSONResponse({"ok": False, "error": {"code": "not_configured", "message": reason}},
                            status_code=503)

    return broken


try:
    app = create_app()
except ConfigError as _exc:  # pragma: no cover - only when the deployment is missing env vars
    app = _misconfigured_app(str(_exc))
