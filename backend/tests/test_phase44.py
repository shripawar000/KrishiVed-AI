from __future__ import annotations

import re
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")

FULL_ANALYSIS_INPUT = {
    "crop_key": "soybean",
    "district": "Pune",
    "latitude": 18.5204,
    "longitude": 73.8567,
    "season": "Kharif",
    "soil_type": "Medium Black",
    "water_availability": "Moderate",
    "irrigation_method": "Drip",
    "land_area_acres": 2.5,
    "ph": 6.8,
    "nitrogen": 42.0,
    "phosphorus": 46.0,
    "potassium": 38.0,
}


def test_phase44_complete_hindi_secondary_crop_analysis_localization():
    res = client.post("/api/v1/analysis", json=FULL_ANALYSIS_INPUT)
    assert res.status_code == 200
    r = res.json()

    # 1. Overview description in Hindi
    assert _DEVANAGARI_RE.search(r["crop_overview"]["description"]["hi"])

    # 2. Soil analysis labels, notes, and source_note in Hindi
    soil = r["soil_analysis"]
    assert _DEVANAGARI_RE.search(soil["source_note"]["hi"])
    assert _DEVANAGARI_RE.search(soil["soil_type_hi"])
    for param in soil["parameters"]:
        assert _DEVANAGARI_RE.search(param["label"]["hi"]), param
        assert _DEVANAGARI_RE.search(param["note"]["hi"]), param

    # 3. Irrigation estimate note in Hindi (when weather available)
    irr = r["irrigation_recommendations"]
    if irr["available"]:
        assert _DEVANAGARI_RE.search(irr["estimate_note"]["hi"])
    else:
        assert _DEVANAGARI_RE.search(irr["reason"]["hi"])

    # 4. Fertilizer products, schedule, organic options, smart weather alert & note in Hindi
    fert = r["fertilizer_suggestions"]
    assert _DEVANAGARI_RE.search(fert["note"]["hi"])
    assert fert["available"] is True
    plan = fert["plan"]
    assert _DEVANAGARI_RE.search(plan["smart_weather_alert"]["message"]["hi"])
    for prod in plan["products"]:
        assert _DEVANAGARI_RE.search(prod["name"]["hi"])
        assert _DEVANAGARI_RE.search(prod["purpose"]["hi"])
    for step in plan["application_schedule"]:
        assert _DEVANAGARI_RE.search(step["title"]["hi"])
        assert _DEVANAGARI_RE.search(step["timing"]["hi"])
    for org in plan["organic_options"]:
        assert _DEVANAGARI_RE.search(org["name"]["hi"])
        assert _DEVANAGARI_RE.search(org["benefit"]["hi"])

    # 5. Market disclosure in Hindi
    if r["market_information"]["available"]:
        assert _DEVANAGARI_RE.search(r["market_information"]["disclosure"]["hi"])

    # 6. Government schemes relevance notes & disclaimers in Hindi
    for s in r["government_schemes"]:
        assert _DEVANAGARI_RE.search(s["relevance_note"]["hi"])
        assert _DEVANAGARI_RE.search(s["eligibility_disclaimer"]["hi"])

    # 7. Action plan titles & details in Hindi
    assert len(r["action_plan"]) >= 3
    for act in r["action_plan"]:
        assert _DEVANAGARI_RE.search(act["title"]["hi"]), act
        assert _DEVANAGARI_RE.search(act["detail"]["hi"]), act


def test_phase44_api_scoring_field_compatibility_and_openapi():
    # 1. OpenAPI schema documents canonical, deprecated legacy, context, and RF vote-share fields accurately
    openapi = client.get("/openapi.json").json()
    card_props = openapi["components"]["schemas"]["CropRankCard"]["properties"]
    assert "recommendation_fit_score" in card_props
    assert "CANONICAL" in card_props["recommendation_fit_score"]["description"]
    assert card_props["suitability_pct"].get("deprecated") is True
    assert "LEGACY ALIAS" in card_props["suitability_pct"]["description"]
    assert "contextual_suitability_pct" in card_props
    assert "vote share" in card_props["ml_probability_pct"]["description"].lower()

    # 2. /api/recommend returns consistent canonical & alias metrics
    rec = client.post(
        "/api/recommend",
        json={
            "district": "Pune",
            "temperature": 27.6,
            "humidity": 74.0,
            "rainfall_mm": 720.0,
            "land_area_acres": 2.0,
            "soil_type": "Medium Black",
            "ph": 6.8,
            "nitrogen": 42.0,
            "phosphorus": 46.0,
            "potassium": 38.0,
            "water_availability": "Moderate",
            "irrigation_method": "Drip",
            "season": "Kharif",
        },
    )
    assert rec.status_code == 200
    for c in rec.json()["top_crops"]:
        assert c["recommendation_fit_score"] == c["suitability_pct"]
        assert c["contextual_suitability_pct"] == c["context_score_pct"]
        assert 0.0 <= c["ml_probability_pct"] <= 100.0
        assert c["recommendation_fit_score"] != c["context_score_pct"] or c["ml_probability_pct"] == c["context_score_pct"]

    # 3. /api/v1/analysis returns identical canonical & alias fields
    an = client.post("/api/v1/analysis", json=FULL_ANALYSIS_INPUT).json()["crop_suitability"]
    assert an["recommendation_fit_score"] == an["suitability_pct"]
    assert an["contextual_suitability_pct"] == an["context_score_pct"]

    # 4. /api/advisory/{crop_key} returns identical canonical & alias fields
    adv = client.post(
        "/api/advisory/soybean",
        json={
            "district": "Pune",
            "temperature": 27.6,
            "humidity": 74.0,
            "rainfall_mm": 720.0,
            "land_area_acres": 2.0,
            "soil_type": "Medium Black",
            "ph": 6.8,
            "nitrogen": 42.0,
            "phosphorus": 46.0,
            "potassium": 38.0,
            "water_availability": "Moderate",
            "irrigation_method": "Drip",
            "season": "Kharif",
        },
    ).json()["suitability_analysis"]
    assert adv["recommendation_fit_score"] == adv["suitability_pct"]
    assert adv["contextual_suitability_pct"] == adv["context_score_pct"]


def test_phase44_deployment_readiness_docs_exist():
    root = Path(__file__).resolve().parents[2]
    for rel in (
        "docker-compose.test.yml",
        "docs/PHASE_4_4_API_SCORING_COMPATIBILITY.md",
        "docs/PHASE_4_4_POSTGRESQL_TESTING.md",
        "docs/PHASE_4_4_REDIS_TESTING.md",
        "docs/PHASE_4_4_SMS_CONFIGURATION.md",
        "docs/PHASE_4_4_REAL_DEVICE_GPS_TESTING.md",
    ):
        assert (root / rel).exists(), f"Missing deliverable: {rel}"
