from __future__ import annotations

import hashlib
import hmac
import logging
import re
import secrets
import threading
import time
from abc import ABC, abstractmethod
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

logger = logging.getLogger(__name__)

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

SESSION_COOKIE_NAME = "kv_session"
CSRF_COOKIE_NAME = "kv_csrf"
CSRF_HEADER_NAME = "X-CSRF-Token"

SESSION_TTL_DAYS = 7
SESSION_RENEW_THRESHOLD_DAYS = 3

_HASHER = PasswordHasher()  # Argon2id by default in argon2-cffi

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
_INDIAN_MOBILE_10_RE = re.compile(r"^[6-9]\d{9}$")


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def is_valid_email(email: str) -> bool:
    norm = normalize_email(email)
    return bool(norm and len(norm) <= 255 and _EMAIL_RE.match(norm))


def normalize_indian_mobile(raw: str | None) -> str | None:
    """
    Normalizes valid Indian mobile numbers to E.164 (+91XXXXXXXXXX).
    Accepts: 9876543210, 09876543210, 919876543210, +919876543210 (with optional spaces/dashes).
    Returns None if invalid.
    """
    if not raw:
        return None
    cleaned = re.sub(r"[\s\-().]", "", raw.strip())
    if cleaned.startswith("+91"):
        digits = cleaned[3:]
    elif cleaned.startswith("91") and len(cleaned) == 12:
        digits = cleaned[2:]
    elif cleaned.startswith("0") and len(cleaned) == 11:
        digits = cleaned[1:]
    elif len(cleaned) == 10:
        digits = cleaned
    else:
        return None

    if not _INDIAN_MOBILE_10_RE.match(digits):
        return None
    return f"+91{digits}"


def detect_identifier_type(identifier: str) -> tuple[str, str | None]:
    """
    Detects whether a login identifier is an email address or Indian mobile number.
    Returns ('email', normalized_email), ('mobile', '+91XXXXXXXXXX'), or ('invalid', None).
    """
    raw = (identifier or "").strip()
    if not raw:
        return "invalid", None
    if "@" in raw:
        return ("email", normalize_email(raw)) if is_valid_email(raw) else ("invalid", None)
    mobile = normalize_indian_mobile(raw)
    if mobile:
        return "mobile", mobile
    return "invalid", None


def validate_password_strength(password: str) -> str | None:
    """Returns None if password passes policy, otherwise an actionable error message."""
    if not password or len(password) < 10:
        return "Password must be at least 10 characters long."
    if len(password) > 128:
        return "Password must not exceed 128 characters."
    if not re.search(r"[A-Z]", password):
        return "Password must include at least one uppercase letter."
    if not re.search(r"[a-z]", password):
        return "Password must include at least one lowercase letter."
    if not re.search(r"\d", password):
        return "Password must include at least one number."
    if not re.search(r"[^A-Za-z0-9]", password):
        return "Password must include at least one special character."
    return None


