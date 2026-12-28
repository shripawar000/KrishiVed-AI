from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.core.security import (
    CSRF_COOKIE_NAME,
    CSRF_HEADER_NAME,
    auth_rate_limiter,
    detect_identifier_type,
    normalize_indian_mobile,
)
from app.db.base import Base
from app.db.models import User
from app.db.session import get_engine, get_session_factory, reset_engine_cache
from app.engines.weather import _reverse_geocode_gps, fetch_weather, reverse_geocode_location
from app.main import app


@pytest.fixture()
def auth_client_41(tmp_path):
    orig = (
        settings.auth_enabled,
        settings.database_url,
        settings.session_secret,
        settings.csrf_secret,
        settings.session_cookie_secure,
    )
    db_file = tmp_path / "test_krishived_p41.db"
    settings.auth_enabled = True
    settings.database_url = f"sqlite:///{db_file.as_posix()}"
    settings.session_secret = "test-only-session-secret-p41-32bytes"
    settings.csrf_secret = "test-only-csrf-secret-p41-32bytes"
    settings.session_cookie_secure = False
    auth_rate_limiter.reset()
    reset_engine_cache()

    Base.metadata.create_all(bind=get_engine())
    with TestClient(app) as client:
        yield client

    reset_engine_cache()
    (
        settings.auth_enabled,
        settings.database_url,
        settings.session_secret,
        settings.csrf_secret,
        settings.session_cookie_secure,
    ) = orig


def _csrf(client: TestClient) -> dict[str, str]:
    return {CSRF_HEADER_NAME: client.cookies.get(CSRF_COOKIE_NAME, "")}


def test_mobile_normalization_and_identifier_detection():
    for raw in ("9876543210", "09876543210", "919876543210", "+919876543210", "+91 98765-43210"):
        assert normalize_indian_mobile(raw) == "+919876543210", f"failed for {raw}"
        assert detect_identifier_type(raw) == ("mobile", "+919876543210")

    for bad in ("12345", "5876543210", "987654321", "+19876543210", "abcdefghij", ""):
        assert normalize_indian_mobile(bad) is None, f"should reject {bad}"

    assert detect_identifier_type("Farmer@Example.COM") == ("email", "farmer@example.com")
    assert detect_identifier_type("not-valid") == ("invalid", None)


