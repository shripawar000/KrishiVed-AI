from __future__ import annotations

from typing import Literal, Optional
from fastapi import APIRouter, HTTPException, Query

from app.core.crop_i18n import enrich_crop_name, enrich_crop_text, enrich_months, enrich_timeline, get_district_hi
from app.engines.fertilizer import calculate_fertilizer_plan
from app.engines.hydrology import calculate_water_management
from app.engines.market import get_market_intelligence
from app.engines.recommender import get_crop_knowledge, get_rf_model, score_single_crop
from app.engines.weather import find_district_by_name
from app.ml.ood_detector import detect_ood_inputs
from app.ml.xai_explainer import (
    IRRIGATION_HI,
    IRRIGATION_MR,
    SEASON_HI,
    SEASON_MR,
    SOIL_TYPE_HI,
    SOIL_TYPE_MR,
    WATER_AVAIL_HI,
    WATER_AVAIL_MR,
    build_agronomic_rationale,
    compute_tree_contributions,
)
from app.schemas import FarmerInput

import numpy as np

router = APIRouter(prefix="/api/advisory", tags=["Crop Advisory"])


def _district_mr(name: str) -> str:
    rec = find_district_by_name(name)
    return rec["district_mr"] if rec else name


def _build_crop_advantages(crop_info: dict, farmer_dict: dict) -> list[dict]:
    """Condition-dependent agronomic strengths & caveats — never praises mismatched inputs."""
    ph = float(farmer_dict["ph"])
    ph_lo, ph_hi = crop_info["optimal"]["ph"]
    temp = float(farmer_dict["temperature"])
    t_lo, t_hi = crop_info["optimal"]["temperature"]
    rain = float(farmer_dict["rainfall_mm"])
    w_lo, w_hi = crop_info["water_mm"]
    w_mid = (w_lo + w_hi) / 2.0
    soil_type = farmer_dict["soil_type"]
    soil_mr = SOIL_TYPE_MR.get(soil_type, soil_type)
    soil_hi = SOIL_TYPE_HI.get(soil_type, soil_type)
    season = farmer_dict["season"]
    season_mr = SEASON_MR.get(season, season)
    season_hi = SEASON_HI.get(season, season)
    irr = farmer_dict["irrigation_method"]
    irr_mr = IRRIGATION_MR.get(irr, irr)
    irr_hi = IRRIGATION_HI.get(irr, irr)
    water_avail = farmer_dict["water_availability"]
    water_avail_hi = WATER_AVAIL_HI.get(water_avail, water_avail)
    dist = farmer_dict["district"]
    dist_mr = _district_mr(dist)
    dist_hi = get_district_hi(dist, dist_mr)
    crop_names = enrich_crop_name(crop_info.get("key", ""), crop_info["name"])
    crop_en = crop_names["en"]
    crop_mr = crop_names["mr"]
    crop_hi = crop_names["hi"]
    best_months = enrich_months(crop_info["best_months"])
    best_en = ", ".join(best_months["en"])
    best_mr = ", ".join(best_months["mr"])
    best_hi = ", ".join(best_months["hi"])

    ph_ok = ph_lo <= ph <= ph_hi
    soil_ok = soil_type in crop_info["soil_types"]
    temp_ok = t_lo <= temp <= t_hi
    season_ok = season in crop_info["seasons"] or "Whole Year" in crop_info["seasons"]
    water_ok = (water_avail == "High") or (water_avail == "Moderate" and w_mid <= 950) or (water_avail == "Low" and w_mid <= 550)

    # 1. Soil Chemistry
    if ph_ok and soil_ok:
        soil_status = "optimal"
        soil_en = f"Your soil pH ({ph:.1f}) and {soil_type} profile match {crop_en}'s ideal pH band ({ph_lo}–{ph_hi}) and preferred texture."
        soil_mr = f"तुमच्या जमिनीचा सामू ({ph:.1f}) व {soil_mr} प्रकार {crop_mr} च्या आदर्श सामू ({ph_lo}–{ph_hi}) आणि पोताशी उत्तम जुळतो."
        soil_hi_txt = f"आपकी मिट्टी का pH ({ph:.1f}) और {soil_hi} बनावट {crop_hi} के आदर्श pH ({ph_lo}–{ph_hi}) और पसंदीदा प्रकार के अनुकूल हैं।"
    elif ph_ok:
        soil_status = "good"
        soil_en = f"Your soil pH ({ph:.1f}) fits {crop_en}'s ideal band ({ph_lo}–{ph_hi}), though {soil_type} is outside its top preferred soils; organic matter improves structure."
        soil_mr = f"जमिनीचा सामू ({ph:.1f}) {crop_mr} च्या आदर्श ({ph_lo}–{ph_hi}) श्रेणीत आहे; {soil_mr} जमिनीची रचना सुधारण्यासाठी सेंद्रिय खत वापरा."
        soil_hi_txt = f"मिट्टी का pH ({ph:.1f}) {crop_hi} की आदर्श सीमा ({ph_lo}–{ph_hi}) में है; {soil_hi} मिट्टी की संरचना सुधारने के लिए जैविक खाद मिलाएं।"
    else:
        soil_status = "caution"
        soil_en = f"Soil pH ({ph:.1f}) is outside {crop_en}'s ideal band ({ph_lo}–{ph_hi}); soil amendment (lime/gypsum/compost) is recommended before sowing."
        soil_mr = f"जमिनीचा सामू ({ph:.1f}) {crop_mr} च्या आदर्श ({ph_lo}–{ph_hi}) श्रेणीबाहेर आहे; पेरणीपूर्वी योग्य भूसुधारक वापरण्याचा सल्ला."
        soil_hi_txt = f"मिट्टी का pH ({ph:.1f}) {crop_hi} की आदर्श सीमा ({ph_lo}–{ph_hi}) से बाहर है; बुवाई से पहले उचित मृदा सुधारक (चूना/जिप्सम/कंपोस्ट) की सलाह दी जाती है।"

    # 2. Climatic Resilience
    if temp_ok and season_ok:
        clim_status = "optimal"
        clim_en = f"Ambient temperature ({temp:.1f}°C vs optimal {t_lo}–{t_hi}°C) and the {season} season align well with {crop_en}'s growth cycle."
        clim_mr = f"सध्याचे तापमान ({temp:.1f}°C; आदर्श {t_lo}–{t_hi}°C) आणि {season_mr} हंगाम {crop_mr} च्या वाढीसाठी अत्यंत अनुकूल आहेत."
        clim_hi_txt = f"वर्तमान तापमान ({temp:.1f}°C; आदर्श {t_lo}–{t_hi}°C) और {season_hi} मौसम {crop_hi} के वृद्धि चक्र के अत्यंत अनुकूल हैं।"
    elif temp_ok or season_ok:
        clim_status = "good"
        clim_en = f"Partial climatic match: temperature is {temp:.1f}°C (optimal {t_lo}–{t_hi}°C) in the {season} season; monitor weather shifts during flowering."
        clim_mr = f"आंशिक हवामान अनुकूलता: {season_mr} हंगामात तापमान {temp:.1f}°C (आदर्श {t_lo}–{t_hi}°C); फुलोरा अवस्थेत हवामानावर लक्ष ठेवा."
        clim_hi_txt = f"आंशिक जलवायु अनुकूलता: {season_hi} मौसम में तापमान {temp:.1f}°C (आदर्श {t_lo}–{t_hi}°C); फूल आने की अवस्था में मौसम बदलाव पर नजर रखें।"
    else:
        clim_status = "caution"
        clim_en = f"Current temperature ({temp:.1f}°C vs optimal {t_lo}–{t_hi}°C) and {season} season are sub-optimal for {crop_en}; consider seasonal alternatives."
        clim_mr = f"सध्याचे तापमान ({temp:.1f}°C; आदर्श {t_lo}–{t_hi}°C) आणि {season_mr} हंगाम {crop_mr} साठी अनुकूल नाहीत; पर्यायी पिकांचा विचार करा."
        clim_hi_txt = f"वर्तमान तापमान ({temp:.1f}°C; आदर्श {t_lo}–{t_hi}°C) और {season_hi} मौसम {crop_hi} के लिए अनुकूल नहीं हैं; मौसमी विकल्पों पर विचार करें।"

    # 3. Water Efficiency
    if water_ok and (irr == "Drip" or rain >= w_lo * 0.7):
        water_status = "optimal"
        water_en = f"Seasonal water demand ({w_lo}–{w_hi} mm) is well supported by {water_avail} water availability and {irr} irrigation."
        water_mr = f"पिकाची हंगामी पाण्याची गरज ({w_lo}–{w_hi} मिमी) उपलब्ध पाण्याशी आणि {irr_mr} सिंचन पद्धतीशी सुसंगत आहे."
        water_hi_txt = f"मौसमी जल आवश्यकता ({w_lo}–{w_hi} मिमी) {water_avail_hi} जल उपलब्धता और {irr_hi} सिंचाई द्वारा अच्छी तरह पूरी होती है।"
    elif water_ok:
        water_status = "good"
        water_en = f"Seasonal demand ({w_lo}–{w_hi} mm) is manageable with {water_avail} water availability; switching to Drip can reduce losses under {irr}."
        water_mr = f"हंगामी गरज ({w_lo}–{w_hi} मिमी) मध्यम नियोजनाने भागते; {irr_mr} ऐवजी ठिबक वापरल्यास पाण्याची अधिक बचत होईल."
        water_hi_txt = f"मौसमी जल आवश्यकता ({w_lo}–{w_hi} मिमी) {water_avail_hi} उपलब्धता के साथ प्रबंधनीय है; {irr_hi} के बजाय ड्रिप अपनाने से पानी की बचत हो सकती है।"
    else:
        water_status = "caution"
        water_en = f"High water demand ({w_lo}–{w_hi} mm) exceeds typical {water_avail} availability (~{rain:.0f} mm seasonal rainfall); moisture stress risk is elevated."
        water_mr = f"पिकाची पाण्याची गरज ({w_lo}–{w_hi} मिमी) उपलब्ध पाणी व ~{rain:.0f} मिमी पावसाच्या तुलनेत जास्त आहे; पाण्याच्या ताणाचा धोका अधिक आहे."
        water_hi_txt = f"उच्च जल आवश्यकता ({w_lo}–{w_hi} मिमी) {water_avail_hi} उपलब्धता (~{rain:.0f} मिमी मौसमी वर्षा) से अधिक है; नमी के तनाव का जोखिम बढ़ा हुआ है।"

    # 4. Market Alignment
    demand = crop_info.get("demand_trend", "Steady")
    if demand == "High":
        mkt_status = "optimal"
        mkt_en = f"Strong baseline regional demand near {dist} APMC (from reference dataset), with peak selling months typically in {best_en}."
        mkt_mr = f"{dist_mr} बाजार समितीच्या संदर्भ डेटानुसार चांगली मागणी असून {best_mr} महिन्यांत सर्वोत्तम भाव मिळण्याची शक्यता असते."
        mkt_hi_txt = f"{dist_hi} APMC के संदर्भ डेटा के अनुसार मजबूत क्षेत्रीय मांग है, और प्रमुख बिक्री महीने सामान्यतः {best_hi} हैं।"
    else:
        mkt_status = "good"
        mkt_en = f"Steady baseline demand near {dist} APMC (reference dataset); targeting {best_en} generally aligns with firmer prices."
        mkt_mr = f"{dist_mr} बाजार समितीमध्ये स्थिर संदर्भ मागणी आहे; {best_mr} महिन्यांत विक्री केल्यास तुलनेने चांगला दर मिळतो."
        mkt_hi_txt = f"{dist_hi} APMC के संदर्भ डेटा में स्थिर मांग है; {best_hi} महीनों में बिक्री करने से तुलनात्मक रूप से बेहतर भाव मिलने की संभावना रहती है।"

    return [
        {
            "key": "soil_chemistry",
            "status": soil_status,
            "title": {"en": "Soil Chemistry Fit", "mr": "जमिनीची रासायनिक सुसंगतता", "hi": "मृदा रासायनिक अनुकूलता"},
            "detail": {"en": soil_en, "mr": soil_mr, "hi": soil_hi_txt},
        },
        {
            "key": "climatic_resilience",
            "status": clim_status,
            "title": {"en": "Climatic Resilience", "mr": "हवामान अनुकूलता", "hi": "जलवायु अनुकूलता"},
            "detail": {"en": clim_en, "mr": clim_mr, "hi": clim_hi_txt},
        },
        {
            "key": "water_efficiency",
            "status": water_status,
            "title": {"en": "Water Efficiency", "mr": "पाण्याचा कार्यक्षम वापर", "hi": "जल उपयोग दक्षता"},
            "detail": {"en": water_en, "mr": water_mr, "hi": water_hi_txt},
        },
        {
            "key": "market_alignment",
            "status": mkt_status,
            "title": {"en": "Market Alignment", "mr": "बाजारपेठ अनुकूलता", "hi": "बाजार अनुकूलता"},
            "detail": {"en": mkt_en, "mr": mkt_mr, "hi": mkt_hi_txt},
        },
    ]


