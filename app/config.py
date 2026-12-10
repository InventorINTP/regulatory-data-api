"""Process settings.

Everything that differs between a laptop, a test run and Render comes from the
environment, so the same image works everywhere. Nothing here touches the
network: an invalid configuration fails at start-up, not on the first request.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field


class ConfigError(RuntimeError):
    """Raised at start-up when the service cannot run safely."""


def _csv(value: str | None) -> tuple[str, ...]:
    return tuple(part.strip() for part in (value or "").split(",") if part.strip())


def _int(name: str, default: int, lo: int, hi: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer, got {raw!r}") from exc
    if not lo <= value <= hi:
        raise ConfigError(f"{name} must be between {lo} and {hi}, got {value}")
    return value


@dataclass(frozen=True)
class Settings:
    api_keys: tuple[str, ...] = ()
    # Shared secrets a gateway puts on every request (RapidAPI sends
    # `X-RapidAPI-Proxy-Secret` when Firewall Settings is on). Kept separate from
    # buyer keys so a leaked gateway secret never becomes a direct-call key.
    gateway_secrets: tuple[str, ...] = ()
    openfda_api_key: str | None = None
    sec_contact_email: str = "data-ops@example.com"
    env: str = "production"
    version: str = "1.0.0"
    public_base_url: str | None = None
    # Caps keep a single call inside a predictable openFDA / SEC request budget.
    max_mfds_products: int = 200
    max_fda_items: int = 200
    max_sec_items: int = 200
    max_kr_items: int = 200
    openfda_min_interval: float | None = None
    # Politeness delay between calls to the Korean portal (it is a public site,
    # not a paid API, so we pace ourselves).
    extra: dict = field(default_factory=dict)
    kr_food_min_interval: float | None = None

    @property
    def auth_required(self) -> bool:
        return bool(self.api_keys)

    @classmethod
    def from_env(cls) -> "Settings":
        env = (os.environ.get("APP_ENV") or "production").strip().lower()
        keys = _csv(os.environ.get("API_SECRET_KEY"))
        if not keys and env not in {"dev", "test"}:
            raise ConfigError(
                "API_SECRET_KEY is not set. The service refuses to start without a key "
                "in production (set APP_ENV=dev only for a local trial).")
        for key in keys:
            if len(key) < 16:
                raise ConfigError("API_SECRET_KEY entries must be at least 16 characters.")
        return cls(
            api_keys=keys,
            gateway_secrets=_csv(os.environ.get("GATEWAY_SECRETS")),
            openfda_api_key=(os.environ.get("OPENFDA_API_KEY") or "").strip() or None,
            sec_contact_email=(os.environ.get("SEC_USER_AGENT_EMAIL") or "data-ops@example.com").strip(),
            env=env,
            version=(os.environ.get("APP_VERSION") or "1.0.0").strip(),
            public_base_url=(os.environ.get("PUBLIC_BASE_URL") or "").strip() or None,
            max_mfds_products=_int("MAX_MFDS_PRODUCTS", 200, 1, 1000),
            max_fda_items=_int("MAX_FDA_ITEMS", 200, 1, 1000),
            max_sec_items=_int("MAX_SEC_ITEMS", 200, 1, 2000),
            max_kr_items=_int("MAX_KR_ITEMS", 200, 1, 500),
        )
