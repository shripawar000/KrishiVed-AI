"""
Phase 5.1 verification tests:
- .gitignore coverage for local SQLite databases and sensitive files
- Atomic Lua-script RedisRateLimiter semantics (using an in-process thread-safe fake;
  NOT a live Redis integration test) and SlidingWindowRateLimiter fallback parity
- HTTP security headers & HTTPS-only HSTS behavior
- Production configuration guardrails (without modifying .env or exposing secrets)
- Zero sklearn feature-name UserWarnings & prediction/Saabas parity
"""

from __future__ import annotations

import concurrent.futures
import fnmatch
import math
import threading
import warnings
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from app.config import Settings, validate_production_settings
from app.core.security import (
    _REDIS_SLIDING_WINDOW_LUA,
    RedisRateLimiter,
    SlidingWindowRateLimiter,
)
from app.engines.recommender import get_rf_model, recommend_top_5
from app.main import app
from app.ml.xai_explainer import FEATURES, compute_tree_contributions

ROOT_DIR = Path(__file__).resolve().parents[2]
client = TestClient(app)


class _FakeAtomicRedis:
    """
    Thread-safe mock executing the exact logic of _REDIS_SLIDING_WINDOW_LUA
    under a single lock (mirroring Redis single-threaded atomic EVAL).
    """

    def __init__(self, fail: bool = False) -> None:
        self._lock = threading.Lock()
        self._zsets: dict[str, dict[str, float]] = {}
        self._expires: dict[str, float] = {}
        self.fail = fail
        self.last_script: str | None = None

    def eval(self, script: str, numkeys: int, key: str, now, cutoff, max_attempts, ttl_seconds, member):
        assert numkeys == 1
        assert "ZREMRANGEBYSCORE" in script and "ZCARD" in script and "ZADD" in script
        self.last_script = script
        if self.fail:
            raise ConnectionError("Simulated Redis outage")

        now_f = float(now)
        cutoff_f = float(cutoff)
        max_n = int(max_attempts)
        ttl_s = int(ttl_seconds)

        with self._lock:
            zset = self._zsets.setdefault(key, {})
            # ZREMRANGEBYSCORE key -inf cutoff
            expired = [m for m, score in zset.items() if score <= cutoff_f]
            for m in expired:
                del zset[m]
            # ZCARD key
            if len(zset) >= max_n:
                # Blocked requests MUST NOT insert or refresh expire
                return 0
            # ZADD key now member + EXPIRE key ttl_seconds
            zset[str(member)] = now_f
            self._expires[key] = now_f + ttl_s
            return 1

    def entry_count(self, key: str) -> int:
        with self._lock:
            return len(self._zsets.get(f"krishived:rl:{key}", {}))

    def expiry_of(self, key: str) -> float | None:
        with self._lock:
            return self._expires.get(f"krishived:rl:{key}")

    def scan_iter(self, pattern: str):
        with self._lock:
            return [k for k in list(self._zsets.keys()) if fnmatch.fnmatch(k, pattern)]

    def delete(self, key: str):
        with self._lock:
            self._zsets.pop(key, None)
            self._expires.pop(key, None)


def _make_fake_redis_limiter(fake: _FakeAtomicRedis) -> tuple[RedisRateLimiter, SlidingWindowRateLimiter]:
    fallback = SlidingWindowRateLimiter()
    limiter = RedisRateLimiter.__new__(RedisRateLimiter)
    limiter._client = fake
    limiter._fallback = fallback
    return limiter, fallback


def test_gitignore_protects_local_databases_and_preserves_app_files():
    lines = [
        ln.strip()
        for ln in (ROOT_DIR / ".gitignore").read_text(encoding="utf-8").splitlines()
        if ln.strip() and not ln.strip().startswith("#")
    ]
    for pattern in ("*.db", "*.sqlite", "*.sqlite3", "*.db-journal", "*.db-wal", ".env", ".venv/", "frontend/node_modules/", "frontend/dist/"):
        assert pattern in lines, f"Missing expected .gitignore pattern: {pattern}"
    assert "!.env.example" in lines
    assert "!.env.production.example" in lines

    def _is_ignored(rel_path: str) -> bool:
        ignored = False
        name = Path(rel_path).name
        for rule in lines:
            neg = rule.startswith("!")
            pat = rule[1:] if neg else rule
            if pat.endswith("/"):
                matched = rel_path.startswith(pat) or f"/{pat}" in f"/{rel_path}"
            else:
                matched = fnmatch.fnmatch(name, pat) or fnmatch.fnmatch(rel_path, pat)
            if matched:
                ignored = not neg
        return ignored

    assert _is_ignored("backend/krishived_local.db") is True
    assert _is_ignored("backend/krishived_local.db-journal") is True
    assert _is_ignored("backend/test.sqlite3") is True
    assert _is_ignored("backend/.env") is True
    assert _is_ignored("backend/.env.example") is False
    assert _is_ignored("backend/app/main.py") is False
    assert _is_ignored("backend/alembic/versions/0002_mobile_auth_lang_location.py") is False
    assert _is_ignored("docs/PHASE_5_DEVELOPMENT_ROADMAP.md") is False
    assert _is_ignored("frontend/src/App.jsx") is False


