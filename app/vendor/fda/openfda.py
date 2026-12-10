"""Async openFDA client: throttling, retries, pagination, count queries.

The API key (if any) is only ever sent as a query parameter and is never logged, raised in
errors, or included in `public_url()` output.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any
from urllib.parse import urlencode

import httpx

from .constants import BASE_URL, ENDPOINTS, MAX_PAGE_SIZE, MAX_SKIP

log = logging.getLogger("fda_radar.openfda")

_RETRY_STATUS = {429, 500, 502, 503, 504}


class OpenFDAError(RuntimeError):
    """A non-retryable or exhausted openFDA failure. Message never contains the API key."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


def public_url(endpoint: str, search: str | None = None, **params: Any) -> str:
    """Human-reproducible API URL (no API key)."""
    query: dict[str, Any] = {}
    if search:
        query["search"] = search
    query.update({k: v for k, v in params.items() if v is not None})
    return f"{BASE_URL}/{ENDPOINTS[endpoint]}?{urlencode(query)}"


class OpenFDAClient:
    def __init__(
        self,
        api_key: str | None = None,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout: float = 45.0,
        max_retries: int = 5,
        min_interval: float | None = None,
        backoff_base: float = 1.5,
        sleep: Callable[[float], Awaitable[None]] | None = None,
    ) -> None:
        self._api_key = (api_key or "").strip() or None
        self._max_retries = max_retries
        self._backoff_base = backoff_base
        self._sleep = sleep or asyncio.sleep
        # openFDA allows 240 requests/min per IP or key; stay safely below.
        self._min_interval = min_interval if min_interval is not None else (0.1 if self._api_key else 0.3)
        self._last_request = 0.0
        self._lock = asyncio.Lock()
        self.requests_made = 0
        self.warnings: list[str] = []
        self._client = httpx.AsyncClient(
            base_url=BASE_URL,
            timeout=timeout,
            transport=transport,
            headers={"Accept": "application/json", "User-Agent": "fda-aesthetic-device-maude-radar/0.1"},
        )

    async def __aenter__(self) -> "OpenFDAClient":
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._client.aclose()

    # -- low level ---------------------------------------------------------------------------

    async def _throttle(self) -> None:
        async with self._lock:
            loop = asyncio.get_running_loop()
            wait = self._last_request + self._min_interval - loop.time()
            if wait > 0:
                await self._sleep(wait)
            self._last_request = loop.time()

    def _backoff(self, attempt: int, retry_after: str | None) -> float:
        if retry_after:
            try:
                return min(float(retry_after), 60.0)
            except ValueError:
                pass
        return min(self._backoff_base * (2**attempt), 30.0)

    @staticmethod
    def _error_message(resp: httpx.Response) -> str:
        try:
            body = resp.json()
            msg = body.get("error", {}).get("message") or body.get("error", {}).get("code")
            if msg:
                return str(msg)[:300]
        except Exception:  # noqa: BLE001 - body may not be JSON
            pass
        return f"HTTP {resp.status_code}"

    async def _request(self, endpoint: str, params: dict[str, Any]) -> dict[str, Any]:
        path = "/" + ENDPOINTS[endpoint]
        query = {k: v for k, v in params.items() if v is not None}
        if self._api_key:
            query["api_key"] = self._api_key

        for attempt in range(self._max_retries + 1):
            await self._throttle()
            try:
                resp = await self._client.get(path, params=query)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                if attempt >= self._max_retries:
                    raise OpenFDAError(f"network error talking to openFDA ({type(exc).__name__})") from None
                await self._sleep(self._backoff(attempt, None))
                continue

            self.requests_made += 1
            if resp.status_code == 200:
                try:
                    return resp.json()
                except ValueError:
                    raise OpenFDAError("openFDA returned invalid JSON", 200) from None
            if resp.status_code == 404:
                # openFDA uses 404 NOT_FOUND for "no matches".
                return {"meta": {"results": {"total": 0}}, "results": []}
            if resp.status_code in _RETRY_STATUS and attempt < self._max_retries:
                delay = self._backoff(attempt, resp.headers.get("Retry-After"))
                log.warning("openFDA HTTP %s on %s; retry %d in %.1fs", resp.status_code, endpoint, attempt + 1, delay)
                await self._sleep(delay)
                continue
            raise OpenFDAError(f"openFDA {endpoint} error: {self._error_message(resp)}", resp.status_code)
        raise OpenFDAError("openFDA retries exhausted")  # pragma: no cover

    # -- public API --------------------------------------------------------------------------

    async def search(
        self,
        endpoint: str,
        search: str | None,
        *,
        limit: int = 100,
        skip: int = 0,
        sort: str | None = None,
    ) -> tuple[list[dict[str, Any]], int]:
        """Return (records, total_matches)."""
        body = await self._request(
            endpoint,
            {"search": search, "limit": max(1, min(limit, MAX_PAGE_SIZE)), "skip": skip or None, "sort": sort},
        )
        results = body.get("results") or []
        total = ((body.get("meta") or {}).get("results") or {}).get("total")
        return results, int(total) if total is not None else len(results)

    async def count(
        self, endpoint: str, search: str | None, field: str, *, limit: int = 100
    ) -> list[dict[str, Any]]:
        """`count=<field>` aggregation; returns [{"term": ..., "count": n}, ...]."""
        body = await self._request(endpoint, {"search": search, "count": field, "limit": max(1, min(limit, MAX_PAGE_SIZE))})
        return body.get("results") or []

    async def iter_records(
        self,
        endpoint: str,
        search: str | None,
        *,
        max_records: int,
        sort: str | None = None,
        page_size: int = 100,
    ) -> AsyncIterator[dict[str, Any]]:
        skip = 0
        yielded = 0
        while yielded < max_records:
            if skip > MAX_SKIP:
                self.warnings.append(
                    f"{endpoint}: openFDA pagination limit (skip>{MAX_SKIP}) reached; narrow the date range."
                )
                return
            limit = min(page_size, max_records - yielded, MAX_PAGE_SIZE)
            results, total = await self.search(endpoint, search, limit=limit, skip=skip, sort=sort)
            if not results:
                return
            for rec in results:
                yield rec
                yielded += 1
                if yielded >= max_records:
                    return
            skip += len(results)
            if len(results) < limit or skip >= total:
                return