def _build_risks_and_limitations(crop_info: dict, farmer_dict: dict) -> list[dict]:
    wl = crop_info["waterlogging_sensitivity"]
    wl_mr = {"High": "जास्त", "Moderate-High": "मध्यम-जास्त", "Moderate": "मध्यम", "Low": "कमी"}.get(wl, wl)
    wl_hi = {"High": "अधिक", "Moderate-High": "मध्यम-अधिक", "Moderate": "मध्यम", "Low": "कम"}.get(wl, wl)
    return [
        {
            "key": "pest_disease",
            "title": {"en": "Pest & Disease Susceptibility", "mr": "कीड व रोग संवेदनशीलता", "hi": "कीट एवं रोग संवेदनशीलता"},
            "detail": enrich_crop_text(crop_info.get("key", ""), "pests", crop_info["pests"]),
        },
        {
            "key": "waterlogging",
            "title": {"en": "Waterlogging Sensitivity", "mr": "पाणी साचण्याची संवेदनशीलता", "hi": "जलभराव संवेदनशीलता"},
            "detail": {
                "en": f"{wl} sensitivity to root damage during sudden heavy rainfall; maintain field drainage channels and raised beds.",
                "mr": f"अचानक अतिवृष्टी झाल्यास मुळांना इजा होण्याची {wl_mr} संवेदनशीलता आहे; शेतात निचरा चारी व गादीवाफे ठेवा.",
                "hi": f"अचानक भारी वर्षा होने पर जड़ क्षति के प्रति {wl_hi} संवेदनशीलता है; खेत में जल निकासी नालियां और उठी हुई मेड़ें बनाए रखें।",
            },
        },
        {
            "key": "market_volatility",
            "title": {"en": "Market Price Volatility", "mr": "बाजारभावातील चढउतार", "hi": "बाजार मूल्य में उतार-चढ़ाव"},
            "detail": {
                "en": "Risk of temporary price dips during peak harvest arrival surges at local APMC mandis; stagger sales or use warehouse receipts where feasible.",
                "mr": "काढणीच्या मुख्य काळात स्थानिक बाजार समितीत आवक वाढल्यास दर तात्पुरते घसरू शकतात; शक्य असल्यास टप्प्याटप्प्याने विक्री करा.",
                "hi": "कटाई के मुख्य समय में स्थानीय APMC मंडियों में आवक बढ़ने से भाव अस्थायी रूप से गिर सकते हैं; संभव हो तो चरणों में बिक्री करें।",
            },
        },
        {
            "key": "extreme_weather",
            "title": {"en": "Extreme Weather Risks", "mr": "अतिरेकी हवामानाचा धोका", "hi": "अत्यधिक मौसम का जोखिम"},
            "detail": enrich_crop_text(crop_info.get("key", ""), "weather_risk", crop_info["weather_risk"]),
        },
    ]


