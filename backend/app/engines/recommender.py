"""
Crop Recommendation & Multi-Criteria Scoring Engine.
Combines trained Random Forest probabilities (2,200 samples, 22 crops, 7 features)
with agronomic farm context (soil type, season, water availability, optional budget)
to rank Top 5 suitable crops and attach comparison metrics.
"""

from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from app.core.crop_i18n import enrich_crop_name
from app.engines.fertilizer import calculate_fertilizer_plan
from app.engines.market import quick_revenue_estimate_sync
from app.ml.ood_detector import detect_ood_inputs
from app.ml.xai_explainer import (
    FEATURES,
    SAABAS_ATTRIBUTION_NOTE,
    SEASON_HI,
    SEASON_MR,
    SOIL_TYPE_HI,
    SOIL_TYPE_MR,
    build_agronomic_rationale,
    compute_tree_contributions,
)

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
ARTIFACTS_DIR = BASE_DIR / "ml" / "artifacts"

_MODEL_CACHE = None
_METRICS_CACHE = None
_KB_CACHE = None


def get_crop_knowledge() -> dict:
    global _KB_CACHE
    if _KB_CACHE is None:
        with open(DATA_DIR / "crop_knowledge.json", "r", encoding="utf-8") as f:
            _KB_CACHE = json.load(f)
    return _KB_CACHE


def get_rf_model():
    global _MODEL_CACHE
    if _MODEL_CACHE is None:
        model_path = ARTIFACTS_DIR / "rf_crop_model.joblib"
        if not model_path.exists():
            from app.ml.train_crop_model import train_and_save
            train_and_save()
        _MODEL_CACHE = joblib.load(model_path)
    return _MODEL_CACHE


def get_model_metrics() -> dict:
    global _METRICS_CACHE
    if _METRICS_CACHE is None:
        metrics_path = ARTIFACTS_DIR / "crop_model_metrics.json"
        if not metrics_path.exists():
            from app.ml.train_crop_model import train_and_save
            train_and_save()
        with open(metrics_path, "r", encoding="utf-8") as f:
            _METRICS_CACHE = json.load(f)
    return _METRICS_CACHE


def _gaussian_band_fit(val: float, lo: float, hi: float) -> float:
    if lo <= val <= hi:
        return 1.0
    span = max(1.0, (hi - lo) * 0.65)
    dist = (lo - val) if val < lo else (val - hi)
    return float(np.exp(-0.5 * (dist / span) ** 2))


def _compute_context_score(crop_info: dict, farmer_dict: dict, fert_total_farm_cost: float) -> float:
    opt = crop_info["optimal"]

    # Season compatibility
    season = farmer_dict["season"]
    if season in crop_info["seasons"]:
        season_fit = 1.0
    elif "Whole Year" in crop_info["seasons"] or season == "Whole Year":
        season_fit = 0.85
    else:
        season_fit = 0.28

    # Soil type compatibility
    soil_fit = 1.0 if farmer_dict["soil_type"] in crop_info["soil_types"] else 0.62

    # Water availability vs crop seasonal mm
    w_lo, w_hi = crop_info["water_mm"]
    w_mid = (w_lo + w_hi) / 2.0
    avail = farmer_dict["water_availability"]
    if avail == "Low":
        water_fit = 1.0 if w_mid <= 550 else (0.72 if w_mid <= 750 else 0.35)
    elif avail == "Moderate":
        water_fit = 1.0 if w_mid <= 950 else 0.65
    else:
        water_fit = 1.0 if w_mid >= 500 else 0.82

    # Feature band alignment (guards against sharp tree boundaries)
    feat_fits = [
        _gaussian_band_fit(float(farmer_dict["nitrogen"]), *opt["N"]),
        _gaussian_band_fit(float(farmer_dict["phosphorus"]), *opt["P"]),
        _gaussian_band_fit(float(farmer_dict["potassium"]), *opt["K"]),
        _gaussian_band_fit(float(farmer_dict["temperature"]), *opt["temperature"]),
        _gaussian_band_fit(float(farmer_dict["humidity"]), *opt["humidity"]),
        _gaussian_band_fit(float(farmer_dict["ph"]), *opt["ph"]),
        _gaussian_band_fit(float(farmer_dict["rainfall_mm"]), *opt["rainfall"]),
    ]
    agronomic_fit = float(np.mean(feat_fits))

    # Optional budget alignment
    budget = farmer_dict.get("budget_inr")
    if budget and budget > 0:
        est_input_cost = fert_total_farm_cost * 2.4
        budget_fit = 1.0 if est_input_cost <= budget else max(0.45, budget / max(1.0, est_input_cost))
    else:
        budget_fit = 1.0

    score = (
        0.30 * season_fit
        + 0.18 * soil_fit
        + 0.22 * water_fit
        + 0.22 * agronomic_fit
        + 0.08 * budget_fit
    )
    return round(float(score * 100.0), 1)