def test_redis_rate_limiter_atomic_no_lockout_extension_and_expiry():
    fake = _FakeAtomicRedis()
    limiter, _ = _make_fake_redis_limiter(fake)

    clock = {"t": 1000.0}
    with patch("app.core.security.time.time", side_effect=lambda: clock["t"]):
        # Below limit & exactly at limit
        assert limiter.check_and_record("login:u1", max_attempts=3, window_seconds=60) is True
        clock["t"] = 1005.0
        assert limiter.check_and_record("login:u1", max_attempts=3, window_seconds=60) is True
        clock["t"] = 1010.0
        assert limiter.check_and_record("login:u1", max_attempts=3, window_seconds=60) is True
        assert fake.entry_count("login:u1") == 3
        expiry_before_blocks = fake.expiry_of("login:u1")

        # First blocked request and repeated blocked retries MUST NOT add entries or extend expiry
        clock["t"] = 1020.0
        assert limiter.check_and_record("login:u1", max_attempts=3, window_seconds=60) is False
        clock["t"] = 1045.0
        assert limiter.check_and_record("login:u1", max_attempts=3, window_seconds=60) is False
        clock["t"] = 1059.0
        assert limiter.check_and_record("login:u1", max_attempts=3, window_seconds=60) is False

        assert fake.entry_count("login:u1") == 3
        assert fake.expiry_of("login:u1") == expiry_before_blocks

        # Once oldest entry (1000.0) expires at 1061.0, exactly 1 request is allowed
        clock["t"] = 1061.0
        assert limiter.check_and_record("login:u1", max_attempts=3, window_seconds=60) is True
        assert fake.entry_count("login:u1") == 3
        assert limiter.check_and_record("login:u1", max_attempts=3, window_seconds=60) is False
        assert fake.last_script == _REDIS_SLIDING_WINDOW_LUA


def test_redis_rate_limiter_concurrency_and_fallback_parity():
    fake = _FakeAtomicRedis()
    limiter, fallback = _make_fake_redis_limiter(fake)

    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        results = list(
            pool.map(lambda _: limiter.check_and_record("burst:ip1", max_attempts=5, window_seconds=60), range(24))
        )
    assert sum(1 for r in results if r) == 5
    assert sum(1 for r in results if not r) == 19
    assert fake.entry_count("burst:ip1") == 5

    # Simulate Redis outage -> must fall back to SlidingWindowRateLimiter without disabling limiting
    fake.fail = True
    outage_results = [limiter.check_and_record("outage:ip1", max_attempts=3, window_seconds=60) for _ in range(6)]
    assert outage_results == [True, True, True, False, False, False]

    # Verify fallback matches memory limiter semantics directly
    mem = SlidingWindowRateLimiter()
    mem_results = [mem.check_and_record("outage:ip1", max_attempts=3, window_seconds=60) for _ in range(6)]
    assert mem_results == outage_results
    assert fallback.check_and_record("outage:ip1", max_attempts=3, window_seconds=60) is False


def test_http_security_headers_and_https_only_hsts():
    from app.config import settings

    # Local HTTP dev request: standard headers present, HSTS absent
    res_http = client.get("/api/health")
    assert res_http.status_code == 200
    assert res_http.headers["x-content-type-options"] == "nosniff"
    assert res_http.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert res_http.headers["x-frame-options"] == "DENY"
    assert "geolocation=(self)" in res_http.headers["permissions-policy"]
    assert "strict-transport-security" not in res_http.headers

    # Even with X-Forwarded-Proto: https, HSTS is suppressed when session_cookie_secure is False
    with patch.object(settings, "session_cookie_secure", False):
        res_insecure_flag = client.get("/api/health", headers={"X-Forwarded-Proto": "https"})
        assert "strict-transport-security" not in res_insecure_flag.headers

    # Untrusted direct client spoofing X-Forwarded-Proto: https MUST NOT emit HSTS
    with patch.object(settings, "session_cookie_secure", True), patch.object(settings, "trusted_proxy_ips", []):
        res_spoofed = client.get("/api/health", headers={"X-Forwarded-Proto": "https"})
        assert res_spoofed.status_code == 200
        assert "strict-transport-security" not in res_spoofed.headers

    # Trusted proxy + HTTPS + session_cookie_secure=True emits HSTS
    with (
        patch.object(settings, "session_cookie_secure", True),
        patch.object(settings, "trusted_proxy_ips", ["testclient", "127.0.0.1"]),
    ):
        res_https = TestClient(app, base_url="https://testserver").get("/api/health")
        assert res_https.status_code == 200
        assert "max-age=31536000" in res_https.headers["strict-transport-security"]

    # CORS allowlist preserved on allowed origin
    res_cors = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
    assert res_cors.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert res_cors.headers.get("access-control-allow-credentials") == "true"


