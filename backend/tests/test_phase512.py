"""
Phase 5.1.2 regression tests:
- Fail-closed X-Forwarded-Proto proxy trust (exact IP / CIDR allowlist)
- Strict parsed CORS origin validation (rejects HTTP & malformed origins in production)
- Production startup guardrail safety (zero secret leakage)
- Reconciled backend/requirements.txt constraint checks (pandas, argon2-cffi, pytest, sklearn)
- Existing auth/recommendation/Fit Score/Saabas sanity (no production SQLite mutations)
"""

from __future__ import annotations

import importlib.metadata
import math
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient
from packaging.specifiers import SpecifierSet
from packaging.version import Version

from app.config import (
    Settings,
    _validate_cors_origin,
    is_trusted_proxy_ip,
    settings,
    validate_production_settings,
)
from app.engines.recommender import get_rf_model, recommend_top_5
from app.main import app
from app.ml.xai_explainer import FEATURES, compute_tree_contributions

ROOT_DIR = Path(__file__).resolve().parents[2]


def test_trusted_proxy_ip_matching_and_fail_closed():
    assert is_trusted_proxy_ip(None, ["10.0.0.1"]) is False
    assert is_trusted_proxy_ip("10.0.0.1", []) is False
    assert is_trusted_proxy_ip("testclient", ["10.0.0.1"]) is False
    assert is_trusted_proxy_ip("not-an-ip", ["10.0.0.0/8"]) is False

    # Exact IPv4, IPv6, and CIDR
    assert is_trusted_proxy_ip("10.0.0.5", ["10.0.0.5"]) is True
    assert is_trusted_proxy_ip("10.0.0.5", ["10.0.0.0/24"]) is True
    assert is_trusted_proxy_ip("10.0.1.5", ["10.0.0.0/24"]) is False
    assert is_trusted_proxy_ip("::1", ["::1"]) is True
    assert is_trusted_proxy_ip("192.168.1.20", ["192.168.1.0/24"]) is True

    # Malformed allowlist entry is safely ignored (never widens trust or raises)
    assert is_trusted_proxy_ip("10.0.0.5", ["bad-cidr/999", "10.0.0.5"]) is True
    assert is_trusted_proxy_ip("10.0.0.6", ["bad-cidr/999"]) is False


def test_hsts_proxy_header_trust_matrix():
    direct_http = TestClient(app, base_url="http://testserver", client=("203.0.113.10", 40000))
    trusted_client = TestClient(app, base_url="http://testserver", client=("10.0.0.5", 40000))
    untrusted_client = TestClient(app, base_url="http://testserver", client=("198.51.100.7", 40000))
    direct_https = TestClient(app, base_url="https://testserver", client=("203.0.113.10", 40000))

    # 1. Direct HTTP with secure cookie disabled -> no HSTS
    with patch.object(settings, "session_cookie_secure", False), patch.object(settings, "trusted_proxy_ips", []):
        r = direct_http.get("/api/health")
        assert r.status_code == 200
        assert "strict-transport-security" not in r.headers

    # 2. Direct HTTP with spoofed X-Forwarded-Proto: https and empty trusted proxies -> NO HSTS
    with patch.object(settings, "session_cookie_secure", True), patch.object(settings, "trusted_proxy_ips", []):
        r = direct_http.get("/api/health", headers={"X-Forwarded-Proto": "https"})
        assert r.status_code == 200
        assert "strict-transport-security" not in r.headers

    # 3. Direct HTTPS scheme -> HSTS emitted when secure cookie enabled
    with patch.object(settings, "session_cookie_secure", True), patch.object(settings, "trusted_proxy_ips", []):
        r = direct_https.get("/api/health")
        assert r.status_code == 200
        assert "max-age=31536000" in r.headers["strict-transport-security"]

    # 4. Trusted proxy forwarding X-Forwarded-Proto: https -> HSTS emitted
    with patch.object(settings, "session_cookie_secure", True), patch.object(settings, "trusted_proxy_ips", ["10.0.0.0/24"]):
        r = trusted_client.get("/api/health", headers={"X-Forwarded-Proto": "https"})
        assert r.status_code == 200
        assert "max-age=31536000" in r.headers["strict-transport-security"]

    # 5. Untrusted proxy forwarding X-Forwarded-Proto: https -> NO HSTS
    with patch.object(settings, "session_cookie_secure", True), patch.object(settings, "trusted_proxy_ips", ["10.0.0.0/24"]):
        r = untrusted_client.get("/api/health", headers={"X-Forwarded-Proto": "https"})
        assert r.status_code == 200
        assert "strict-transport-security" not in r.headers

    # 6. Secure cookie disabled even behind trusted proxy -> NO HSTS
    with patch.object(settings, "session_cookie_secure", False), patch.object(settings, "trusted_proxy_ips", ["10.0.0.0/24"]):
        r = trusted_client.get("/api/health", headers={"X-Forwarded-Proto": "https"})
        assert r.status_code == 200
        assert "strict-transport-security" not in r.headers


