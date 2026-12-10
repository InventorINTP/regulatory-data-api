"""MCP server: JSON-RPC 2.0 over Streamable HTTP, plus the legacy SSE transport.

Why hand-rolled instead of the `mcp` SDK: the wrapper must stay a single small
process with no extra runtime, and the transport surface a remote client needs is
three methods. The SDK (when a buyer's client uses it) speaks exactly this.

Transports
    POST /mcp              JSON-RPC request/notification, JSON response  (Streamable HTTP)
    GET  /mcp              server-sent events; first event carries the message endpoint
    POST /mcp/messages     JSON-RPC request for an SSE session; answered on the stream

Auth is the same API key as the REST routes: `X-API-Key`, `Authorization: Bearer`,
or `?api_key=` for clients that cannot set headers.
"""
from __future__ import annotations

import asyncio
import json
import uuid
from dataclasses import dataclass, field

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import ValidationError

from .auth import api_key_header, bearer, require_api_key
from .services import ApiError
from .tools import TOOLS, TOOLS_BY_NAME, input_schema

router = APIRouter(tags=["mcp"])

PROTOCOL_VERSION = "2025-06-18"
SUPPORTED_VERSIONS = {"2025-06-18", "2025-03-26", "2024-11-05"}
MAX_SESSIONS = 200
KEEPALIVE_SECONDS = 15

# Methods that only describe the server. They stay open so a directory, an
# inspector or a client can negotiate and read the tool catalogue without a
# key — the same catalogue is already public at `/` and `/openapi.json`.
# Anything that touches data (`tools/call`) is key-gated in `mcp_post`.
PUBLIC_METHODS = {
    "initialize",
    "notifications/initialized",
    "notifications/cancelled",
    "ping",
    "tools/list",
    "resources/list",
    "prompts/list",
}

# JSON-RPC 2.0 error codes
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603


def _ok(msg_id, result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def _err(msg_id, code: int, message: str, data: dict | None = None) -> dict:
    body = {"code": code, "message": message}
    if data:
        body["data"] = data
    return {"jsonrpc": "2.0", "id": msg_id, "error": body}


def _tool_list() -> list[dict]:
    return [
        {
            "name": tool.name,
            "title": tool.title,
            "description": tool.description,
            "inputSchema": input_schema(tool),
        }
        for tool in TOOLS
    ]


async def call_tool(name: str, arguments: dict, ctx) -> dict:
    """Run one tool and shape the MCP result (text + structuredContent)."""
    spec = TOOLS_BY_NAME.get(name)
    if spec is None:
        raise ApiError(404, "unknown_tool", f"Unknown tool '{name}'. Available: {', '.join(TOOLS_BY_NAME)}")
    try:
        payload = spec.model.model_validate(arguments or {})
    except ValidationError as exc:
        raise ApiError(422, "invalid_arguments",
                       "; ".join(f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}"
                                 for err in exc.errors())) from exc
    data, units = await spec.handler(payload, ctx)
    return {
        "content": [{"type": "text", "text": json.dumps({"ok": True, "tool": name, "data": data},
                                                        ensure_ascii=False)}],
        "structuredContent": {"ok": True, "tool": name, "units": units,
                              "units_label": spec.units_label, "data": data},
        "isError": False,
    }


async def handle_message(message, ctx) -> dict | None:
    """Dispatch one JSON-RPC message. Returns None for notifications."""
    if not isinstance(message, dict):
        return _err(None, INVALID_REQUEST, "Each message must be a JSON object")
    msg_id = message.get("id")
    method = message.get("method")
    params = message.get("params") or {}
    if not isinstance(method, str):
        return _err(msg_id, INVALID_REQUEST, "Missing 'method'")
    if "id" not in message:  # notification: never answered
        return None

    if method == "initialize":
        requested = (params or {}).get("protocolVersion")
        version = requested if requested in SUPPORTED_VERSIONS else PROTOCOL_VERSION
        return _ok(msg_id, {
            "protocolVersion": version,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "regulatory-data-api", "version": ctx.settings.version},
            "instructions": (
                "Regulatory and public-data tools. Call tools/list for schemas. "
                "mfds.compliance_check is offline and deterministic; "
                "fda.aesthetic_radar and sec.edgar query public APIs and are rate limited. "
                "Counts from MAUDE/FDA are report counts, not incidence."
            ),
        })
    if method == "ping":
        return _ok(msg_id, {})
    if method == "tools/list":
        return _ok(msg_id, {"tools": _tool_list()})
    if method == "tools/call":
        name = (params or {}).get("name")
        arguments = (params or {}).get("arguments") or {}
        if not isinstance(name, str) or not isinstance(arguments, dict):
            return _err(msg_id, INVALID_PARAMS, "tools/call needs {name: string, arguments: object}")
        try:
            result = await call_tool(name, arguments, ctx)
        except ApiError as exc:
            if exc.code in {"unknown_tool", "invalid_arguments"}:
                return _err(msg_id, INVALID_PARAMS, exc.message, {"tool": name, "code": exc.code})
            return _ok(msg_id, {
                "content": [{"type": "text", "text": json.dumps(
                    {"ok": False, "tool": name, "error": {"code": exc.code, "message": exc.message}},
                    ensure_ascii=False)}],
                "isError": True,
            })
        return _ok(msg_id, result)
    if method in {"resources/list", "prompts/list", "resources/templates/list"}:
        key = method.split("/")[0]
        return _ok(msg_id, {key: []})
    return _err(msg_id, METHOD_NOT_FOUND, f"Method not found: {method}")