def test_production_configuration_guardrails():
    # Local development allows SQLite + HTTP cookies
    dev_cfg = Settings(
        env="development",
        auth_enabled=True,
        database_url="sqlite:///./krishived_local.db",
        session_cookie_secure=False,
        session_secret="short-dev-key",
        csrf_secret="short-dev-csrf",
        _env_file=None,
    )
    assert validate_production_settings(dev_cfg) == []

    # Production rejects insecure cookies, wildcard CORS, SQLite, and weak/placeholder secrets
    weak_secret_value = "change-me-super-secret-value-not-safe-12345"
    bad_prod = Settings(
        env="production",
        auth_enabled=True,
        database_url="sqlite:///./krishived_local.db",
        session_cookie_secure=False,
        cors_origins=["*"],
        session_secret=weak_secret_value,
        csrf_secret="too-short",
        _env_file=None,
    )
    errs = validate_production_settings(bad_prod)
    joined = "\n".join(errs)
    assert "KRISHIVED_SESSION_COOKIE_SECURE" in joined
    assert "KRISHIVED_CORS_ORIGINS" in joined
    assert "PostgreSQL" in joined
    assert "KRISHIVED_SESSION_SECRET" in joined
    assert "KRISHIVED_CSRF_SECRET" in joined
    # Secrets must NEVER leak in validation error messages
    assert weak_secret_value not in joined
    assert "too-short" not in joined

    # Valid production configuration passes cleanly
    strong_session = "a" * 48
    strong_csrf = "b" * 48
    good_prod = Settings(
        env="production",
        auth_enabled=True,
        database_url="postgresql+psycopg://app_user:redacted@db.internal:5432/krishived",
        session_cookie_secure=True,
        cors_origins=["https://krishived.example.org"],
        session_secret=strong_session,
        csrf_secret=strong_csrf,
        _env_file=None,
    )
    assert validate_production_settings(good_prod) == []


def test_sklearn_no_feature_name_warning_and_parity():
    rf = get_rf_model()
    row = [[42.0, 46.0, 38.0, 27.5, 72.0, 6.8, 580.0]]
    x_df = pd.DataFrame(row, columns=FEATURES)
    x_np = np.array(row)

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        probs = rf.predict_proba(x_df)[0]
        rec = recommend_top_5({
            "district": "Pune",
            "temperature": 27.5,
            "humidity": 72.0,
            "rainfall_mm": 580.0,
            "wind_speed_kmh": 11.5,
            "pressure_hpa": 1009.0,
            "cloud_cover_pct": 48.0,
            "weather_condition": "Partly Cloudy",
            "rain_expected_window": "3–5 days",
            "rain_probability_next_5d": 68.0,
            "forecast_rain_mm_5d": 28.0,
            "land_area_acres": 2.0,
            "soil_type": "Medium Black",
            "ph": 6.8,
            "nitrogen": 42.0,
            "phosphorus": 46.0,
            "potassium": 38.0,
            "water_availability": "Moderate",
            "water_source": "Borewell & Rainfed",
            "irrigation_method": "Drip",
            "season": "Kharif",
            "budget_inr": 35000.0,
        })
        top_key = rec["top_crops"][0]["crop_key"]
        idx = list(rf.classes_).index(top_key)
        xai = compute_tree_contributions(rf, x_np, idx)

    sklearn_feature_warnings = [
        str(w.message) for w in caught if "does not have valid feature names" in str(w.message)
    ]
    assert sklearn_feature_warnings == []
    assert len(rec["top_crops"]) == 5
    # Exact linear 40/60 scoring invariant preserved
    top = rec["top_crops"][0]
    expected_fit = round(0.40 * top["ml_probability_pct"] + 0.60 * top["contextual_suitability_pct"], 1)
    assert top["recommendation_fit_score"] == expected_fit
    assert top["suitability_pct"] == expected_fit
    # Saabas additivity intact
    total_pct = xai["base_probability_pct"] + sum(c["shap_pct"] for c in xai["feature_contributions"])
    assert math.isclose(total_pct, float(probs[idx]) * 100.0, abs_tol=0.15)