@router.post("/{crop_key}")
async def get_crop_advisory(
    crop_key: str,
    payload: FarmerInput,
    irrigation_method_override: Optional[Literal["Drip", "Sprinkler", "Flood"]] = Query(default=None),
):
    kb = get_crop_knowledge()
    key = crop_key.lower().strip()
    if key not in kb:
        raise HTTPException(status_code=404, detail=f"Unknown crop '{crop_key}'")

    crop_info = kb[key]
    farmer_dict = payload.model_dump()
    rf = get_rf_model()
    classes = list(rf.classes_)
    class_idx = classes.index(key)

    x_vec = np.array([[
        float(farmer_dict["nitrogen"]),
        float(farmer_dict["phosphorus"]),
        float(farmer_dict["potassium"]),
        float(farmer_dict["temperature"]),
        float(farmer_dict["humidity"]),
        float(farmer_dict["ph"]),
        float(farmer_dict["rainfall_mm"]),
    ]])

    xai = compute_tree_contributions(rf, x_vec, class_idx)
    reasons = build_agronomic_rationale({**crop_info, "crop_key": key}, farmer_dict, xai)

    # Exact suitability score consistent with recommend_top_5() across all 22 crops
    scored = score_single_crop(key, farmer_dict)
    suitability_pct = round(scored["recommendation_fit_score"], 1) if scored else round(xai["predicted_probability_pct"], 1)
    context_score_pct = scored["context_pct"] if scored else None

    water = calculate_water_management(crop_info, farmer_dict, irrigation_override=irrigation_method_override)
    fertilizer = calculate_fertilizer_plan(crop_info, farmer_dict)
    market = await get_market_intelligence(crop_info, farmer_dict)
    advantages = _build_crop_advantages(crop_info, farmer_dict)
    risks = _build_risks_and_limitations(crop_info, farmer_dict)

    ood_warning = detect_ood_inputs(farmer_dict)

    return {
        "crop_key": key,
        "name": enrich_crop_name(key, crop_info["name"]),
        "color": crop_info["color"],
        "duration_days": crop_info["duration_days"],
        "seasons": crop_info["seasons"],
        # Module 1
        "crop_timeline": enrich_timeline(crop_info["timeline"]),
        # Module 2
        "suitability_analysis": {
            "recommendation_fit_score": scored["recommendation_fit_score"] if scored else suitability_pct,
            "suitability_pct": suitability_pct,  # Legacy alias of recommendation_fit_score
            "ml_probability_pct": xai["predicted_probability_pct"],
            "context_score_pct": context_score_pct,
            "contextual_suitability_pct": context_score_pct,
            "base_probability_pct": xai["base_probability_pct"],
            "attribution_method": xai["attribution_method"],
            "attribution_note": xai["attribution_note"],
            "reasons": reasons,
            "shap_contributions": xai["feature_contributions"],
            "ood_warning": ood_warning,
        },
        # Module 3
        "water_management": water,
        # Module 4
        "fertilizer_intelligence": fertilizer,
        # Module 5
        "market_intelligence": market,
        # Module 6
        "crop_advantages": advantages,
        # Module 7
        "risks_and_limitations": risks,
    }