async def handle_payload(payload, ctx):
    """Handle a single message or a batch. Returns None when nothing must be sent."""
    if isinstance(payload, list):
        if not payload:
            return _err(None, INVALID_REQUEST, "Empty batch")
        results = [r for r in [await handle_message(m, ctx) for m in payload] if r is not None]
        return results or None
    return await handle_message(payload, ctx)


# --------------------------------------------------------------------------- sessions
@dataclass
class Session:
    id: str
    queue: asyncio.Queue = field(default_factory=asyncio.Queue)


class SessionManager:
    """SSE sessions for the legacy transport. Bounded so a public deployment cannot leak."""

    def __init__(self, limit: int = MAX_SESSIONS) -> None:
        self.limit = limit
        self._sessions: dict[str, Session] = {}

    def create(self) -> Session:
        if len(self._sessions) >= self.limit:
            oldest = next(iter(self._sessions))
            self._sessions.pop(oldest, None)
        session = Session(id=uuid.uuid4().hex)
        self._sessions[session.id] = session
        return session

    def get(self, session_id: str) -> Session | None:
        return self._sessions.get(session_id)

    def close(self, session_id: str) -> None:
        self._sessions.pop(session_id, None)

    @property
    def open_count(self) -> int:
        return len(self._sessions)


# --------------------------------------------------------------------------- routes
def _needs_key(payload) -> bool:
    """True when any message in the payload does more than describe the server."""
    messages = payload if isinstance(payload, list) else [payload]
    for message in messages:
        method = message.get("method") if isinstance(message, dict) else None
        if method not in PUBLIC_METHODS:
            return True
    return False


@router.post("/mcp")
async def mcp_post(request: Request,
                  api_key: str | None = Depends(api_key_header),
                  creds: HTTPAuthorizationCredentials | None = Depends(bearer)):
    raw = await request.body()
    if not raw:
        return JSONResponse(_err(None, INVALID_REQUEST, "Empty body"), status_code=400)
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        return JSONResponse(_err(None, PARSE_ERROR, f"Parse error: {exc.msg}"), status_code=400)
    if _needs_key(payload):
        await require_api_key(request, api_key, creds)
    try:
        result = await handle_payload(payload, request.app.state.ctx)
    except Exception as exc:  # noqa: BLE001 - never leak internals to a client
        return JSONResponse(_err(None, INTERNAL_ERROR, f"Internal error: {type(exc).__name__}"),
                            status_code=500)
    if result is None:
        return Response(status_code=202)
    return JSONResponse(result)


@router.get("/mcp")
async def mcp_sse(request: Request, _key: str = Depends(require_api_key)):
    manager: SessionManager = request.app.state.sessions
    session = manager.create()

    async def event_stream():
        try:
            endpoint = f"/mcp/messages?session_id={session.id}"
            yield f"event: endpoint\ndata: {endpoint}\n\n"
            while True:
                try:
                    message = await asyncio.wait_for(session.queue.get(), timeout=KEEPALIVE_SECONDS)
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                yield f"event: message\ndata: {json.dumps(message, ensure_ascii=False)}\n\n"
        finally:
            manager.close(session.id)

    return StreamingResponse(event_stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/mcp/messages")
async def mcp_messages(request: Request, session_id: str, _key: str = Depends(require_api_key)):
    manager: SessionManager = request.app.state.sessions
    session = manager.get(session_id)
    if session is None:
        return JSONResponse(_err(None, INVALID_REQUEST, "Unknown or expired session_id"), status_code=400)
    try:
        payload = json.loads(await request.body() or b"null")
    except json.JSONDecodeError as exc:
        return JSONResponse(_err(None, PARSE_ERROR, f"Parse error: {exc.msg}"), status_code=400)
    result = await handle_payload(payload, request.app.state.ctx)
    if result is not None:
        await session.queue.put(result)
    return Response(status_code=202)