RISK_TRANSLATIONS = {
    "Low": {"en": "Low", "mr": "कमी", "hi": "कम"},
    "Low - Moderate": {"en": "Low - Moderate", "mr": "कमी - मध्यम", "hi": "कम - मध्यम"},
    "Moderate": {"en": "Moderate", "mr": "मध्यम", "hi": "मध्यम"},
    "Moderate - High": {"en": "Moderate - High", "mr": "मध्यम - जास्त", "hi": "मध्यम - अधिक"},
}


# Linear, uninflated ranking weights (never multiplied/step-boosted or clipped to 35-98%)
MODEL_VOTE_WEIGHT = 0.40
CONTEXT_FIT_WEIGHT = 0.60


def _compute_recommendation_fit_score(ml_prob_pct: float, context_pct: float) -> float:
    """
    Transparent linear Recommendation Fit Score (0–100 index, NOT a probability):
        fit_score = 0.40 * raw_rf_vote_share_pct + 0.60 * contextual_suitability_pct
    Avoids step-function inflation and arbitrary clipping.
    """
    return round(float(MODEL_VOTE_WEIGHT * ml_prob_pct + CONTEXT_FIT_WEIGHT * context_pct), 1)


def score_all_crops(farmer_dict: dict) -> list[dict]:
    """Scores all 22 crops using uninflated RF vote share kept strictly separate from contextual suitability."""
    rf = get_rf_model()
    kb = get_crop_knowledge()

    x_df = pd.DataFrame(
        [[
            float(farmer_dict["nitrogen"]),
            float(farmer_dict["phosphorus"]),
            float(farmer_dict["potassium"]),
            float(farmer_dict["temperature"]),
            float(farmer_dict["humidity"]),
            float(farmer_dict["ph"]),
            float(farmer_dict["rainfall_mm"]),
        ]],
        columns=FEATURES,
    )

    probs = rf.predict_proba(x_df)[0]
    classes = list(rf.classes_)

    scored = []
    for idx, crop_key in enumerate(classes):
        crop_info = kb[crop_key]
        ml_prob_pct = round(float(probs[idx] * 100.0), 1)
        fert_summary = calculate_fertilizer_plan(crop_info, farmer_dict)
        fert_cost_farm = fert_summary["total_farm_cost_inr"]
        context_pct = _compute_context_score(crop_info, farmer_dict, fert_cost_farm)
        fit_score = _compute_recommendation_fit_score(ml_prob_pct, context_pct)

        scored.append({
            "crop_key": crop_key,
            "class_idx": idx,
            "crop_info": crop_info,
            "ml_prob_pct": ml_prob_pct,
            "context_pct": context_pct,
            "suitability_pct": fit_score,
            "recommendation_fit_score": fit_score,
            "fert_cost_farm": fert_cost_farm,
        })

    # Deterministic tie-breaking: fit score, raw RF vote share, contextual fit, stable crop_key
    scored.sort(
        key=lambda d: (-d["recommendation_fit_score"], -d["ml_prob_pct"], -d["context_pct"], d["crop_key"])
    )
    return scored


