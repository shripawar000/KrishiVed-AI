"""
Phase 5.2 verification tests:
- Evidence-based Out-of-Distribution (OOD) detection against actual crop_recommendation.csv ranges
- Exact pre-5.2 vs post-5.2 prediction/score/ranking preservation on baseline input
- Backward-compatible API ood_warning schema on /api/recommend, /api/advisory/{crop_key}, /api/v1/analysis
- Complete Hindi overlay coverage (months, timeline stages, schemes, 36 districts, 22 crops, market, advisory)
- Missing input safety (no fabricated defaults) and zero mutation of user inputs
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient

from app.core.crop_i18n import (
    enrich_months,
    enrich_scheme_name,
    enrich_timeline,
    get_crop_names_map,
    get_district_hi,
    get_hindi_overlays,
)
from app.engines.recommender import get_crop_knowledge, recommend_top_5
from app.main import app
from app.ml.ood_detector import detect_ood_inputs, get_observed_training_ranges
from app.ml.xai_explainer import FEATURES

ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "backend" / "app" / "data"
DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")

client = TestClient(app)

BASELINE_INPUT = {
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


def test_ood_ranges_match_actual_training_csv_exactly():
    df = pd.read_csv(DATA_DIR / "crop_recommendation.csv", usecols=FEATURES)
    ranges = get_observed_training_ranges()
    assert set(ranges.keys()) == set(FEATURES)
    for feat in FEATURES:
        lo, hi = ranges[feat]
        assert lo == round(float(df[feat].min()), 2)
        assert hi == round(float(df[feat].max()), 2)


def test_ood_detection_normal_boundaries_single_multiple_missing_and_invalid():
    ranges = get_observed_training_ranges()

    # 1. Input entirely within training ranges -> is_ood False
    normal = detect_ood_inputs(BASELINE_INPUT)
    assert normal["is_ood"] is False
    assert normal["warning_code"] is None
    assert normal["checked_features"] == 7
    assert normal["affected_features"] == []
    assert normal["warning_message"] is None

    # 2. Exact min boundaries -> NOT OOD
    min_bound = {
        "nitrogen": ranges["N"][0],
        "phosphorus": ranges["P"][0],
        "potassium": ranges["K"][0],
        "temperature": ranges["temperature"][0],
        "humidity": ranges["humidity"][0],
        "ph": ranges["ph"][0],
        "rainfall_mm": ranges["rainfall"][0],
    }
    res_min = detect_ood_inputs(min_bound)
    assert res_min["is_ood"] is False
    assert res_min["checked_features"] == 7

    # 3. Exact max boundaries -> NOT OOD
    max_bound = {
        "nitrogen": ranges["N"][1],
        "phosphorus": ranges["P"][1],
        "potassium": ranges["K"][1],
        "temperature": ranges["temperature"][1],
        "humidity": ranges["humidity"][1],
        "ph": ranges["ph"][1],
        "rainfall_mm": ranges["rainfall"][1],
    }
    res_max = detect_ood_inputs(max_bound)
    assert res_max["is_ood"] is False
    assert res_max["checked_features"] == 7

    # 4. One feature below observed min
    low_temp = {**BASELINE_INPUT, "temperature": ranges["temperature"][0] - 0.5}
    res_low = detect_ood_inputs(low_temp)
    assert res_low["is_ood"] is True
    assert len(res_low["affected_features"]) == 1
    af = res_low["affected_features"][0]
    assert af["feature"] == "temperature"
    assert af["direction"] == "below_min"
    assert af["warning_code"] == "FEATURE_OUTSIDE_TRAINING_RANGE"
    assert af["input_value"] == round(ranges["temperature"][0] - 0.5, 2)
    assert af["observed_min"] == ranges["temperature"][0]
    assert af["observed_max"] == ranges["temperature"][1]
    for lang in ("en", "mr", "hi"):
        assert af["warning_message"][lang]
        assert res_low["warning_message"][lang]
    assert DEVANAGARI_RE.search(af["warning_message"]["hi"])
    assert DEVANAGARI_RE.search(af["warning_message"]["mr"])

    # 5. One feature above observed max
    high_rain = {**BASELINE_INPUT, "rainfall_mm": ranges["rainfall"][1] + 150.0}
    res_high = detect_ood_inputs(high_rain)
    assert res_high["is_ood"] is True
    assert res_high["affected_features"][0]["feature"] == "rainfall"
    assert res_high["affected_features"][0]["direction"] == "above_max"

    # 6. Multiple features outside ranges (both below and above)
    multi = {
        **BASELINE_INPUT,
        "nitrogen": 2.0,
        "temperature": 45.0,
        "ph": 4.2,
    }
    res_multi = detect_ood_inputs(multi)
    assert res_multi["is_ood"] is True
    assert {a["feature"] for a in res_multi["affected_features"]} == {"N", "temperature", "ph"}

    # 7. Missing & invalid/non-finite inputs skipped safely (never fabricated or crashing)
    partial = {
        "nitrogen": None,
        "phosphorus": "invalid",
        "potassium": float("nan"),
        "temperature": 45.0,
        "humidity": None,
        "ph": None,
        "rainfall_mm": None,
    }
    res_partial = detect_ood_inputs(partial)
    assert res_partial["is_ood"] is True
    assert res_partial["checked_features"] == 1
    assert res_partial["affected_features"][0]["feature"] == "temperature"


def test_pre_52_baseline_predictions_scores_and_ranking_unchanged():
    # Exact snapshot recorded prior to Phase 5.2 edits
    expected = [
        ("soybean", 90.2, 75.5, 100.0),
        ("groundnut", 66.5, 16.2, 100.0),
        ("blackgram", 62.5, 6.3, 100.0),
        ("maize", 60.1, 1.4, 99.3),
        ("pigeonpeas", 59.7, 0.5, 99.1),
    ]
    rec = recommend_top_5(BASELINE_INPUT)
    assert rec["ood_warning"]["is_ood"] is False
    got = [
        (c["crop_key"], c["recommendation_fit_score"], c["ml_probability_pct"], c["contextual_suitability_pct"])
        for c in rec["top_crops"]
    ]
    assert got == expected


def test_api_ood_metadata_backward_compatible_and_preserves_inputs():
    # Normal input -> is_ood False
    r_ok = client.post("/api/recommend", json=BASELINE_INPUT)
    assert r_ok.status_code == 200
    d_ok = r_ok.json()
    assert d_ok["ood_warning"]["is_ood"] is False
    assert len(d_ok["top_crops"]) == 5

    # OOD input -> still returns Top 5, preserves exact user input (no clipping!)
    ood_payload = {**BASELINE_INPUT, "temperature": 45.0, "ph": 4.2}
    r_ood = client.post("/api/recommend", json=ood_payload)
    assert r_ood.status_code == 200
    d_ood = r_ood.json()
    assert len(d_ood["top_crops"]) == 5
    assert d_ood["input_echo"]["temperature"] == 45.0
    assert d_ood["input_echo"]["ph"] == 4.2
    assert d_ood["ood_warning"]["is_ood"] is True
    assert {a["feature"] for a in d_ood["ood_warning"]["affected_features"]} == {"temperature", "ph"}

    # Advisory endpoint exposes ood_warning on suitability_analysis + hi advantages/risks
    r_adv = client.post("/api/advisory/soybean", json=ood_payload)
    assert r_adv.status_code == 200
    adv = r_adv.json()
    assert adv["suitability_analysis"]["ood_warning"]["is_ood"] is True
    for item in adv["crop_advantages"]:
        assert DEVANAGARI_RE.search(item["title"]["hi"])
        assert DEVANAGARI_RE.search(item["detail"]["hi"])
    for item in adv["risks_and_limitations"]:
        assert DEVANAGARI_RE.search(item["title"]["hi"])
        if "hi" in item["detail"]:
            assert DEVANAGARI_RE.search(item["detail"]["hi"])
    assert DEVANAGARI_RE.search(adv["market_intelligence"]["demand_trend"]["hi"])
    assert DEVANAGARI_RE.search(adv["market_intelligence"]["net_profit_omission_note"]["hi"])
    assert all(DEVANAGARI_RE.search(m) for m in adv["market_intelligence"]["best_selling_months"]["hi"])
    assert all(DEVANAGARI_RE.search(st["name"]["hi"]) for st in adv["crop_timeline"])

    # v1 single-crop analysis exposes ood_warning + enriched timeline & schemes
    r_v1 = client.post("/api/v1/analysis", json={
        "crop_key": "soybean",
        "district": "Nashik",
        "season": "Kharif",
        "soil_type": "Medium Black",
        "water_availability": "Moderate",
        "irrigation_method": "Drip",
        "ph": 4.2,
        "nitrogen": 40.0,
        "phosphorus": 40.0,
        "potassium": 40.0,
    })
    assert r_v1.status_code == 200
    v1 = r_v1.json()
    assert v1["crop_suitability"]["ood_warning"]["is_ood"] is True
    assert v1["crop_suitability"]["ood_warning"]["affected_features"][0]["feature"] == "ph"
    assert all(DEVANAGARI_RE.search(st["name"]["hi"]) for st in v1["crop_overview"]["timeline"])
    assert all(DEVANAGARI_RE.search(s["name"]["hi"]) for s in v1["government_schemes"])


def test_hindi_overlays_complete_across_crops_schemes_districts_and_i18n():
    overlays = get_hindi_overlays()
    kb = get_crop_knowledge()
    crop_names = get_crop_names_map()

    # All 22 crops have EN/MR/HI
    assert len(crop_names) == 22
    for key in kb:
        assert key in crop_names
        assert crop_names[key]["en"]
        assert DEVANAGARI_RE.search(crop_names[key]["mr"])
        assert DEVANAGARI_RE.search(crop_names[key]["hi"])

    # All 12 months
    assert len(overlays["months_hi"]) == 12
    for m_hi in overlays["months_hi"].values():
        assert DEVANAGARI_RE.search(m_hi)

    # All 36 Maharashtra districts
    dists = json.loads((DATA_DIR / "maharashtra_districts.json").read_text(encoding="utf-8"))
    assert len(dists) == 36
    for d in dists:
        assert DEVANAGARI_RE.search(get_district_hi(d["district"]))

    # All schemes via /api/schemes
    schemes_res = client.get("/api/schemes")
    assert schemes_res.status_code == 200
    for s in schemes_res.json()["schemes"]:
        hi_name = s["name"]["hi"]
        assert DEVANAGARI_RE.search(hi_name), f"Missing Hindi scheme title for {s['id']}"
        assert enrich_scheme_name(s["id"], s["name"])["hi"] == hi_name

    # All 22 crop timelines & best_months enriched without modifying source JSON
    for k, info in kb.items():
        tl = enrich_timeline(info["timeline"])
        assert all(DEVANAGARI_RE.search(st["name"]["hi"]) for st in tl), f"Missing hi stage for {k}"
        bm = enrich_months(info["best_months"])
        assert all(DEVANAGARI_RE.search(m) for m in bm["hi"]), f"Missing hi month for {k}"

    # 3-way frontend i18n parity including new ood.* keys
    i18n_dir = ROOT_DIR / "frontend" / "src" / "i18n"
    def collect(obj, prefix=""):
        out = set()
        for kk, vv in obj.items():
            full = f"{prefix}.{kk}" if prefix else kk
            if isinstance(vv, dict):
                out |= collect(vv, full)
            else:
                out.add(full)
        return out

    en_k = collect(json.loads((i18n_dir / "en.json").read_text(encoding="utf-8")))
    mr_k = collect(json.loads((i18n_dir / "mr.json").read_text(encoding="utf-8")))
    hi_k = collect(json.loads((i18n_dir / "hi.json").read_text(encoding="utf-8")))
    assert en_k == mr_k == hi_k
    assert "ood.title" in hi_k
    assert "ood.defaultMessage" in hi_k
    assert "ood.inputValueLabel" in hi_k
    assert "ood.trainingRangeLabel" in hi_k
