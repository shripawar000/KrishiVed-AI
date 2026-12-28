from __future__ import annotations

import ipaddress
from pathlib import Path
from urllib.parse import urlparse

from pydantic_settings import BaseSettings

_BACKEND_ENV_FILE = Path(__file__).resolve().parent.parent / ".env"

_WEAK_SECRET_MARKERS = (
    "changeme",
    "change-me",
    "replace-with",
    "placeholder",
    "your-secret",
    "dev-secret",
    "test-secret",
)


class Settings(BaseSettings):
    app_name: str = "KRISHIVED — AI for Sustainable Agriculture"
    env: str = "development"  # "development" | "test" | "staging" | "production"
    openweather_api_key: str = ""
    agmarknet_api_key: str = ""
    weather_provider: str = "open-meteo"  # "open-meteo" (keyless) or "openweather"
    weather_timeout_seconds: float = 6.0
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]
    # Explicit trusted reverse-proxy IPs or CIDR ranges allowed to supply X-Forwarded-Proto.
    # Empty by default (fail-closed): forwarded headers from arbitrary clients are NEVER trusted.
    trusted_proxy_ips: list[str] = []

    # Phase 3/4.2 Authentication, Rate-Limiting & OTP configuration
    auth_enabled: bool = False
    database_url: str = ""
    session_secret: str = ""
    csrf_secret: str = ""
    session_cookie_secure: bool = False
    redis_url: str = ""  # Optional shared backend for multi-worker rate limiting
    sms_provider: str = ""  # Unconfigured until a real SMS gateway is wired

    model_config = {
        "env_prefix": "KRISHIVED_",
        "env_file": str(_BACKEND_ENV_FILE),
        "extra": "ignore",
    }

    @property
    def is_production(self) -> bool:
        return self.env.strip().lower() == "production"


def is_trusted_proxy_ip(client_host: str | None, trusted_entries: list[str] | None = None) -> bool:
    """
    Returns True ONLY if client_host is a valid IP address contained within an explicit
    trusted proxy IP or CIDR entry. Fails closed on missing, invalid, or empty inputs.
    """
    if not client_host or not trusted_entries:
        return False
    try:
        client_ip = ipaddress.ip_address(client_host.strip())
    except ValueError:
        return False
    for raw in trusted_entries:
        entry = (raw or "").strip()
        if not entry:
            continue
        try:
            if "/" in entry:
                if client_ip in ipaddress.ip_network(entry, strict=False):
                    return True
            else:
                if client_ip == ipaddress.ip_address(entry):
                    return True
        except ValueError:
            continue
    return False


def _validate_cors_origin(raw: str, *, require_https: bool) -> str | None:
    """
    Validates a CORS origin via strict URL parsing.
    Returns a non-sensitive error string if invalid, otherwise None.
    """
    origin = (raw or "").strip()
    if not origin:
        return "KRISHIVED_CORS_ORIGINS must not contain empty entries."
    if "*" in origin:
        return "KRISHIVED_CORS_ORIGINS must not contain wildcard '*' when credentials are enabled."
    if any(ch.isspace() for ch in origin):
        return "KRISHIVED_CORS_ORIGINS contains an origin with whitespace."

    parsed = urlparse(origin)
    scheme = (parsed.scheme or "").lower()
    if require_https and scheme != "https":
        return "KRISHIVED_CORS_ORIGINS must use https:// origins only in production."
    if not require_https and scheme not in ("http", "https"):
        return "KRISHIVED_CORS_ORIGINS entries must use http:// or https:// scheme."

    try:
        _ = parsed.port
    except ValueError:
        return "KRISHIVED_CORS_ORIGINS contains an origin with an invalid port."

    if not parsed.hostname:
        return "KRISHIVED_CORS_ORIGINS contains an origin without a valid hostname."
    if parsed.username is not None or parsed.password is not None or "@" in parsed.netloc:
        return "KRISHIVED_CORS_ORIGINS must not contain embedded userinfo credentials."
    if parsed.path != "" or parsed.params != "" or parsed.query != "" or parsed.fragment != "":
        return "KRISHIVED_CORS_ORIGINS entries must be bare origins (scheme://host[:port]) without path, query, or fragment."

    return None


def _is_weak_secret(value: str) -> bool:
    cleaned = (value or "").strip()
    if len(cleaned) < 32:
        return True
    lowered = cleaned.lower()
    if lowered in {"secret", "development", "production", "test", "default", "password"}:
        return True
    return any(marker in lowered for marker in _WEAK_SECRET_MARKERS)


def validate_production_settings(cfg: Settings | None = None) -> list[str]:
    """
    Validates required production security settings without ever returning secret values.
    Returns an empty list in non-production environments.
    """
    active = cfg or settings
    if not active.is_production:
        return []

    errors: list[str] = []

    if not active.session_cookie_secure:
        errors.append("KRISHIVED_SESSION_COOKIE_SECURE must be true in production HTTPS deployments.")

    if not active.cors_origins:
        errors.append("KRISHIVED_CORS_ORIGINS must specify at least one explicit https:// origin in production.")
    else:
        for origin in active.cors_origins:
            err = _validate_cors_origin(origin, require_https=True)
            if err and err not in errors:
                errors.append(err)

    for entry in active.trusted_proxy_ips:
        cleaned = (entry or "").strip()
        if not cleaned:
            continue
        try:
            ipaddress.ip_network(cleaned, strict=False) if "/" in cleaned else ipaddress.ip_address(cleaned)
        except ValueError:
            errors.append("KRISHIVED_TRUSTED_PROXY_IPS contains an invalid IP address or CIDR entry.")
            break

    if active.auth_enabled:
        db_url = (active.database_url or "").strip().lower()
        if not db_url:
            errors.append("KRISHIVED_DATABASE_URL must be set when KRISHIVED_AUTH_ENABLED=true in production.")
        elif db_url.startswith("sqlite"):
            errors.append("KRISHIVED_DATABASE_URL must use PostgreSQL (not SQLite) in production.")

        if _is_weak_secret(active.session_secret):
            errors.append(
                "KRISHIVED_SESSION_SECRET is missing, shorter than 32 characters, or uses a placeholder/weak value."
            )
        if _is_weak_secret(active.csrf_secret):
            errors.append(
                "KRISHIVED_CSRF_SECRET is missing, shorter than 32 characters, or uses a placeholder/weak value."
            )

    return errors


settings = Settings()