def score_single_crop(crop_key: str, farmer_dict: dict) -> dict | None:
    """Returns the exact same separate model vote share / context / fit score breakdown as recommend_top_5()."""
    target = crop_key.lower().strip()
    rf = get_rf_model()
    kb = get_crop_knowledge()
    if target not in kb:
        return None
    classes = list(rf.classes_)
    if target not in classes:
        return None

    x_df = pd.DataFrame(
        [[
            float(farmer_dict["nitrogen"]),
            float(farmer_dict["phosphorus"]),
            float(farmer_dict["potassium"]),
            float(farmer_dict["temperature"]),
            float(farmer_dict["humidity"]),
            float(farmer_dict["ph"]),
            float(farmer_dict["rainfall_mm"]),
        ]],
        columns=FEATURES,
    )
    idx = classes.index(target)
    probs = rf.predict_proba(x_df)[0]
    crop_info = kb[target]
    ml_prob_pct = round(float(probs[idx] * 100.0), 1)
    fert_summary = calculate_fertilizer_plan(crop_info, farmer_dict)
    fert_cost_farm = fert_summary["total_farm_cost_inr"]
    context_pct = _compute_context_score(crop_info, farmer_dict, fert_cost_farm)
    fit_score = _compute_recommendation_fit_score(ml_prob_pct, context_pct)
    return {
        "crop_key": target,
        "class_idx": idx,
        "ml_prob_pct": ml_prob_pct,
        "context_pct": context_pct,
        "suitability_pct": fit_score,
        "recommendation_fit_score": fit_score,
        "fert_cost_farm": fert_cost_farm,
    }