def test_email_and_mobile_auth_compatibility_and_hindi(auth_client_41: TestClient):
    c = auth_client_41

    # 1. Existing email-only user (no mobile number) can register and sign in normally
    r_old = c.post(
        "/api/auth/register",
        json={
            "full_name": "Legacy Email User",
            "email": "legacy@example.com",
            "password": "StrongFarm!2026",
            "confirm_password": "StrongFarm!2026",
            "preferred_language": "en",
            "accept_terms": True,
        },
    )
    assert r_old.status_code == 201
    assert r_old.json()["user"]["mobile_number"] is None
    assert r_old.json()["user"]["mobile_verified"] is False
    c.post("/api/auth/logout", headers=_csrf(c))

    assert c.post("/api/auth/login", json={"identifier": "legacy@example.com", "password": "StrongFarm!2026"}).status_code == 200
    c.post("/api/auth/logout", headers=_csrf(c))

    # 2. Invalid mobile rejected (400)
    bad_mob = c.post(
        "/api/auth/register",
        json={
            "full_name": "Bad Mob",
            "email": "badmob@example.com",
            "mobile_number": "1234567890",
            "password": "StrongFarm!2026",
            "confirm_password": "StrongFarm!2026",
            "preferred_language": "hi",
            "accept_terms": True,
        },
    )
    assert bad_mob.status_code == 400

    # 3. Register with Indian mobile + Hindi preference
    r_new = c.post(
        "/api/auth/register",
        json={
            "full_name": "Suresh Kale",
            "email": "suresh@example.com",
            "mobile_number": "98765 43210",
            "password": "StrongFarm!2026",
            "confirm_password": "StrongFarm!2026",
            "preferred_language": "hi",
            "accept_terms": True,
        },
    )
    assert r_new.status_code == 201
    user_data = r_new.json()["user"]
    assert user_data["mobile_number"] == "+919876543210"
    assert user_data["mobile_verified"] is False
    assert user_data["preferred_language"] == "hi"
    uid = user_data["id"]

    # Update saved location hierarchy & verify persisted
    loc_upd = c.patch(
        "/api/auth/me",
        json={
            "default_state": "Maharashtra",
            "default_district": "Kolhapur",
            "default_taluka": "Karvir",
            "default_locality": "Vadgaon",
            "default_lat": 16.705,
            "default_lon": 74.2433,
            "default_location_source": "manual",
        },
        headers=_csrf(c),
    )
    assert loc_upd.status_code == 200
    assert loc_upd.json()["user"]["default_district"] == "Kolhapur"
    assert loc_upd.json()["user"]["default_taluka"] == "Karvir"
    c.post("/api/auth/logout", headers=_csrf(c))

    # 4. Duplicate mobile in a different format rejected (409)
    dup_mob = c.post(
        "/api/auth/register",
        json={
            "full_name": "Duplicate Mobile",
            "email": "dup@example.com",
            "mobile_number": "+919876543210",
            "password": "StrongFarm!2026",
            "confirm_password": "StrongFarm!2026",
            "preferred_language": "mr",
            "accept_terms": True,
        },
    )
    assert dup_mob.status_code == 409

    # 5. Same account authenticates with email, 10-digit mobile, 91-prefix, and +91 E.164
    for ident in ("suresh@example.com", "9876543210", "919876543210", "+919876543210"):
        login_res = c.post("/api/auth/login", json={"identifier": ident, "password": "StrongFarm!2026"})
        assert login_res.status_code == 200, f"login failed for {ident}"
        assert login_res.json()["user"]["id"] == uid
        c.post("/api/auth/logout", headers=_csrf(c))

    # 6. Cross-user mobile takeover on PATCH /api/auth/me rejected (409)
    assert c.post("/api/auth/login", json={"identifier": "legacy@example.com", "password": "StrongFarm!2026"}).status_code == 200
    takeover = c.patch("/api/auth/me", json={"mobile_number": "9876543210"}, headers=_csrf(c))
    assert takeover.status_code == 409

    # Legacy user can add a distinct mobile number (explicitly unverified)
    add_mob = c.patch("/api/auth/me", json={"mobile_number": "9123456789"}, headers=_csrf(c))
    assert add_mob.status_code == 200
    assert add_mob.json()["user"]["mobile_number"] == "+919123456789"
    assert add_mob.json()["user"]["mobile_verified"] is False