def hash_password(password: str) -> str:
    return _HASHER.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return bool(_HASHER.verify(password_hash, password))
    except (VerifyMismatchError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    try:
        return _HASHER.check_needs_rehash(password_hash)
    except InvalidHashError:
        return False


def generate_opaque_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def verify_token_hash(raw_token: str, expected_hash: str) -> bool:
    if not raw_token or not expected_hash:
        return False
    return hmac.compare_digest(hash_token(raw_token), expected_hash)


def new_session_expiry() -> datetime:
    return datetime.now(timezone.utc) + timedelta(days=SESSION_TTL_DAYS)


def should_renew_session(expires_at: datetime) -> bool:
    now = datetime.now(timezone.utc)
    exp = expires_at if expires_at.tzinfo else expires_at.replace(tzinfo=timezone.utc)
    return (exp - now) < timedelta(days=SESSION_RENEW_THRESHOLD_DAYS)


def is_expired(expires_at: datetime) -> bool:
    now = datetime.now(timezone.utc)
    exp = expires_at if expires_at.tzinfo else expires_at.replace(tzinfo=timezone.utc)
    return exp <= now


# Centralized rate-limit policies (shared across auth & future OTP routes)
RATE_LIMIT_POLICIES = {
    "register": {"max_attempts": 10, "window_seconds": 300},
    "login_ip": {"max_attempts": 20, "window_seconds": 300},
    "login_id": {"max_attempts": 10, "window_seconds": 300},
    "password_change": {"max_attempts": 8, "window_seconds": 300},
    "otp_request": {"max_attempts": 3, "window_seconds": 600},
    "otp_verify": {"max_attempts": 5, "window_seconds": 600},
}


class BaseRateLimiter(ABC):
    backend_name: str = "unknown"
    multi_worker_safe: bool = False

    @abstractmethod
    def check_and_record(self, key: str, max_attempts: int, window_seconds: int) -> bool:
        """Returns True if request is allowed, False if rate limit exceeded."""

    @abstractmethod
    def reset(self) -> None:
        """Clear stored buckets (used by automated tests)."""


class SlidingWindowRateLimiter(BaseRateLimiter):
    """Thread-safe in-memory sliding-window rate limiter (single-worker dev fallback)."""

    backend_name = "memory"
    multi_worker_safe = False

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check_and_record(self, key: str, max_attempts: int, window_seconds: int) -> bool:
        """Returns True if allowed, False if rate limit exceeded."""
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            dq = self._buckets[key]
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= max_attempts:
                return False
            dq.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


_REDIS_SLIDING_WINDOW_LUA = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local cutoff = tonumber(ARGV[2])
local max_attempts = tonumber(ARGV[3])
local ttl_seconds = tonumber(ARGV[4])
local member = ARGV[5]

redis.call('ZREMRANGEBYSCORE', key, '-inf', cutoff)
local current = redis.call('ZCARD', key)
if current >= max_attempts then
    return 0
end
redis.call('ZADD', key, now, member)
redis.call('EXPIRE', key, ttl_seconds)
return 1
"""


class RedisRateLimiter(BaseRateLimiter):
    """
    Shared atomic sliding-window rate limiter backed by Redis sorted sets + Lua script.
    Only records accepted requests so blocked retries never extend the lockout window.
    Falls back safely to SlidingWindowRateLimiter on connection errors — never silently disables limiting.
    """

    backend_name = "redis"
    multi_worker_safe = True

    def __init__(self, redis_url: str, fallback: BaseRateLimiter) -> None:
        import redis  # imported lazily so dev environments without redis still run

        self._client = redis.Redis.from_url(redis_url, socket_timeout=1.5, decode_responses=True)
        self._fallback = fallback

    def check_and_record(self, key: str, max_attempts: int, window_seconds: int) -> bool:
        now = time.time()
        cutoff = now - window_seconds
        rkey = f"krishived:rl:{key}"
        member = f"{now}:{secrets.token_hex(4)}"
        try:
            allowed = self._client.eval(
                _REDIS_SLIDING_WINDOW_LUA,
                1,
                rkey,
                now,
                cutoff,
                max_attempts,
                window_seconds + 1,
                member,
            )
            return int(allowed) == 1
        except Exception as exc:
            logger.warning("Redis rate limiter unavailable (%s); falling back to in-memory limiter.", exc)
            return self._fallback.check_and_record(key, max_attempts, window_seconds)

    def reset(self) -> None:
        self._fallback.reset()
        try:
            for k in self._client.scan_iter("krishived:rl:*"):
                self._client.delete(k)
        except Exception:
            pass


def build_rate_limiter() -> BaseRateLimiter:
    mem = SlidingWindowRateLimiter()
    try:
        from app.config import settings

        if settings.redis_url and settings.redis_url.strip():
            limiter = RedisRateLimiter(settings.redis_url.strip(), fallback=mem)
            return limiter
    except Exception as exc:
        logger.warning("Could not initialize Redis rate limiter (%s); using single-worker memory limiter.", exc)
    return mem


auth_rate_limiter: BaseRateLimiter = build_rate_limiter()
