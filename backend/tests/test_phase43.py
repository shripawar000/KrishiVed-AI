from __future__ import annotations

import math
import re

from fastapi.testclient import TestClient

from app.engines.recommender import (
    CONTEXT_FIT_WEIGHT,
    MODEL_VOTE_WEIGHT,
    get_crop_knowledge,
    recommend_top_5,
    score_all_crops,
    score_single_crop,
)
from app.main import app
from app.ml.xai_explainer import FEATURE_LABELS, SAABAS_ATTRIBUTION_NOTE

client = TestClient(app)

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")

BASE_INPUT = {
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


def test_linear_fit_score_formula_and_no_inflation():
    res = client.post("/api/recommend", json=BASE_INPUT)
    assert res.status_code == 200
    data = res.json()
    top5 = data["top_crops"]
    formula = data["model_info"]["scoring_formula"]
    assert formula["name"] == "Recommendation Fit Score"
    assert formula["model_vote_weight"] == MODEL_VOTE_WEIGHT
    assert formula["context_fit_weight"] == CONTEXT_FIT_WEIGHT
    assert "NOT a calibrated real-world probability" in formula["note"]

    for c in top5:
        expected = round(MODEL_VOTE_WEIGHT * c["ml_probability_pct"] + CONTEXT_FIT_WEIGHT * c["context_score_pct"], 1)
        assert math.isclose(c["recommendation_fit_score"], expected, abs_tol=0.11), (
            f"{c['crop_key']}: expected {expected}, got {c['recommendation_fit_score']}"
        )
        assert c["suitability_pct"] == c["recommendation_fit_score"]
        # Verify old inflated 98% bug is gone when RF vote share is < 90%
        if c["ml_probability_pct"] < 80:
            assert c["recommendation_fit_score"] < 95.0

    # Deterministic descending ranking
    for i in range(4):
        assert top5[i]["recommendation_fit_score"] >= top5[i + 1]["recommendation_fit_score"]


def test_all_22_crops_single_score_parity_and_top5_handoff():
    kb = get_crop_knowledge()
    all_scored = {row["crop_key"]: row for row in score_all_crops(BASE_INPUT)}
    assert len(all_scored) == 22

    for crop_key in kb:
        single = score_single_crop(crop_key, BASE_INPUT)
        assert single is not None
        assert single["ml_prob_pct"] == all_scored[crop_key]["ml_prob_pct"]
        assert single["context_pct"] == all_scored[crop_key]["context_pct"]
        assert single["recommendation_fit_score"] == all_scored[crop_key]["recommendation_fit_score"]

    # Every one of the Top 5 cards hands off cleanly into /api/v1/analysis with exact crop_key preserved
    top5 = recommend_top_5(BASE_INPUT)["top_crops"]
    assert len(top5) == 5
    assert len({c["crop_key"] for c in top5}) == 5
    for c in top5:
        an_res = client.post(
            "/api/v1/analysis",
            json={
                "crop_key": c["crop_key"],
                "district": BASE_INPUT["district"],
                "latitude": BASE_INPUT["latitude"],
                "longitude": BASE_INPUT["longitude"],
                "season": BASE_INPUT["season"],
                "soil_type": BASE_INPUT["soil_type"],
                "water_availability": BASE_INPUT["water_availability"],
                "irrigation_method": BASE_INPUT["irrigation_method"],
                "land_area_acres": BASE_INPUT["land_area_acres"],
                "ph": BASE_INPUT["ph"],
                "nitrogen": BASE_INPUT["nitrogen"],
                "phosphorus": BASE_INPUT["phosphorus"],
                "potassium": BASE_INPUT["potassium"],
            },
        )
        assert an_res.status_code == 200
        an = an_res.json()
        assert an["crop_overview"]["crop_key"] == c["crop_key"]
        assert an["crop_suitability"]["ml_probability_pct"] == c["ml_probability_pct"]
        assert _DEVANAGARI_RE.search(an["crop_suitability"]["category"]["hi"])
        for sup in an["crop_suitability"]["supporting_factors"]:
            assert sup.get("hi") and _DEVANAGARI_RE.search(sup["hi"]), f"Missing Hindi supporting text: {sup}"
        for cau in an["crop_suitability"]["limitations_and_cautions"]:
            assert cau.get("hi") and _DEVANAGARI_RE.search(cau["hi"]), f"Missing Hindi caution text: {cau}"
        assert _DEVANAGARI_RE.search(an["crop_suitability"]["score_explanation"]["hi"])


def test_hindi_dynamic_xai_localization_complete():
    assert _DEVANAGARI_RE.search(SAABAS_ATTRIBUTION_NOTE["hi"])
    for feat, lbl in FEATURE_LABELS.items():
        assert lbl.get("hi") and _DEVANAGARI_RE.search(lbl["hi"]), f"Missing Hindi label for {feat}"

    # Check both optimal and caution cases (Rabi + Summer extremes force caution sentences!)
    for inp in (
        BASE_INPUT,
        {**BASE_INPUT, "season": "Summer", "temperature": 40.0, "ph": 5.0, "water_availability": "Low"},
    ):
        top5 = recommend_top_5(inp)["top_crops"]
        for c in top5:
            assert c["short_reason"].get("hi") and _DEVANAGARI_RE.search(c["short_reason"]["hi"]), (
                f"Missing Hindi short_reason for {c['crop_key']}: {c['short_reason']}"
            )
            for sup in c["supporting_factors"]:
                assert sup.get("hi") and _DEVANAGARI_RE.search(sup["hi"])
            for cau in c["cautions"]:
                assert cau.get("hi") and _DEVANAGARI_RE.search(cau["hi"])


def test_recommend_boundary_and_invalid_inputs():
    assert client.post("/api/recommend", json={**BASE_INPUT, "ph": 12.0}).status_code == 422
    assert client.post("/api/recommend", json={**BASE_INPUT, "rainfall_mm": -10}).status_code == 422
    assert client.post("/api/recommend", json={**BASE_INPUT, "nitrogen": -5}).status_code == 422
    assert client.post("/api/recommend", json={**BASE_INPUT, "land_area_acres": 0}).status_code == 422
    assert (
        client.post(
            "/api/v1/analysis",
            json={
                "crop_key": "nonexistent_crop",
                "season": "Kharif",
                "soil_type": "Medium Black",
                "water_availability": "Moderate",
                "irrigation_method": "Drip",
            },
        ).status_code
        == 404
    )