@pytest.mark.anyio
async def test_gps_reverse_geocode_hierarchy_mismatch_and_failure():
    # 1. Valid Kolhapur reverse-geocode parses full hierarchy cleanly (never Nashik)
    mock_ok_resp = MagicMock()
    mock_ok_resp.status_code = 200
    mock_ok_resp.json.return_value = {
        "address": {
            "village": "Shiroli",
            "town": "Kolhapur",
            "county": "Karvir",
            "state_district": "Kolhapur",
            "state": "Maharashtra",
            "country": "India",
            "postcode": "416122",
        }
    }
    with patch("app.engines.weather.httpx.AsyncClient.get", new=AsyncMock(return_value=mock_ok_resp)):
        geo = await reverse_geocode_location(16.7050, 74.2433)
        assert geo["reverse_geocode_status"] == "ok"
        assert geo["matched_district"] == "Kolhapur"
        assert geo["location_hierarchy"]["locality"] == "Shiroli"
        assert geo["location_hierarchy"]["taluka"] == "Karvir"
        assert geo["location_hierarchy"]["state"] == "Maharashtra"
        assert geo["coordinates_preserved"] is True

    # 2. Contradicting reverse-geocode (e.g. Nashik returned for Kolhapur coords) is REJECTED as mismatch
    mock_bad_resp = MagicMock()
    mock_bad_resp.status_code = 200
    mock_bad_resp.json.return_value = {
        "address": {
            "city": "Nashik",
            "state_district": "Nashik",
            "state": "Maharashtra",
            "country": "India",
        }
    }
    with patch("app.engines.weather.httpx.AsyncClient.get", new=AsyncMock(return_value=mock_bad_resp)):
        geo_bad = await reverse_geocode_location(16.7050, 74.2433)
        assert geo_bad["reverse_geocode_status"] == "mismatch"
        assert geo_bad["matched_district"] is None
        assert geo_bad["coordinates_preserved"] is True
        assert geo_bad["latitude"] == 16.705

    # 3. Reverse-geocode HTTP error preserves exact coordinates and never fakes a confirmed district
    mock_err_resp = MagicMock()
    mock_err_resp.status_code = 503
    with patch("app.engines.weather.httpx.AsyncClient.get", new=AsyncMock(return_value=mock_err_resp)):
        geo_err = await _reverse_geocode_gps(21.1458, 79.0882)
        assert geo_err["status"] == "failed"
        assert geo_err["matched_district"] is None

    # 4. fetch_weather in GPS mode when reverse-geocode fails preserves exact coords & flags unverified
    mock_om_payload = {
        "latitude": 21.15,
        "longitude": 79.09,
        "timezone": "Asia/Kolkata",
        "current": {
            "temperature_2m": 31.2,
            "relative_humidity_2m": 44.0,
            "precipitation": 0.0,
            "weather_code": 1,
            "cloud_cover": 15.0,
            "surface_pressure": 1009.0,
            "wind_speed_10m": 9.0,
        },
        "daily": {
            "time": ["2026-12-26"],
            "temperature_2m_max": [33.0],
            "temperature_2m_min": [18.0],
            "precipitation_sum": [0.0],
            "precipitation_probability_max": [5.0],
            "weather_code": [1],
        },
    }
    with (
        patch("app.engines.weather._fetch_open_meteo_payload", new=AsyncMock(return_value=mock_om_payload)),
        patch(
            "app.engines.weather._reverse_geocode_gps",
            new=AsyncMock(return_value={"status": "failed", "label": None, "hierarchy": {}, "matched_district": None, "error": "timeout"}),
        ),
    ):
        w = await fetch_weather(latitude=21.1458, longitude=79.0882, mode="gps")
        assert w["reverse_geocode_status"] == "failed"
        assert w["district_match_method"] == "unverified_nearest"
        assert w["latitude"] == 21.1458
        assert w["longitude"] == 79.0882
        assert w["location_source"] == "gps"
        assert w["district"] != "Nashik"  # Must never silently substitute Nashik


def test_reverse_geocode_endpoint_validation_and_market_consistency():
    c = TestClient(app)
    assert c.get("/api/weather/reverse-geocode?lat=999&lon=74.0").status_code == 422
    assert c.get("/api/weather/reverse-geocode?lat=18.5&lon=250.0").status_code == 422

    # Market prices respect requested district consistently (Kolhapur != Nashik)
    mk = c.get("/api/market/prices?district=Kolhapur")
    assert mk.status_code == 200
    assert mk.json()["mandi"]["district"]["en"] == "Kolhapur"

    mn = c.get("/api/market/prices?district=Nagpur")
    assert mn.status_code == 200
    assert mn.json()["mandi"]["district"]["en"] == "Nagpur"


def test_i18n_three_way_parity_and_terminology_dictionary():
    i18n_dir = Path(__file__).resolve().parents[2] / "frontend" / "src" / "i18n"
    en = json.loads((i18n_dir / "en.json").read_text(encoding="utf-8"))
    mr = json.loads((i18n_dir / "mr.json").read_text(encoding="utf-8"))
    hi = json.loads((i18n_dir / "hi.json").read_text(encoding="utf-8"))

    def collect(obj, prefix=""):
        out = set()
        for k, v in obj.items():
            full = f"{prefix}.{k}" if prefix else k
            if isinstance(v, dict):
                out |= collect(v, full)
            else:
                out.add(full)
        return out

    en_k, mr_k, hi_k = collect(en), collect(mr), collect(hi)
    assert en_k == mr_k, f"EN vs MR diff: {en_k ^ mr_k}"
    assert en_k == hi_k, f"EN vs HI diff: {en_k ^ hi_k}"

    term_text = (i18n_dir / "terminology.js").read_text(encoding="utf-8")
    for key in (
        "soil_ph",
        "nitrogen",
        "phosphorus",
        "potassium",
        "irrigation",
        "humidity",
        "rainfall",
        "crop_suitability",
        "fertilizer",
    ):
        assert f"{key}:" in term_text, f"missing term {key} in terminology.js"
