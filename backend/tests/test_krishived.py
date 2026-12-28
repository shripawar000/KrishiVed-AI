from __future__ import annotations

import math
from fastapi.testclient import TestClient

from app.engines.fertilizer import calculate_fertilizer_plan
from app.engines.hydrology import calculate_water_management
from app.engines.recommender import get_crop_knowledge, get_model_metrics, get_rf_model, recommend_top_5
from app.main import app
from app.ml.xai_explainer import FEATURES, compute_tree_contributions

import numpy as np
import pandas as pd

client = TestClient(app)


def test_ml_model_metrics_and_shap_additivity():
    metrics = get_model_metrics()
    assert metrics["dataset_samples"] == 2200
    assert metrics["num_crops"] == 22
    assert metrics["model_comparison"]["Random Forest"]["test_accuracy"] >= 85.0

    rf = get_rf_model()
    x_vec = np.array([[42.0, 46.0, 38.0, 27.5, 72.0, 6.8, 580.0]])
    x_df = pd.DataFrame(x_vec, columns=FEATURES)
    probs = rf.predict_proba(x_df)[0]
    for idx in range(len(rf.classes_)):
        xai = compute_tree_contributions(rf, x_vec, idx)
        total = xai["base_probability_pct"] + sum(c["shap_pct"] for c in xai["feature_contributions"])
        assert math.isclose(total, probs[idx] * 100.0, abs_tol=0.15)


def test_fertilizer_stoichiometry_and_weather_alert():
    kb = get_crop_knowledge()
    soybean = kb["soybean"]

    base_input = {
        "nitrogen": 30.0,
        "phosphorus": 30.0,
        "potassium": 25.0,
        "land_area_acres": 2.0,
        "rain_probability_next_5d": 70.0,
        "forecast_rain_mm_5d": 25.0,
        "rain_expected_window": "3–5 days",
    }
    plan = calculate_fertilizer_plan(soybean, base_input)
    assert plan["smart_weather_alert"]["active"] is True
    assert "Do NOT apply chemical fertilizers" in plan["smart_weather_alert"]["message"]["en"]
    assert len(plan["products"]) == 3
    assert len(plan["application_schedule"]) == 3
    assert plan["total_farm_cost_inr"] == plan["total_cost_per_acre_inr"] * 2

    clear_input = {**base_input, "rain_probability_next_5d": 10.0, "forecast_rain_mm_5d": 0.0}
    clear_plan = calculate_fertilizer_plan(soybean, clear_input)
    assert clear_plan["smart_weather_alert"]["active"] is False


def test_hydrology_fao56_and_irrigation_methods():
    kb = get_crop_knowledge()
    cotton = kb["cotton"]
    farmer = {
        "land_area_acres": 2.0,
        "temperature": 29.0,
        "humidity": 68.0,
        "wind_speed_kmh": 11.0,
        "pressure_hpa": 1009.0,
        "cloud_cover_pct": 40.0,
        "rainfall_mm": 750.0,
        "irrigation_method": "Drip",
        "rain_expected_window": "3–5 days",
    }
    drip = calculate_water_management(cotton, farmer, "Drip")
    flood = calculate_water_management(cotton, farmer, "Flood")
    assert drip["seasonal_requirement_mm"] > 0
    assert drip["daily_average_liters_per_acre"] > 0
    assert drip["weekly_requirement_liters_per_acre"] == drip["daily_average_liters_per_acre"] * 7
    assert flood["irrigation_planner"]["cost_breakdown"]["total_per_acre_inr"] > drip["irrigation_planner"]["cost_breakdown"]["total_per_acre_inr"]