def test_production_cors_origin_validation_matrix():
    base_prod = dict(
        env="production",
        auth_enabled=True,
        database_url="postgresql+psycopg://app:redacted@db.internal:5432/krishived",
        session_cookie_secure=True,
        session_secret="s" * 40,
        csrf_secret="c" * 40,
        _env_file=None,
    )

    # Valid production HTTPS origins (with and without explicit port)
    ok_prod = Settings(**base_prod, cors_origins=["https://krishived.example.org", "https://app.example.org:8443"])
    assert validate_production_settings(ok_prod) == []

    # Ordinary HTTP production origin rejected
    http_prod = Settings(**base_prod, cors_origins=["http://krishived.example.org"])
    assert any("https://" in e for e in validate_production_settings(http_prod))

    # Localhost HTTP rejected in production, accepted in development
    localhost_prod = Settings(**base_prod, cors_origins=["http://localhost:5173"])
    assert any("https://" in e for e in validate_production_settings(localhost_prod))

    localhost_dev = Settings(
        env="development",
        auth_enabled=False,
        cors_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        _env_file=None,
    )
    assert validate_production_settings(localhost_dev) == []
    assert _validate_cors_origin("http://localhost:5173", require_https=False) is None

    # Wildcard + credentials rejected (bare and subdomain wildcard)
    for bad_wildcard in ("*", "https://*.example.org"):
        wc_prod = Settings(**base_prod, cors_origins=[bad_wildcard])
        assert any("wildcard" in e.lower() for e in validate_production_settings(wc_prod))

    # Invalid origin syntax rejected
    for malformed in (
        "",
        "krishived.example.org",
        "ftp://krishived.example.org",
        "https://krishived.example.org/app",
        "https://krishived.example.org/",
        "https://krishived.example.org?x=1",
        "https://krishived.example.org#top",
        "https://user:pass@krishived.example.org",
        "https://krishived.example.org:notaport",
        "https://bad host.example.org",
    ):
        err = _validate_cors_origin(malformed, require_https=True)
        assert err is not None, f"Expected malformed origin to be rejected: {malformed!r}"


def test_production_guardrails_reject_invalid_proxy_and_never_leak_secrets():
    secret_val = "change-me-do-not-leak-this-secret-token-value-123"
    bad = Settings(
        env="production",
        auth_enabled=True,
        database_url="sqlite:///./local.db",
        session_cookie_secure=False,
        cors_origins=["http://krishived.example.org"],
        trusted_proxy_ips=["not-a-valid-ip/99"],
        session_secret=secret_val,
        csrf_secret="xyz987csrf",
        _env_file=None,
    )
    errs = validate_production_settings(bad)
    joined = "\n".join(errs)
    assert "KRISHIVED_TRUSTED_PROXY_IPS" in joined
    assert "KRISHIVED_SESSION_COOKIE_SECURE" in joined
    assert "https://" in joined
    assert "PostgreSQL" in joined
    assert "KRISHIVED_SESSION_SECRET" in joined
    assert "KRISHIVED_CSRF_SECRET" in joined
    assert secret_val not in joined
    assert "xyz987csrf" not in joined


def test_requirements_constraints_match_installed_tested_versions():
    req_path = ROOT_DIR / "backend" / "requirements.txt"
    declared: dict[str, str] = {}
    for raw in req_path.read_text(encoding="utf-8").splitlines():
        ln = raw.strip()
        if not ln or ln.startswith("#"):
            continue
        for sep in ("==", ">=", "<=", "~=", "!=", ">", "<"):
            if sep in ln:
                name_raw, spec = ln.split(sep, 1)
                declared[name_raw.split("[")[0].strip().lower()] = sep + spec
                break

    for pkg in ("pandas", "argon2-cffi", "pytest", "scikit-learn", "fastapi"):
        assert pkg in declared, f"Missing {pkg} in requirements.txt"
        inst = importlib.metadata.version(pkg)
        assert Version(inst) in SpecifierSet(declared[pkg]), (
            f"{pkg} installed {inst} violates declared {declared[pkg]}"
        )


def test_auth_guest_recommendation_and_saabas_sanity():
    client = TestClient(app)
    if settings.auth_enabled:
        assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/health").status_code == 200

    sample = {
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
    }
    rec = recommend_top_5(sample)
    assert len(rec["top_crops"]) == 5
    top = rec["top_crops"][0]
    expected_fit = round(0.40 * top["ml_probability_pct"] + 0.60 * top["contextual_suitability_pct"], 1)
    assert top["recommendation_fit_score"] == expected_fit
    assert top["suitability_pct"] == expected_fit

    rf = get_rf_model()
    x_df = pd.DataFrame([[42.0, 46.0, 38.0, 27.5, 72.0, 6.8, 580.0]], columns=FEATURES)
    probs = rf.predict_proba(x_df)[0]
    idx = list(rf.classes_).index(top["crop_key"])
    xai = compute_tree_contributions(rf, x_df.to_numpy(), idx)
    total = xai["base_probability_pct"] + sum(c["shap_pct"] for c in xai["feature_contributions"])
    assert math.isclose(total, float(probs[idx]) * 100.0, abs_tol=0.15)
