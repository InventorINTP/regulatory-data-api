"""API-key authentication.

Two header styles are accepted because the buyers differ: RapidAPI and most
gateways forward a secret header, while MCP clients (Claude Desktop, Cursor,
custom agents) usually send `Authorization: Bearer ...`.

Comparison is constant-time, keys are never logged, and a missing configuration
fails closed (503) instead of leaving the data endpoints open.
"""
from __future__ import annotations

import hmac
import os

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False, description="Issued API key")
bearer = HTTPBearer(auto_error=False, description="Same key as a Bearer token")


def _candidate(request: Request, api_key: str | None,
               creds: HTTPAuthorizationCredentials | None) -> str | None:
    if api_key:
        return api_key.strip()
    if creds and creds.scheme.lower() == "bearer":
        return (creds.credentials or "").strip()
    # MCP clients sometimes append the key to the URL; accepted, but never advertised.
    query_key = request.query_params.get("api_key")
    return query_key.strip() if query_key else None


async def require_api_key(
    request: Request,
    api_key: str | None = Depends(api_key_header),
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> str:
    settings = request.app.state.settings
    if os.environ.get("AUTH_DISABLED") == "1" and settings.env in {"dev", "test"}:
        return "auth-disabled"
    if not settings.auth_required:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="API key authentication is not configured on this deployment.",
        )
    token = _candidate(request, api_key, creds)
    if not token:
        # A gateway (RapidAPI with Firewall Settings on) stamps every request with a
        # per-API secret header. Accept it when it matches GATEWAY_SECRETS, so the
        # marketplace key is never stored in the gateway's dashboard.
        proxy_secret = (request.headers.get("x-rapidapi-proxy-secret") or "").strip()
        if proxy_secret and settings.gateway_secrets:
            for allowed in settings.gateway_secrets:
                if hmac.compare_digest(proxy_secret, allowed):
                    request.state.api_key_label = "gateway"
                    return request.state.api_key_label
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing API key. Send it in the X-API-Key header (or Authorization: Bearer).",
            headers={"WWW-Authenticate": "Bearer"},
        )
    for index, allowed in enumerate(settings.api_keys):
        if hmac.compare_digest(token, allowed):
            request.state.api_key_label = f"key{index + 1}"
            return request.state.api_key_label
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Invalid API key.",
    )
