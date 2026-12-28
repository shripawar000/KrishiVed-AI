from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from app.core.crop_i18n import get_crop_names_map
from app.core.otp import get_otp_provider
from app.core.security import RATE_LIMIT_POLICIES, SlidingWindowRateLimiter
from app.db.base import Base
from app.db import models  # noqa: F401
from app.engines.recommender import get_crop_knowledge
from app.main import app

client = TestClient(app)


def test_all_22_crops_have_trilingual_en_mr_hi_translations():
    kb = get_crop_knowledge()
    names = get_crop_names_map()
    assert len(kb) == 22
    assert set(names.keys()) == set(kb.keys())
    for k, entry in names.items():
        for lang in ("en", "mr", "hi"):
            assert entry.get(lang) and entry[lang].strip(), f"Missing {lang} name for {k}"

    # Verify frontend resource file contains all 22 keys
    js_path = Path(__file__).resolve().parents[2] / "frontend" / "src" / "i18n" / "cropNames.js"
    js_text = js_path.read_text(encoding="utf-8")
    for k, entry in names.items():
        assert f"{k}:" in js_text, f"Missing {k} in cropNames.js"
        assert entry["hi"] in js_text, f"Missing Hindi name {entry['hi']} in cropNames.js"


def test_hindi_crop_search_and_localized_api_responses():
    # Hindi query matches stable crop_key
    for q, expected_key in (
        ("मूंगफली", "groundnut"),
        ("गन्ना", "sugarcane"),
        ("गेहूं", "wheat"),
        ("कपास", "cotton"),
    ):
        res = client.get("/api/v1/crops", params={"q": q})
        assert res.status_code == 200
        assert res.json()["crops"][0]["crop_key"] == expected_key
        assert res.json()["crops"][0]["name"]["hi"]

    crops_res = client.get("/api/crops").json()
    assert crops_res["total"] == 22
    assert all(c["name"].get("hi") for c in crops_res["crops"])

    mkt_res = client.get("/api/market/prices?district=Pune").json()
    assert len(mkt_res["prices"]) == 22
    assert all(p["name"].get("hi") for p in mkt_res["prices"])


def test_core_top5_model_recommendation_and_exact_analysis_handoff():
    payload = {
        "district": "Pune",
        "latitude": 18.5204,
        "longitude": 73.8567,
        "temperature": 27.6,
        "humidity": 74.0,
        "rainfall_mm": 720.0,
        "current_rain_mm": 0.0,
        "wind_speed_kmh": 11.2,
        "pressure_hpa": 1009.0,
        "cloud_cover_pct": 40.0,
        "weather_condition": "Partly Cloudy",
        "rain_expected_window": "No significant rain expected in the next 7 days",
        "rain_probability_next_5d": 20.0,
        "forecast_rain_mm_5d": 0.0,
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
    res = client.post("/api/recommend", json=payload)
    assert res.status_code == 200
    data = res.json()
    top5 = data["top_crops"]
    assert len(top5) == 5
    keys = [c["crop_key"] for c in top5]
    assert len(set(keys)) == 5  # 5 distinct crops
    assert [c["rank"] for c in top5] == [1, 2, 3, 4, 5]
    # Sorted descending by suitability_pct
    assert all(top5[i]["suitability_pct"] >= top5[i + 1]["suitability_pct"] for i in range(4))

    for c in top5:
        assert c["name"]["en"] and c["name"]["mr"] and c["name"]["hi"]
        assert 0.0 <= c["ml_probability_pct"] <= 100.0
        assert 0.0 <= c["context_score_pct"] <= 100.0
        assert c["risk_level"].get("hi")
        assert isinstance(c["supporting_factors"], list)
        assert isinstance(c["cautions"], list)

    # Selecting recommended crop #2 must preserve that exact crop in /api/v1/analysis
    chosen = top5[1]["crop_key"]
    an_res = client.post(
        "/api/v1/analysis",
        json={
            "crop_key": chosen,
            "district": payload["district"],
            "latitude": payload["latitude"],
            "longitude": payload["longitude"],
            "season": payload["season"],
            "soil_type": payload["soil_type"],
            "water_availability": payload["water_availability"],
            "irrigation_method": payload["irrigation_method"],
            "land_area_acres": payload["land_area_acres"],
            "ph": payload["ph"],
            "nitrogen": payload["nitrogen"],
            "phosphorus": payload["phosphorus"],
            "potassium": payload["potassium"],
        },
    )
    assert an_res.status_code == 200
    an = an_res.json()
    assert an["crop_overview"]["crop_key"] == chosen
    assert an["crop_overview"]["name"]["hi"] == top5[1]["name"]["hi"]


def test_rate_limiter_limits_expiry_and_concurrency():
    assert set(("register", "login_ip", "login_id", "password_change", "otp_request", "otp_verify")) <= set(
        RATE_LIMIT_POLICIES.keys()
    )
    rl = SlidingWindowRateLimiter()
    assert rl.check_and_record("k1", max_attempts=2, window_seconds=1) is True
    assert rl.check_and_record("k1", max_attempts=2, window_seconds=1) is True
    assert rl.check_and_record("k1", max_attempts=2, window_seconds=1) is False
    time.sleep(1.05)
    assert rl.check_and_record("k1", max_attempts=2, window_seconds=1) is True

    # Concurrent request check
    rl_conc = SlidingWindowRateLimiter()
    allowed = []
    lock = threading.Lock()

    def hit():
        ok = rl_conc.check_and_record("shared", max_attempts=5, window_seconds=10)
        with lock:
            allowed.append(ok)

    threads = [threading.Thread(target=hit) for _ in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert allowed.count(True) == 5
    assert allowed.count(False) == 15


def test_otp_provider_honest_unconfigured_and_health_metadata():
    otp = get_otp_provider()
    assert otp.is_configured is False
    res = otp.send_otp("+919876543210", "123456")
    assert res.configured is False
    assert res.sent is False
    assert "123456" not in res.reason

    h = client.get("/api/health").json()
    assert h["rate_limit_backend"] in ("memory", "redis")
    assert h["sms_otp_configured"] is False


def test_postgresql_ddl_static_compilation():
    pg_dialect = postgresql.dialect()
    ddls = [str(CreateTable(t).compile(dialect=pg_dialect)) for t in Base.metadata.sorted_tables]
    combined = "\n".join(ddls)
    for required in (
        "CREATE TABLE users",
        "CREATE TABLE farms",
        "CREATE TABLE sessions",
        "CREATE TABLE saved_reports",
        "mobile_number VARCHAR(16)",
        "mobile_verified BOOLEAN NOT NULL",
        "ck_users_language",
        "ck_users_loc_source",
        "ON DELETE CASCADE",
        "ON DELETE SET NULL",
        "TIMESTAMP WITH TIME ZONE",
        "JSON NOT NULL",
    ):
        assert required in combined, f"Missing Postgres DDL fragment: {required}"