def test_api_endpoints_end_to_end():
    res_health = client.get("/api/health")
    assert res_health.status_code == 200

    res_districts = client.get("/api/weather/districts")
    assert res_districts.status_code == 200
    assert len(res_districts.json()["districts"]) >= 10

    payload = {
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
    res_rec = client.post("/api/recommend", json=payload)
    assert res_rec.status_code == 200
    top_crops = res_rec.json()["top_crops"]
    assert len(top_crops) == 5

    first_crop = top_crops[0]["crop_key"]
    res_adv = client.post(f"/api/advisory/{first_crop}", json=payload)
    assert res_adv.status_code == 200
    adv = res_adv.json()
    for key in [
        "crop_timeline",
        "suitability_analysis",
        "water_management",
        "fertilizer_intelligence",
        "market_intelligence",
        "crop_advantages",
        "risks_and_limitations",
    ]:
        assert key in adv
    assert "net_profit_omission_note" in adv["market_intelligence"]
    assert "net_profit" not in adv["market_intelligence"]

    res_schemes = client.get("/api/schemes")
    assert res_schemes.status_code == 200
    schemes_list = res_schemes.json()["schemes"]
    assert len(schemes_list) >= 4
    pm_kisan = next(s for s in schemes_list if s["id"] == "pm-kisan")
    assert pm_kisan["portal_url"].startswith("https://pmkisan.gov.in/")
    assert pm_kisan.get("secondary_portal_url")

    res_loans = client.get("/api/loans")
    assert res_loans.status_code == 200
    assert len(res_loans.json()["loan_types"]) == 2


def test_i18n_en_mr_key_parity():
    import json
    from pathlib import Path

    i18n_dir = Path(__file__).resolve().parents[2] / "frontend" / "src" / "i18n"
    en = json.loads((i18n_dir / "en.json").read_text(encoding="utf-8"))
    mr = json.loads((i18n_dir / "mr.json").read_text(encoding="utf-8"))

    def collect_keys(obj, prefix=""):
        keys = set()
        for k, v in obj.items():
            full = f"{prefix}.{k}" if prefix else k
            if isinstance(v, dict):
                keys |= collect_keys(v, full)
            else:
                keys.add(full)
        return keys

    assert collect_keys(en) == collect_keys(mr)


def test_maharashtra_districts_gps_and_distinct_weather():
    res_dist = client.get("/api/weather/districts")
    assert res_dist.status_code == 200
    districts = res_dist.json()["districts"]
    assert len(districts) == 36

    # Verify selecting distinct districts resolves distinct coordinates and distinct weather
    pune = client.get("/api/weather/current?district=Pune&season=Kharif&mode=district")
    nagpur = client.get("/api/weather/current?district=Nagpur&season=Kharif&mode=district")
    kolhapur = client.get("/api/weather/current?district=Kolhapur&season=Kharif&mode=district")
    assert pune.status_code == 200
    assert nagpur.status_code == 200
    assert kolhapur.status_code == 200

    pw, nw, kw = pune.json(), nagpur.json(), kolhapur.json()
    assert pw["district"] == "Pune"
    assert nw["district"] == "Nagpur"
    assert kw["district"] == "Kolhapur"
    assert pw["latitude"] != nw["latitude"]
    assert nw["latitude"] != kw["latitude"]
    assert len({pw["temperature"], nw["temperature"], kw["temperature"]}) >= 2
    assert len(pw["daily_forecast"]) == 7

    # Verify GPS mode preserves exact coordinates and does not snap to Pune
    gps = client.get("/api/weather/current?lat=20.9320&lon=77.7523&season=Kharif&mode=gps")
    assert gps.status_code == 200
    gw = gps.json()
    assert gw["location_mode"] == "gps"
    assert gw["district"] == "Amravati"
    assert math.isclose(gw["latitude"], 20.932, abs_tol=0.01)

    # Verify Hingoli District mode, Kalamnuri/Hingoli GPS coordinates, and prefix/suffix normalization
    hingoli = client.get("/api/weather/current?district=Hingoli&season=Kharif&mode=district")
    assert hingoli.status_code == 200
    assert hingoli.json()["district"] == "Hingoli"

    hingoli_gps = client.get("/api/weather/current?lat=19.6797&lon=77.3347&season=Kharif&mode=gps")
    assert hingoli_gps.status_code == 200
    assert hingoli_gps.json()["location_mode"] == "gps"
    assert hingoli_gps.json()["district"] == "Hingoli"

    from app.engines.weather import find_district_by_name

    assert find_district_by_name("Dist. Hingoli")["district"] == "Hingoli"
    assert find_district_by_name("Hingoli district")["district"] == "Hingoli"

    # Verify alias resolution and invalid district rejection
    alias = client.get("/api/weather/current?district=Aurangabad&mode=district")
    assert alias.status_code == 200
    assert alias.json()["district"] == "Chhatrapati Sambhajinagar"

    bad = client.get("/api/weather/current?district=NonExistentDistrict&mode=district")
    assert bad.status_code == 400


def test_phase1_security_contracts_and_condition_aware_advisory():
    # Health endpoint exposes honest guest-mode / auth metadata without secrets
    health = client.get("/api/health").json()
    assert health["status"] == "ok"
    assert "auth_enabled" in health
    assert "database_configured" in health
    assert "guest_mode" in health

    # CORS allowlist does not combine wildcard "*" with credentials
    from app.config import settings
    assert "*" not in settings.cors_origins

    # Invalid query params are rejected with HTTP 422
    bad_season = client.get("/api/weather/current?district=Pune&season=InvalidSeason&mode=district")
    assert bad_season.status_code == 422

    payload = {
        "district": "Pune",
        "temperature": 38.0,  # Intentionally extreme for cool-season wheat
        "humidity": 30.0,
        "rainfall_mm": 150.0,
        "wind_speed_kmh": 11.5,
        "pressure_hpa": 1009.0,
        "cloud_cover_pct": 20.0,
        "weather_condition": "Clear Sky",
        "rain_expected_window": "No rain",
        "rain_probability_next_5d": 10.0,
        "forecast_rain_mm_5d": 0.0,
        "land_area_acres": 2.0,
        "soil_type": "Lateritic",
        "ph": 5.0,  # Outside wheat's optimal 6.2-7.8
        "nitrogen": 20.0,
        "phosphorus": 20.0,
        "potassium": 20.0,
        "water_availability": "Low",
        "water_source": "Purely Rainfed",
        "irrigation_method": "Flood",
        "season": "Summer",
        "budget_inr": 25000.0,
    }
    bad_irr = client.post("/api/advisory/wheat?irrigation_method_override=Invalid", json=payload)
    assert bad_irr.status_code == 422

    adv = client.post("/api/advisory/wheat", json=payload)
    assert adv.status_code == 200
    data = adv.json()
    adv_map = {a["key"]: a for a in data["crop_advantages"]}
    assert adv_map["soil_chemistry"]["status"] == "caution"
    assert adv_map["climatic_resilience"]["status"] == "caution"

    # Suitability matches recommender score_single_crop exactly even outside Top 5
    from app.engines.recommender import score_single_crop
    direct = score_single_crop("wheat", payload)
    assert data["suitability_analysis"]["suitability_pct"] == direct["recommendation_fit_score"]
    assert data["suitability_analysis"]["recommendation_fit_score"] == direct["recommendation_fit_score"]
    assert data["suitability_analysis"]["attribution_method"] == "saabas-tree-path"

    # Water rationale flags low water for water-intensive rice as caution
    rice_adv = client.post("/api/advisory/rice", json=payload).json()
    water_reason = next(r for r in rice_adv["suitability_analysis"]["reasons"] if "Water" in r["axis"]["en"])
    assert water_reason["status"] == "caution"

    # Crops catalog and market overview endpoints
    crops_res = client.get("/api/crops")
    assert crops_res.status_code == 200
    assert crops_res.json()["total"] == 22

    mkt_res = client.get("/api/market/prices?district=Pune")
    assert mkt_res.status_code == 200
    mkt_json = mkt_res.json()
    assert mkt_json["mandi"]["synthetic_dataset"] is True
    assert len(mkt_json["prices"]) == 22


def test_phase2_v1_crop_analysis_workflow_and_missing_data():
    from unittest.mock import AsyncMock, patch

    # 1. All 22 crops searchable in EN and MR + fuzzy matching
    all_res = client.get("/api/v1/crops")
    assert all_res.status_code == 200
    crops = all_res.json()["crops"]
    assert all_res.json()["total"] == 22

    fuzzy_res = client.get("/api/v1/crops?q=soyb")
    assert fuzzy_res.status_code == 200
    assert any(c["crop_key"] == "soybean" for c in fuzzy_res.json()["crops"])

    mr_res = client.get("/api/v1/crops?q=सोयाबीन")
    assert mr_res.status_code == 200
    assert any(c["crop_key"] == "soybean" for c in mr_res.json()["crops"])

    # 2. Missing soil test data must NOT fabricate N/P/K/pH or fertilizer dosages or farm totals
    minimal_payload = {
        "crop_key": "cotton",
        "district": "Nagpur",
        "season": "Kharif",
        "soil_type": "Deep Black (Regur)",
        "water_availability": "Moderate",
        "irrigation_method": "Drip",
    }
    res_min = client.post("/api/v1/analysis", json=minimal_payload)
    assert res_min.status_code == 200
    report = res_min.json()
    for section in [
        "crop_overview",
        "crop_suitability",
        "soil_analysis",
        "irrigation_recommendations",
        "fertilizer_suggestions",
        "weather_advisory",
        "market_information",
        "government_schemes",
        "action_plan",
    ]:
        assert section in report
    assert report["crop_suitability"]["score_basis"] == "context-only-missing-soil-features"
    assert report["crop_suitability"]["ml_probability_pct"] is None
    assert report["soil_analysis"]["has_complete_soil_test"] is False
    assert set(report["soil_analysis"]["missing_fields"]) == {"ph", "N", "P", "K"}
    assert report["fertilizer_suggestions"]["available"] is False
    assert report["fertilizer_suggestions"]["status"] == "needs_soil_test"
    assert report["market_information"]["data_status"] in ("live", "synthetic-reference")
    if report["market_information"]["available"] and report["market_information"]["data_status"] == "synthetic-reference":
        assert report["market_information"]["details"]["estimated_gross_revenue"] is None

    # 3. Complete soil data runs RF once and emits Saabas attribution + fertilizer plan
    full_payload = {
        **minimal_payload,
        "land_area_acres": 2.5,
        "ph": 6.8,
        "nitrogen": 85.0,
        "phosphorus": 45.0,
        "potassium": 42.0,
    }
    res_full = client.post("/api/v1/analysis", json=full_payload)
    assert res_full.status_code == 200
    full = res_full.json()
    assert full["crop_suitability"]["score_basis"] == "ml-and-context"
    assert full["crop_suitability"]["ml_probability_pct"] is not None
    assert full["crop_suitability"]["attribution"]["attribution_method"] == "saabas-tree-path"
    assert full["soil_analysis"]["has_complete_soil_test"] is True
    assert full["fertilizer_suggestions"]["available"] is True

    # 4. Every supported crop key succeeds on /api/v1/analysis
    for c in crops:
        r = client.post("/api/v1/analysis", json={**minimal_payload, "crop_key": c["crop_key"]})
        assert r.status_code == 200, f"Failed for {c['crop_key']}"

    # 5. Unknown crop & invalid validation
    assert client.post("/api/v1/analysis", json={**minimal_payload, "crop_key": "dragonfruit"}).status_code == 404
    assert client.post("/api/v1/analysis", json={**minimal_payload, "ph": 12.0}).status_code == 422

    # 6. External weather API failure degrades cleanly without crashing
    with patch("app.engines.crop_analysis.fetch_weather", new=AsyncMock(side_effect=RuntimeError("weather down"))):
        res_down = client.post("/api/v1/analysis", json=minimal_payload)
        assert res_down.status_code == 200
        down = res_down.json()
        assert down["weather_advisory"]["available"] is False
        assert down["weather_advisory"]["data_status"] == "unavailable"
        assert down["irrigation_recommendations"]["available"] is False

    # 7. Compare endpoint enforces 2-3 crops and excludes unsupported yield/revenue
    cmp_bad = client.post("/api/v1/compare", json={**minimal_payload, "crop_keys": ["soybean"]})
    assert cmp_bad.status_code == 422
    cmp_bad4 = client.post("/api/v1/compare", json={**minimal_payload, "crop_keys": ["soybean", "cotton", "wheat", "rice"]})
    assert cmp_bad4.status_code == 422
    cmp_ok = client.post("/api/v1/compare", json={
        "crop_keys": ["soybean", "cotton", "rice"],
        "district": "Pune",
        "season": "Kharif",
        "soil_type": "Medium Black",
        "water_availability": "Moderate",
        "irrigation_method": "Drip",
    })
    assert cmp_ok.status_code == 200
    cmp_data = cmp_ok.json()
    assert len(cmp_data["comparisons"]) == 3
    for row in cmp_data["comparisons"]:
        assert "revenue_min_inr" not in row
        assert "yield_q_acre" not in row


def test_phase4_market_mandi_filter_and_weather_timezone():
    mandis_res = client.get("/api/market/mandis")
    assert mandis_res.status_code == 200
    mandis = mandis_res.json()["mandis"]
    assert len(mandis) == 16

    nagpur_res = client.get("/api/market/prices?mandi_id=apmc-nagpur")
    assert nagpur_res.status_code == 200
    nm = nagpur_res.json()
    assert nm["mandi"]["id"] == "apmc-nagpur"
    assert nm["mandi"]["synthetic_dataset"] is True
    assert nm["prices"][0]["forecast_horizon_months"] == 3
    assert len(nm["prices"][0]["forecast_target_period"]) == 7

    wx_res = client.get("/api/weather/current?district=Pune&season=Kharif&mode=district")
    assert wx_res.status_code == 200
    assert wx_res.json()["timezone"] == "Asia/Kolkata"




