"""Service layer: one adapter per actor.

The actors are vendored under vendor/ and used as libraries, so a request costs a
function call rather than a container start. Every actor error is translated into
an ApiError the HTTP layer can render; nothing from the outside services leaks a
stack trace or a secret to the caller.
"""
from __future__ import annotations

from dataclasses import dataclass

import httpx


class ApiError(Exception):
    """An error with a stable machine code and an HTTP status."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


@dataclass
class Ctx:
    """Everything a tool needs from the process, injected so tests can fake it."""

    settings: object
    openfda_transport: httpx.AsyncBaseTransport | None = None
    sec_transport: httpx.AsyncBaseTransport | None = None
    kr_food_transport: httpx.AsyncBaseTransport | None = None