def recommend_top_5(farmer_dict: dict) -> dict:
    rf = get_rf_model()
    metrics = get_model_metrics()

    x_vec = np.array([[
        float(farmer_dict["nitrogen"]),
        float(farmer_dict["phosphorus"]),
        float(farmer_dict["potassium"]),
        float(farmer_dict["temperature"]),
        float(farmer_dict["humidity"]),
        float(farmer_dict["ph"]),
        float(farmer_dict["rainfall_mm"]),
    ]])
    acres = float(farmer_dict["land_area_acres"])
    scored = score_all_crops(farmer_dict)
    top5_raw = scored[:5]

    top_crops = []
    for rank, item in enumerate(top5_raw, start=1):
        c = item["crop_info"]
        rev_min, rev_max = quick_revenue_estimate_sync(
            c,
            farmer_dict.get("district"),
            farmer_dict.get("latitude"),
            farmer_dict.get("longitude"),
            acres,
        )
        xai = compute_tree_contributions(rf, x_vec, item["class_idx"])
        crop_for_xai = {**c, "crop_key": item["crop_key"]}
        reasons = build_agronomic_rationale(crop_for_xai, farmer_dict, xai)
        supporting = [
            r["text"] for r in reasons if r.get("status") in ("optimal", "good", "positive")
        ][:3]
        cautions = [
            r["text"] for r in reasons if r.get("status") in ("caution", "warning", "negative")
        ][:3]
        if farmer_dict["season"] not in c["seasons"] and "Whole Year" not in c["seasons"]:
            sel_season = farmer_dict["season"]
            seasons_mr = ", ".join(SEASON_MR.get(s, s) for s in c["seasons"])
            seasons_hi = ", ".join(SEASON_HI.get(s, s) for s in c["seasons"])
            cautions.append({
                "en": f"Selected season ({sel_season}) is outside typical seasons ({', '.join(c['seasons'])}).",
                "mr": f"निवडलेला हंगाम ({SEASON_MR.get(sel_season, sel_season)}) पिकाच्या नेहमीच्या हंगामाबाहेर आहे ({seasons_mr}).",
                "hi": f"चुना गया मौसम ({SEASON_HI.get(sel_season, sel_season)}) सामान्य फसल मौसम ({seasons_hi}) से बाहर है।",
            })
        if farmer_dict["soil_type"] not in c["soil_types"]:
            sel_soil = farmer_dict["soil_type"]
            soils_en = ", ".join(c["soil_types"][:2])
            soils_mr = ", ".join(SOIL_TYPE_MR.get(s, s) for s in c["soil_types"][:2])
            soils_hi = ", ".join(SOIL_TYPE_HI.get(s, s) for s in c["soil_types"][:2])
            cautions.append({
                "en": f"Soil '{sel_soil}' differs from preferred soils ({soils_en}).",
                "mr": f"जमीन '{SOIL_TYPE_MR.get(sel_soil, sel_soil)}' ही पिकाच्या पसंतीच्या जमिनीपेक्षा वेगळी आहे ({soils_mr}).",
                "hi": f"मिट्टी '{SOIL_TYPE_HI.get(sel_soil, sel_soil)}' पसंदीदा मिट्टी ({soils_hi}) से भिन्न है।",
            })

        top_crops.append({
            "rank": rank,
            "crop_key": item["crop_key"],
            "name": enrich_crop_name(item["crop_key"], c["name"]),
            "suitability_pct": round(item["suitability_pct"], 1),
            "recommendation_fit_score": item["recommendation_fit_score"],
            "ml_probability_pct": item["ml_prob_pct"],
            "context_score_pct": item["context_pct"],
            "contextual_suitability_pct": item["context_pct"],
            "revenue_min_inr": rev_min,
            "revenue_max_inr": rev_max,
            "water_mm_min": c["water_mm"][0],
            "water_mm_max": c["water_mm"][1],
            "duration_days_min": c["duration_days"][0],
            "duration_days_max": c["duration_days"][1],
            "fertilizer_cost_inr": item["fert_cost_farm"],
            "risk_level": RISK_TRANSLATIONS.get(
                c["risk_level"], {"en": c["risk_level"], "mr": c["risk_level"], "hi": c["risk_level"]}
            ),
            "color": c["color"],
            "short_reason": reasons[0]["text"],
            "supporting_factors": supporting,
            "cautions": cautions[:3],
        })

    ood_warning = detect_ood_inputs(farmer_dict)

    return {
        "top_crops": top_crops,
        "ood_warning": ood_warning,
        "model_info": {
            "selected_model": metrics["selected_model"],
            "dataset_samples": metrics["dataset_samples"],
            "num_crops": metrics["num_crops"],
            "test_accuracy_pct": metrics["model_comparison"]["Random Forest"]["test_accuracy"],
            "model_comparison": metrics["model_comparison"],
            "data_source_type": "synthetic",
            "scoring_formula": {
                "name": "Recommendation Fit Score",
                "model_vote_weight": MODEL_VOTE_WEIGHT,
                "context_fit_weight": CONTEXT_FIT_WEIGHT,
                "expression": "0.40 * raw_rf_vote_share_pct + 0.60 * contextual_suitability_pct",
                "context_weights": {
                    "season": 0.30,
                    "water": 0.22,
                    "agronomic_feature_bands": 0.22,
                    "soil_type": 0.18,
                    "budget": 0.08,
                },
                "note": "Linear unclipped index (0–100). NOT a calibrated real-world probability of crop success.",
            },
            "attribution_method": "saabas-tree-path",
            "attribution_note": SAABAS_ATTRIBUTION_NOTE,
        },
        "weather_summary": {
            "district": farmer_dict["district"],
            "temperature": farmer_dict["temperature"],
            "humidity": farmer_dict["humidity"],
            "rainfall_mm": farmer_dict["rainfall_mm"],
            "weather_condition": farmer_dict["weather_condition"],
            "rain_expected_window": farmer_dict.get("rain_expected_window", "3–5 days"),
        },
    }
