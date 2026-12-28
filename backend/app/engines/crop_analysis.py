"""
Unified Crop-Name-Based Analysis & Comparison Engine (API v1).

Reuses existing KRISHIVED engines without fabricating missing agricultural data:
- If soil test values (N, P, K, pH) are omitted, they are reported as "missing"
  rather than silently replaced with defaults.
- When any of the 7 RF model features is missing, scoring falls back to deterministic
  context matching over available inputs only and sets ml_probability_pct = None.
- Fertilizer dosages are produced ONLY when soil test N/P/K values are provided.
- Market intelligence explicitly discloses synthetic vs. live vs. unavailable status.
- Crop comparison strictly omits unsupported financial return or yield estimates.
"""

from __future__ import annotations

import json
from difflib import SequenceMatcher
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

from app.core.crop_i18n import enrich_crop_name, enrich_scheme, enrich_timeline
from app.engines.fertilizer import calculate_fertilizer_plan
from app.engines.hydrology import calculate_water_management
from app.engines.market import get_market_intelligence
from app.engines.recommender import _gaussian_band_fit, get_crop_knowledge, get_rf_model
from app.engines.weather import fetch_weather, find_district_by_name
from app.ml.ood_detector import detect_ood_inputs
from app.ml.xai_explainer import (
    FEATURES,
    IRRIGATION_HI,
    IRRIGATION_MR,
    SAABAS_ATTRIBUTION_NOTE,
    SEASON_HI,
    SEASON_MR,
    SOIL_TYPE_HI,
    SOIL_TYPE_MR,
    WATER_AVAIL_HI,
    WATER_AVAIL_MR,
    compute_tree_contributions,
)

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

_SCHEMES_CACHE: list[dict] | None = None

RISK_MR = {
    "Low": "कमी",
    "Low - Moderate": "कमी - मध्यम",
    "Moderate": "मध्यम",
    "Moderate - High": "मध्यम - जास्त",
}

CROP_DESCRIPTIONS_EXTRA_EN = {
    "soybean": "Major Kharif oilseed-pulse crop well suited to Maharashtra's black soils and moderate monsoon regions.",
    "cotton": "Key commercial fiber crop requiring warm temperatures, deep black soil, and careful pest monitoring.",
    "maize": "Versatile multi-season cereal crop adaptable to Kharif, Rabi, and Summer with timely moisture.",
    "pigeonpeas": "Deep-rooted drought-resilient pulse (Tur) widely grown in Marathwada and Vidarbha.",
    "groundnut": "Oilseed legume thriving in well-drained loamy soils during Kharif and Summer.",
    "rice": "High-water staple cereal suited to high-rainfall Konkan, eastern Vidarbha, and irrigated zones.",
    "chickpea": "Primary cool-season Rabi pulse (Harbhara) valued for residual moisture efficiency.",
    "mungbean": "Short-duration green gram ideal for Kharif or Summer crop rotation.",
    "blackgram": "Fast-maturing Kharif/Summer pulse suited to well-drained black and loamy soils.",
    "lentil": "Cool-season Rabi pulse with low seasonal water demand.",
    "wheat": "Cool-season Rabi cereal sensitive to terminal heat stress and alkaline/acidic extremes.",
    "sugarcane": "Long-duration, water-intensive cash crop best suited to assured irrigation zones.",
    "pomegranate": "High-value horticultural fruit crop favoring semi-arid climates and drip irrigation.",
    "banana": "Year-round tropical fruit crop requiring assured irrigation, wind protection, and rich nutrition.",
    "mango": "Perennial fruit crop thriving in lateritic/red soils with warm dry flowering conditions.",
    "grapes": "Specialty horticultural crop sensitive to unseasonal rain during flowering and berry maturity.",
    "watermelon": "Fast-growing warm-season cucurbit suited to well-drained sandy loam soils.",
    "muskmelon": "Warm-season fruit crop sensitive to excess humidity during ripening.",
    "orange": "Signature Vidarbha mandarin requiring well-drained soils and careful Phytophthora management.",
    "papaya": "Tropical fruit crop highly sensitive to waterlogging even for short periods.",
    "coconut": "Coastal perennial palm thriving in humid climates and lateritic/sandy soils.",
    "coffee": "Shade-grown perennial plantation crop suited to humid, cool, well-drained acidic soils.",
}

CROP_DESCRIPTIONS_EXTRA_MR = {
    "soybean": "महाराष्ट्रातील काळ्या जमिनीसाठी आणि मध्यम पावसाच्या भागांसाठी उपयुक्त प्रमुख खरीप तेलबिया व कडधान्य पीक.",
    "cotton": "उबदार तापमान, खोल काळी जमीन व नियमित कीड नियंत्रणाची गरज असलेले प्रमुख नगदी पीक.",
    "maize": "योग्य ओलावा उपलब्ध असल्यास खरीप, रब्बी व उन्हाळी अशा तिन्ही हंगामांत घेता येणारे बहुपयोगी धान्य पीक.",
    "pigeonpeas": "मराठवाडा व विदर्भात मोठ्या प्रमाणात घेतले जाणारे खोल मुळांचे दुष्काळ सहनशील कडधान्य पीक.",
    "groundnut": "चांगल्या निचऱ्याच्या पोयट्या जमिनीत खरीप व उन्हाळी हंगामात घेतले जाणारे तेलबिया पीक.",
    "rice": "जास्त पावसाच्या कोकण, पूर्व विदर्भ व सिंचन भागांसाठी योग्य जास्त पाण्याची गरज असलेले मुख्य पीक.",
    "chickpea": "जमिनीतील उरलेल्या ओलाव्याचा कार्यक्षम वापर करणारे प्रमुख रब्बी कडधान्य पीक (हरभरा).",
    "mungbean": "पीक फेरपालटासाठी आदर्श असलेले कमी कालावधीचे खरीप व उन्हाळी कडधान्य पीक.",
    "blackgram": "चांगल्या निचऱ्याच्या काळ्या व पोयट्या जमिनीत झपाट्याने येणारे कडधान्य पीक.",
    "lentil": "कमी पाण्याची गरज असलेले थंड हवामानातील रब्बी कडधान्य पीक.",
    "wheat": "थंड हवामानातील रब्बी धान्य पीक; अति उष्णता व सामूतील तफावतीस संवेदनशील.",
    "sugarcane": "शाश्वत सिंचन असलेल्या भागांसाठी योग्य दीर्घकालीन व जास्त पाण्याची गरज असलेले नगदी पीक.",
    "pomegranate": "अर्ध-शुष्क हवामान व ठिबक सिंचनास अनुकूल असलेले उच्च मूल्याचे फळपीक.",
    "banana": "शाश्वत सिंचन, वारा संरक्षण आणि संतुलित अन्नद्रव्यांची गरज असलेले बारमाही फळपीक.",
    "mango": "जांभा व तांबड्या जमिनीत आणि उबदार कोरड्या मोहोर हवामानात वाढणारे फळपीक.",
    "grapes": "विशेष फळपीक; मोहोर व मणी पक्वतेच्या काळात अवकाळी पावसास संवेदनशील.",
    "watermelon": "चांगल्या निचऱ्याच्या वालुकामय पोयट्या जमिनीत झपाट्याने वाढणारे उन्हाळी वेलवर्गीय पीक.",
    "muskmelon": "उन्हाळी फळपीक; पक्वतेच्या काळात जास्त आर्द्रतेस संवेदनशील.",
    "orange": "विदर्भातील प्रसिद्ध संत्रा पीक; चांगल्या निचऱ्याची जमीन व डिंक्या रोग व्यवस्थापनाची गरज.",
    "papaya": "पाणी साचण्यास अत्यंत संवेदनशील असलेले उष्णकटिबंधीय फळपीक.",
    "coconut": "दमट किनारी हवामान व जांभा/वालुकामय जमिनीत वाढणारे बारमाही पीक.",
    "coffee": "दमट, थंड, चांगल्या निचऱ्याच्या व किंचित आम्लधर्मी जमिनीत सावलीत वाढणारे बागायती पीक.",
}


def _load_schemes() -> list[dict]:
    global _SCHEMES_CACHE
    if _SCHEMES_CACHE is None:
        with open(DATA_DIR / "schemes.json", "r", encoding="utf-8") as f:
            _SCHEMES_CACHE = json.load(f)
    return _SCHEMES_CACHE


RISK_HI = {
    "Low": "कम",
    "Low - Moderate": "कम - मध्यम",
    "Moderate": "मध्यम",
    "Moderate - High": "मध्यम - अधिक",
}


def search_crops(query: str = "") -> list[dict]:
    """Fuzzy + substring trilingual (EN/MR/HI) search across all 22 crops without modifying crop_knowledge.json."""
    kb = get_crop_knowledge()
    q = (query or "").strip().lower()
    items = []
    for key, info in kb.items():
        enriched_name = enrich_crop_name(key, info["name"])
        name_en = enriched_name["en"]
        name_mr = enriched_name["mr"]
        name_hi = enriched_name["hi"]
        score = 1.0
        if q:
            hay_en = f"{key} {name_en}".lower()
            hay_mr = name_mr.lower()
            hay_hi = name_hi.lower()
            if q == key or q == name_en.lower() or q == hay_mr or q == hay_hi:
                score = 2.0
            elif q in hay_en or q in hay_mr or q in hay_hi:
                score = 1.5
            else:
                ratio_en = max(
                    SequenceMatcher(None, q, key).ratio(),
                    SequenceMatcher(None, q, name_en.lower()).ratio(),
                )
                ratio_mr = SequenceMatcher(None, q, hay_mr).ratio()
                ratio_hi = SequenceMatcher(None, q, hay_hi).ratio()
                score = max(ratio_en, ratio_mr, ratio_hi)
                if score < 0.42:
                    continue
        items.append({
            "crop_key": key,
            "name": enriched_name,
            "description": {
                "en": CROP_DESCRIPTIONS_EXTRA_EN.get(key, f"{name_en} cultivation profile from the KRISHIVED crop knowledge base."),
                "mr": CROP_DESCRIPTIONS_EXTRA_MR.get(key, f"{name_mr} पिकाची कृषीवेद ज्ञानकोशातील माहिती."),
                "hi": CROP_DESCRIPTIONS_EXTRA_EN.get(key, f"{name_hi} फसल की कृषिवेद जानकारी।"),
            },
            "color": info["color"],
            "seasons": info["seasons"],
            "soil_types": info["soil_types"],
            "duration_days": info["duration_days"],
            "water_mm": info["water_mm"],
            "risk_level": {
                "en": info["risk_level"],
                "mr": RISK_MR.get(info["risk_level"], info["risk_level"]),
                "hi": RISK_HI.get(info["risk_level"], info["risk_level"]),
            },
            "_match_score": round(score, 3),
        })
    if q:
        items.sort(key=lambda r: (-r["_match_score"], r["name"]["en"]))
    else:
        items.sort(key=lambda r: r["name"]["en"])
    for item in items:
        item.pop("_match_score", None)
    return items


def _classify_nutrient_status(value: Optional[float], bounds: list[float]) -> tuple[str, dict]:
    lo, hi = float(bounds[0]), float(bounds[1])
    if value is None:
        return "missing", {
            "en": "Not provided. Add a Soil Health Card measurement for accurate comparison.",
            "mr": "माहिती दिलेली नाही. अचूक तुलनेसाठी मृदा आरोग्य पत्रिकेतील मूल्य भरा.",
            "hi": "जानकारी उपलब्ध नहीं। सटीक तुलना के लिए मृदा स्वास्थ्य कार्ड का मान दर्ज करें।",
        }
    v = float(value)
    if v < lo:
        return "low", {
            "en": f"Below documented crop band ({lo}–{hi}).",
            "mr": f"नोंदवलेल्या पीक मर्यादेपेक्षा ({lo}–{hi}) कमी आहे.",
            "hi": f"निर्धारित फसल सीमा ({lo}–{hi}) से कम है।",
        }
    if v > hi:
        return "high", {
            "en": f"Above documented crop band ({lo}–{hi}).",
            "mr": f"नोंदवलेल्या पीक मर्यादेपेक्षा ({lo}–{hi}) जास्त आहे.",
            "hi": f"निर्धारित फसल सीमा ({lo}–{hi}) से अधिक है।",
        }
    return "adequate", {
        "en": f"Within documented crop band ({lo}–{hi}).",
        "mr": f"नोंदवलेल्या पीक मर्यादेत ({lo}–{hi}) आहे.",
        "hi": f"निर्धारित फसल सीमा ({lo}–{hi}) के भीतर है।",
    }


def _build_soil_analysis(crop_info: dict, payload: dict) -> dict:
    opt = crop_info["optimal"]
    specs = [
        ("ph", {"en": "Soil pH", "mr": "जमिनीचा सामू (pH)", "hi": "मिट्टी का pH"}, "", payload.get("ph"), opt["ph"]),
        ("N", {"en": "Nitrogen (N)", "mr": "नत्र (N)", "hi": "नाइट्रोजन (N)"}, "kg/acre", payload.get("nitrogen"), opt["N"]),
        ("P", {"en": "Phosphorus (P)", "mr": "स्फुरद (P)", "hi": "फॉस्फोरस (P)"}, "kg/acre", payload.get("phosphorus"), opt["P"]),
        ("K", {"en": "Potassium (K)", "mr": "पालाश (K)", "hi": "पोटैशियम (K)"}, "kg/acre", payload.get("potassium"), opt["K"]),
    ]
    parameters = []
    missing_fields = []
    for key, label, unit, val, bounds in specs:
        status, note = _classify_nutrient_status(val, bounds)
        if status == "missing":
            missing_fields.append(key)
        parameters.append({
            "parameter": key,
            "label": label,
            "unit": unit,
            "supplied_value": round(float(val), 2) if val is not None else None,
            "optimal_min": bounds[0],
            "optimal_max": bounds[1],
            "status": status,
            "note": note,
        })

    soil_type = payload.get("soil_type")
    soil_type_match = None
    if soil_type:
        soil_type_match = soil_type in crop_info["soil_types"]

    return {
        "soil_type_supplied": soil_type,
        "soil_type_mr": SOIL_TYPE_MR.get(soil_type, soil_type) if soil_type else None,
        "soil_type_hi": SOIL_TYPE_HI.get(soil_type, soil_type) if soil_type else None,
        "preferred_soil_types": crop_info["soil_types"],
        "soil_type_match": soil_type_match,
        "parameters": parameters,
        "missing_fields": missing_fields,
        "has_complete_soil_test": len(missing_fields) == 0,
        "source_note": {
            "en": "Thresholds come from the KRISHIVED crop knowledge base (synthetic reference bands). Confirm exact deficiencies with an accredited Soil Health Card lab test.",
            "mr": "मर्यादा कृषीवेद पीक ज्ञानकोशातून (संदर्भ डेटा) घेतल्या आहेत. अचूक कमतरतेसाठी अधिकृत मृदा आरोग्य पत्रिका प्रयोगशाळा तपासणी करा.",
            "hi": "ये सीमाएं कृषिवेद फसल ज्ञानकोश (सिंथेटिक संदर्भ सीमाएं) से ली गई हैं। सटीक कमी जानने के लिए मान्यता प्राप्त मृदा स्वास्थ्य कार्ड जांच कराएं।",
        },
    }


def _compute_suitability_section(
    crop_info: dict,
    payload: dict,
    weather_info: Optional[dict],
) -> dict:
    """
    Computes crop suitability without inventing missing soil values.
    - When N, P, K, pH, temperature, humidity, rainfall_mm are all available, runs the RF model once
      and attaches additive Saabas tree-path attributions.
    - Otherwise scores strictly from available context signals and discloses ml_probability_pct = None.
    """
    opt = crop_info["optimal"]
    crop_key = crop_info["key"]
    names = enrich_crop_name(crop_key, crop_info["name"])
    crop_en = names["en"]
    crop_mr = names["mr"]
    crop_hi = names["hi"]

    temp = weather_info.get("temperature") if weather_info else None
    humidity = weather_info.get("humidity") if weather_info else None
    rainfall_mm = weather_info.get("seasonal_rainfall_mm") if weather_info else None

    ph = payload.get("ph")
    n = payload.get("nitrogen")
    p = payload.get("phosphorus")
    k = payload.get("potassium")
    soil_type = payload.get("soil_type")
    season = payload.get("season")
    water_avail = payload.get("water_availability")

    supporting: list[dict] = []
    cautions: list[dict] = []
    missing_inputs: list[str] = []
    weighted_terms: list[tuple[float, float]] = []  # (weight, score_0_to_1)

    # Season
    if season:
        season_mr = SEASON_MR.get(season, season)
        season_hi = SEASON_HI.get(season, season)
        if season in crop_info["seasons"] or "Whole Year" in crop_info["seasons"]:
            s_fit = 1.0 if season in crop_info["seasons"] else 0.85
            supporting.append({
                "key": "season",
                "en": f"Selected {season} season fits {crop_en}'s documented sowing calendar.",
                "mr": f"निवडलेला {season_mr} हंगाम {crop_mr} च्या पेरणी वेळापत्रकाशी जुळतो.",
                "hi": f"चुना गया {season_hi} मौसम {crop_hi} की बुवाई समय-सारणी के अनुकूल है।",
            })
        else:
            s_fit = 0.28
            cautions.append({
                "key": "season",
                "en": f"{crop_en} is documented for {', '.join(crop_info['seasons'])}, not {season}.",
                "mr": f"{crop_mr} हे {', '.join(SEASON_MR.get(x, x) for x in crop_info['seasons'])} हंगामातील पीक आहे ({season_mr} नाही).",
                "hi": f"{crop_hi} मुख्यतः {', '.join(SEASON_HI.get(x, x) for x in crop_info['seasons'])} मौसम की फसल है ({season_hi} नहीं)।",
            })
        weighted_terms.append((0.30, s_fit))
    else:
        missing_inputs.append("season")

    # Soil type
    if soil_type:
        soil_mr = SOIL_TYPE_MR.get(soil_type, soil_type)
        soil_hi = SOIL_TYPE_HI.get(soil_type, soil_type)
        if soil_type in crop_info["soil_types"]:
            st_fit = 1.0
            supporting.append({
                "key": "soil_type",
                "en": f"{soil_type} is listed among preferred soils for {crop_en}.",
                "mr": f"{soil_mr} ही जमीन {crop_mr} साठी अनुकूल जमिनींपैकी एक आहे.",
                "hi": f"{soil_hi} मिट्टी {crop_hi} के लिए उपयुक्त मिट्टी के प्रकारों में शामिल है।",
            })
        else:
            st_fit = 0.58
            cautions.append({
                "key": "soil_type",
                "en": f"{soil_type} is outside preferred soils ({', '.join(crop_info['soil_types'])}).",
                "mr": f"{soil_mr} ही पसंतीच्या जमिनींपैकी ({', '.join(SOIL_TYPE_MR.get(x, x) for x in crop_info['soil_types'])}) नाही.",
                "hi": f"{soil_hi} पसंदीदा मिट्टी ({', '.join(SOIL_TYPE_HI.get(x, x) for x in crop_info['soil_types'])}) से बाहर है।",
            })
        weighted_terms.append((0.18, st_fit))
    else:
        missing_inputs.append("soil_type")

    # Water availability
    w_lo, w_hi = crop_info["water_mm"]
    w_mid = (w_lo + w_hi) / 2.0
    if water_avail:
        wa_mr = WATER_AVAIL_MR.get(water_avail, water_avail)
        wa_hi = WATER_AVAIL_HI.get(water_avail, water_avail)
        if water_avail == "Low":
            w_fit = 1.0 if w_mid <= 550 else (0.72 if w_mid <= 750 else 0.35)
        elif water_avail == "Moderate":
            w_fit = 1.0 if w_mid <= 950 else 0.62
        else:
            w_fit = 1.0 if w_mid >= 500 else 0.85
        if w_fit >= 0.8:
            supporting.append({
                "key": "water",
                "en": f"{water_avail} water availability supports {crop_en}'s {w_lo}–{w_hi} mm seasonal demand.",
                "mr": f"{wa_mr} पाणी उपलब्धता {crop_mr} च्या {w_lo}–{w_hi} मिमी हंगामी गरजेस पूरक आहे.",
                "hi": f"{wa_hi} जल उपलब्धता {crop_hi} की {w_lo}–{w_hi} मिमी मौसमी मांग के अनुकूल है।",
            })
        else:
            cautions.append({
                "key": "water",
                "en": f"{water_avail} water availability may fall short of {crop_en}'s {w_lo}–{w_hi} mm demand.",
                "mr": f"{wa_mr} पाणी उपलब्धता {crop_mr} च्या {w_lo}–{w_hi} मिमी गरजेच्या तुलनेत कमी पडू शकते.",
                "hi": f"{wa_hi} जल उपलब्धता {crop_hi} की {w_lo}–{w_hi} मिमी मांग से कम पड़ सकती है।",
            })
        weighted_terms.append((0.24, w_fit))
    else:
        missing_inputs.append("water_availability")

    # Individual numeric agronomic band fits (only for provided fields!)
    band_checks = [
        ("ph", ph, opt["ph"], "Soil pH", "जमिनीचा सामू (pH)", "मिट्टी का pH"),
        ("nitrogen", n, opt["N"], "Nitrogen (N)", "नत्र (N)", "नाइट्रोजन (N)"),
        ("phosphorus", p, opt["P"], "Phosphorus (P)", "स्फुरद (P)", "फॉस्फोरस (P)"),
        ("potassium", k, opt["K"], "Potassium (K)", "पालाश (K)", "पोटैशियम (K)"),
        ("temperature", temp, opt["temperature"], "Temperature", "तापमान", "तापमान"),
        ("humidity", humidity, opt["humidity"], "Humidity", "आर्द्रता", "आर्द्रता"),
        ("rainfall_mm", rainfall_mm, opt["rainfall"], "Seasonal rainfall", "हंगामी पाऊस", "मौसमी वर्षा"),
    ]
    present_fits = []
    for f_key, f_val, f_band, en_lbl, mr_lbl, hi_lbl in band_checks:
        if f_val is None:
            missing_inputs.append(f_key)
            continue
        fit = _gaussian_band_fit(float(f_val), f_band[0], f_band[1])
        present_fits.append(fit)
        if f_band[0] <= float(f_val) <= f_band[1]:
            if f_key in ("ph", "temperature", "rainfall_mm"):
                supporting.append({
                    "key": f_key,
                    "en": f"{en_lbl} ({float(f_val):.1f}) lies inside the documented band ({f_band[0]}–{f_band[1]}).",
                    "mr": f"{mr_lbl} ({float(f_val):.1f}) नोंदवलेल्या श्रेणीत ({f_band[0]}–{f_band[1]}) आहे.",
                    "hi": f"{hi_lbl} ({float(f_val):.1f}) संदर्भ सीमा ({f_band[0]}–{f_band[1]}) के भीतर है।",
                })
        elif fit < 0.72:
            cautions.append({
                "key": f_key,
                "en": f"{en_lbl} ({float(f_val):.1f}) is outside the documented band ({f_band[0]}–{f_band[1]}).",
                "mr": f"{mr_lbl} ({float(f_val):.1f}) नोंदवलेल्या श्रेणीबाहेर ({f_band[0]}–{f_band[1]}) आहे.",
                "hi": f"{hi_lbl} ({float(f_val):.1f}) संदर्भ सीमा ({f_band[0]}–{f_band[1]}) से बाहर है।",
            })
    if present_fits:
        weighted_terms.append((0.28, float(np.mean(present_fits))))

    total_w = sum(w for w, _ in weighted_terms)
    context_pct = round((sum(w * s for w, s in weighted_terms) / total_w) * 100.0, 1) if total_w > 0 else 50.0

    # Run ML model ONLY when all 7 features are genuinely present (no invented defaults)
    all_7_present = all(v is not None for v in (n, p, k, temp, humidity, ph, rainfall_mm))
    ml_prob_pct: Optional[float] = None
    saabas_payload: Optional[dict] = None
    score_basis = "context-only-missing-soil-features"

    if all_7_present:
        rf = get_rf_model()
        classes = list(rf.classes_)
        if crop_key in classes:
            idx = classes.index(crop_key)
            x_df = pd.DataFrame(
                [[float(n), float(p), float(k), float(temp), float(humidity), float(ph), float(rainfall_mm)]],
                columns=FEATURES,
            )
            ml_prob_pct = round(float(rf.predict_proba(x_df)[0][idx] * 100.0), 1)
            saabas = compute_tree_contributions(rf, x_df.to_numpy(), idx)
            saabas_payload = {
                "base_probability_pct": saabas["base_probability_pct"],
                "predicted_probability_pct": saabas["predicted_probability_pct"],
                "attribution_method": saabas["attribution_method"],
                "attribution_note": saabas["attribution_note"],
                "feature_contributions": saabas["feature_contributions"],
            }
            # Same transparent linear formula as recommender.py (no step inflation, no clipping)
            suitability_pct = round(0.40 * ml_prob_pct + 0.60 * context_pct, 1)
            score_basis = "ml-and-context"
        else:
            suitability_pct = round(context_pct, 1)
    else:
        suitability_pct = round(context_pct, 1)

    if suitability_pct >= 70:
        category = {"code": "high", "en": "Strong Fit", "mr": "उच्च अनुकूलता", "hi": "उच्च अनुकूलता"}
    elif suitability_pct >= 50:
        category = {"code": "moderate", "en": "Moderate Fit", "mr": "मध्यम अनुकूलता", "hi": "मध्यम अनुकूलता"}
    else:
        category = {"code": "low", "en": "Low Fit / Caution", "mr": "कमी अनुकूलता / सावधगिरी", "hi": "कम अनुकूलता / सावधानी"}

    score_explanation = (
        {
            "en": "Linear Recommendation Fit Score = 0.40 × raw Random Forest vote share + 0.60 × contextual suitability (season, soil, water, feature bands). Indicative decision support only — NOT a probability or guarantee of crop success, yield, or profitability.",
            "mr": "रेषीय शिफारस गुणांक = ०.४० × Random Forest मॉडेल मते + ०.६० × संदर्भ अनुकूलता (हंगाम, जमीन, पाणी, घटक श्रेणी). हे केवळ मार्गदर्शक निर्णय सहाय्य आहे — यशाची, उत्पादनाची किंवा नफ्याची हमी नाही.",
            "hi": "रैखिक अनुशंसा फिट स्कोर = 0.40 × Random Forest वोट शेयर + 0.60 × संदर्भ उपयुक्तता (मौसम, मिट्टी, जल, घटक सीमाएं)। यह केवल संकेतात्मक निर्णय सहायता है — सफलता, उपज या लाभ की गारंटी नहीं।",
        }
        if all_7_present
        else {
            "en": f"Context-only estimate based on available inputs (ML model skipped because {', '.join(missing_inputs)} were not provided; no values were fabricated).",
            "mr": f"उपलब्ध माहितीवर आधारित संदर्भ अंदाज ({', '.join(missing_inputs)} दिले नसल्यामुळे ML मॉडेल चालवलेले नाही व कोणतेही मूल्य गृहीत धरलेले नाही).",
            "hi": f"उपलब्ध इनपुट पर आधारित केवल संदर्भ अनुमान ({', '.join(missing_inputs)} नहीं दिए गए इसलिए ML मॉडल नहीं चलाया गया और कोई मान नहीं गढ़ा गया)।",
        }
    )

    ood_warning = detect_ood_inputs({
        "nitrogen": n,
        "phosphorus": p,
        "potassium": k,
        "temperature": temp,
        "humidity": humidity,
        "ph": ph,
        "rainfall_mm": rainfall_mm,
    })

    return {
        "recommendation_fit_score": suitability_pct,
        "suitability_pct": suitability_pct,  # Legacy alias of recommendation_fit_score (NOT a probability)
        "category": category,
        "score_basis": score_basis,
        "ml_probability_pct": ml_prob_pct,
        "context_score_pct": context_pct,
        "contextual_suitability_pct": context_pct,
        "supporting_factors": supporting,
        "limitations_and_cautions": cautions,
        "missing_inputs": sorted(set(missing_inputs)),
        "score_explanation": score_explanation,
        "attribution": saabas_payload,
        "attribution_note": SAABAS_ATTRIBUTION_NOTE,
        "ood_warning": ood_warning,
    }


def _match_relevant_schemes(crop_info: dict, payload: dict) -> list[dict]:
    schemes = _load_schemes()
    irr = payload.get("irrigation_method")
    soil_missing = any(payload.get(k) is None for k in ("nitrogen", "phosphorus", "potassium", "ph"))
    matched = []
    for s in schemes:
        sid = s["id"]
        reason = None
        if sid == "pmksy":
            if irr in ("Drip", "Sprinkler"):
                reason = {
                    "en": f"Relevant because you selected {irr} micro-irrigation (subject to official eligibility rules).",
                    "mr": f"तुम्ही {IRRIGATION_MR.get(irr, irr)} सिंचन निवडल्यामुळे ही योजना संबंधित आहे (अधिकृत पात्रता अटींनुसार).",
                    "hi": f"आपके द्वारा {IRRIGATION_HI.get(irr, irr)} सूक्ष्म सिंचाई चुनने के कारण यह योजना प्रासंगिक है (आधिकारिक पात्रता नियमों के अधीन)।",
                }
            else:
                reason = {
                    "en": "Relevant if considering subsidized Drip or Sprinkler upgrades for water efficiency.",
                    "mr": "पाणी बचतीसाठी ठिबक किंवा तुषार सिंचनावर अनुदान विचारात असल्यास उपयुक्त.",
                    "hi": "जल बचत हेतु सब्सिडी वाले ड्रिप या स्प्रिंकलर उन्नयन पर विचार करने पर उपयोगी।",
                }
        elif sid == "shc":
            reason = (
                {
                    "en": "Strongly relevant because soil test values (N/P/K/pH) are incomplete.",
                    "mr": "माती परीक्षण मूल्ये (N/P/K/pH) अपूर्ण असल्यामुळे अत्यंत उपयुक्त.",
                    "hi": "मिट्टी जांच मान (N/P/K/pH) अधूरे होने के कारण यह योजना अत्यंत उपयोगी है।",
                }
                if soil_missing
                else {
                    "en": "Supports periodic soil testing every 2 years to refine fertilizer doses.",
                    "mr": "दर २ वर्षांनी माती परीक्षण करून खत मात्रा अचूक ठेवण्यास उपयुक्त.",
                    "hi": "उर्वरक मात्रा सटीक रखने के लिए हर 2 वर्ष में मिट्टी जांच में सहायक।",
                }
            )
        elif sid == "pmfby":
            reason = {
                "en": "General crop insurance option for notified crops and areas (verify crop notification before deadline).",
                "mr": "अधिसूचित पिके व क्षेत्रासाठी पीक विमा पर्याय (मुदतीपूर्वी अधिसूचना तपासा).",
                "hi": "अधिसूचित फसलों और क्षेत्रों के लिए सामान्य फसल बीमा विकल्प (अंतिम तिथि से पहले अधिसूचना जांचें)।",
            }
        elif sid == "e-nam":
            reason = {
                "en": "Digital mandi auction portal useful when comparing prices at integrated APMCs.",
                "mr": "ई-नाम संलग्न बाजार समित्यांत दर तुलना व विक्रीसाठी उपयुक्त.",
                "hi": "एकीकृत APMC मंडियों में भाव तुलना और बिक्री हेतु डिजिटल मंडी पोर्टल।",
            }
        elif sid == "pm-kisan":
            reason = {
                "en": "General income support scheme for eligible landholding farmer families.",
                "mr": "पात्र भूधारक शेतकरी कुटुंबांसाठी सामान्य उत्पन्न सहाय्य योजना.",
                "hi": "पात्र भूमिधारक किसान परिवारों के लिए सामान्य आय सहायता योजना।",
            }

        enriched_s = enrich_scheme(s)
        matched.append({
            "id": sid,
            "code": enriched_s["code"],
            "name": enriched_s["name"],
            "category": enriched_s["category"],
            "benefits": enriched_s["benefits"],
            "portal_url": enriched_s["portal_url"],
            "portal_label": enriched_s["portal_label"],
            "relevance_note": reason,
            "eligibility_disclaimer": {
                "en": "Eligibility is NOT guaranteed; confirm directly on the official government portal.",
                "mr": "पात्रतेची हमी नाही; अधिकृत शासकीय पोर्टलवर थेट खात्री करा.",
                "hi": "पात्रता की गारंटी नहीं है; सीधे आधिकारिक सरकारी पोर्टल पर पुष्टि करें।",
            },
        })
    return matched


def _build_action_plan(
    crop_info: dict,
    suitability: dict,
    soil_analysis: dict,
    fertilizer: dict,
    weather_section: dict,
    schemes: list[dict],
) -> list[dict]:
    actions: list[dict] = []
    crop_names = enrich_crop_name(crop_info.get("key", ""), crop_info["name"])

    if not soil_analysis["has_complete_soil_test"]:
        actions.append({
            "priority": "high",
            "title": {"en": "Obtain Soil Health Card Test", "mr": "मृदा आरोग्य पत्रिका तपासणी करा", "hi": "मृदा स्वास्थ्य कार्ड जांच कराएं"},
            "detail": {
                "en": f"Missing soil inputs ({', '.join(soil_analysis['missing_fields'])}). Complete a lab soil test before applying chemical fertilizers.",
                "mr": f"माती परीक्षणाची माहिती अपूर्ण आहे ({', '.join(soil_analysis['missing_fields'])}). रासायनिक खते देण्यापूर्वी प्रयोगशाळा तपासणी करा.",
                "hi": f"मिट्टी जांच के मान अधूरे हैं ({', '.join(soil_analysis['missing_fields'])})। रासायनिक उर्वरक डालने से पहले प्रयोगशाला जांच पूरी करें।",
            },
        })

    if suitability["category"]["code"] == "low":
        actions.append({
            "priority": "high",
            "title": {"en": "Review Caution Factors Before Sowing", "mr": "पेरणीपूर्वी सावधगिरीचे मुद्दे तपासा", "hi": "बुवाई से पहले सावधानियों की समीक्षा करें"},
            "detail": {
                "en": "Current farm conditions show low alignment for this crop. Consider comparing alternatives before investing.",
                "mr": "सध्याची परिस्थिती या पिकासाठी कमी अनुकूल आहे. गुंतवणुकीपूर्वी पर्यायी पिकांची तुलना करा.",
                "hi": "वर्तमान खेत परिस्थितियां इस फसल के लिए कम अनुकूल हैं। निवेश से पहले अन्य विकल्पों की तुलना करें।",
            },
        })

    if weather_section.get("rain_alert_active"):
        actions.append({
            "priority": "high",
            "title": {"en": "Hold Fertilizer & Spraying During Rain Window", "mr": "पावसाच्या शक्यतेदरम्यान खत व फवारणी थांबवा", "hi": "वर्षा संभावना के दौरान उर्वरक और छिड़काव रोकें"},
            "detail": {
                "en": "Forecast shows elevated rain risk over the next 5 days; delaying basal/top-dressing reduces leaching loss.",
                "mr": "पुढील ५ दिवसांत पावसाची शक्यता अधिक आहे; खत देणे पुढे ढकलल्यास अन्नद्रव्ये वाहून जाण्याचे नुकसान टळेल.",
                "hi": "अगले 5 दिनों में वर्षा की अधिक संभावना है; उर्वरक देना टालने से पोषक तत्वों का बहाव रुकेगा।",
            },
        })

    ph_param = next((p for p in soil_analysis["parameters"] if p["parameter"] == "ph"), None)
    if ph_param and ph_param["status"] in ("low", "high"):
        actions.append({
            "priority": "medium",
            "title": {"en": "Buffer Soil pH Before Sowing", "mr": "पेरणीपूर्वी जमिनीचा सामू (pH) संतुलित करा", "hi": "बुवाई से पहले मिट्टी का pH संतुलित करें"},
            "detail": {
                "en": "Consult your local Krishi Vigyan Kendra (KVK) for appropriate lime, gypsum, or organic amendment based on lab test results.",
                "mr": "प्रयोगशाळा अहवालानुसार चुना, जिप्सम किंवा सेंद्रिय खत वापराबाबत स्थानिक कृषी विज्ञान केंद्राचा (KVK) सल्ला घ्या.",
                "hi": "प्रयोगशाला रिपोर्ट के अनुसार चूना, जिप्सम या जैविक सुधार हेतु अपने स्थानीय कृषि विज्ञान केंद्र (KVK) से सलाह लें।",
            },
        })

    if fertilizer.get("available"):
        actions.append({
            "priority": "medium",
            "title": {"en": "Follow Split Fertilizer Schedule", "mr": "टप्प्याटप्प्याने खत वेळापत्रक पाळा", "hi": "चरणबद्ध उर्वरक अनुसूची अपनाएं"},
            "detail": {
                "en": "Divide Nitrogen (Urea) across basal and top-dressing stages rather than applying in one dose.",
                "mr": "नत्रयुक्त खत (युरिया) एकाच वेळी न देता पायाभूत व वरखत हप्त्यांत विभागून द्या.",
                "hi": "नाइट्रोजन (यूरिया) को एक बार में डालने के बजाय आधार और टॉप-ड्रेसिंग किस्तों में बांटकर दें।",
            },
        })

    actions.append({
        "priority": "medium",
        "title": {"en": "Verify Live Mandi Rates & Insurance Window", "mr": "थेट बाजारभाव व पीक विमा मुदत तपासा", "hi": "लाइव मंडी भाव और बीमा अवधि जांचें"},
        "detail": {
            "en": "Check live auction prices at your local APMC/e-NAM portal and verify PMFBY cut-off dates before sowing.",
            "mr": "विक्रीपूर्वी स्थानिक बाजार समिती / e-NAM पोर्टलवर प्रत्यक्ष दर तपासा आणि पेरणीपूर्वी PMFBY मुदत पहा.",
            "hi": "बिक्री से पहले अपनी स्थानीय मंडी / e-NAM पोर्टल पर लाइव भाव जांचें और बुवाई से पहले PMFBY अंतिम तिथि देखें।",
        },
    })

    wl_hi_map = {
        "Low": "कम",
        "Low-Moderate": "कम-मध्यम",
        "Moderate": "मध्यम",
        "Moderate-High": "मध्यम-उच्च",
        "High": "उच्च",
        "Very High": "अत्यधिक उच्च",
    }
    wl_hi = wl_hi_map.get(crop_info["waterlogging_sensitivity"], crop_info["waterlogging_sensitivity"])
    actions.append({
        "priority": "low",
        "title": {"en": "Inspect Drainage & Pest Monitoring Plan", "mr": "निचरा व्यवस्था व कीड निरीक्षण नियोजन", "hi": "जल निकासी और कीट निगरानी योजना जांचें"},
        "detail": {
            "en": f"Waterlogging sensitivity for {crop_names['en']} is {crop_info['waterlogging_sensitivity']}. Keep field drainage channels clear.",
            "mr": f"{crop_names['mr']} पिकाची पाणी साचण्याची संवेदनशीलता {crop_info['waterlogging_sensitivity']} आहे; शेतात निचरा चारी मोकळी ठेवा.",
            "hi": f"{crop_names['hi']} फसल में जलभराव संवेदनशीलता {wl_hi} है; खेत की जल निकासी नालियां साफ रखें।",
        },
    })
    return actions


async def run_crop_analysis(crop_key: str, payload: dict) -> Optional[dict]:
    kb = get_crop_knowledge()
    key = crop_key.lower().strip()
    if key not in kb:
        return None
    crop_info = kb[key]

    # 1. Weather lookup (graceful degradation; distinguishes current vs forecast)
    weather_raw = None
    weather_error = None
    try:
        dist = payload.get("district")
        lat = payload.get("latitude")
        lon = payload.get("longitude")
        season = payload.get("season") or "Kharif"
        mode = "gps" if (lat is not None and lon is not None and not dist) else "district"
        weather_raw = await fetch_weather(
            district=dist,
            latitude=lat,
            longitude=lon,
            season=season,
            mode=mode,
        )
    except Exception as exc:
        weather_error = str(exc) or exc.__class__.__name__

    # Build soil analysis (never fabricates missing N/P/K/pH)
    soil_analysis = _build_soil_analysis(crop_info, payload)

    # Build suitability (runs RF only when all 7 features exist)
    suitability = _compute_suitability_section(crop_info, payload, weather_raw)

    # Build irrigation section (uses existing FAO-56 engine only when weather exists)
    acres_supplied = payload.get("land_area_acres")
    eff_acres = float(acres_supplied) if acres_supplied is not None else 1.0
    if weather_raw is not None:
        hydro_input = {
            "land_area_acres": eff_acres,
            "temperature": weather_raw["temperature"],
            "humidity": weather_raw["humidity"],
            "wind_speed_kmh": weather_raw["wind_speed_kmh"],
            "pressure_hpa": weather_raw["pressure_hpa"],
            "cloud_cover_pct": weather_raw["cloud_cover_pct"],
            "rainfall_mm": weather_raw["seasonal_rainfall_mm"],
            "irrigation_method": payload.get("irrigation_method") or "Drip",
            "rain_expected_window": weather_raw["rain_expected_window"],
        }
        water_plan = calculate_water_management(
            crop_info,
            hydro_input,
            irrigation_override=payload.get("irrigation_method"),
        )
        # If farm area was omitted, do NOT fabricate farm totals
        if acres_supplied is None:
            water_plan["irrigation_planner"]["cost_breakdown"]["total_farm_inr"] = None
        irrigation_section = {
            "available": True,
            "is_estimate": True,
            "land_area_provided": acres_supplied is not None,
            "area_basis_acres": eff_acres,
            "estimate_note": {
                "en": "Estimated via FAO-56 Penman-Monteith guidelines and regional weather inputs; adjust for local soil depth, seepage, and pump efficiency.",
                "mr": "FAO-56 मार्गदर्शक तत्त्वे आणि प्रादेशिक हवामानावरून केलेला अंदाज; स्थानिक मातीची खोली व पंप क्षमतेनुसार समायोजित करा.",
                "hi": "FAO-56 दिशानिर्देशों और क्षेत्रीय मौसम जानकारी से अनुमानित; स्थानीय मिट्टी की गहराई और पंप दक्षता के अनुसार समायोजित करें।",
            },
            "plan": water_plan,
        }
    else:
        irrigation_section = {
            "available": False,
            "is_estimate": True,
            "reason": {
                "en": f"Weather telemetry unavailable ({weather_error or 'unknown error'}), so evapotranspiration could not be computed.",
                "mr": "हवामान माहिती उपलब्ध नसल्याने बाष्पीभवन (ETo) गणना करता आली नाही.",
                "hi": "मौसम जानकारी उपलब्ध न होने के कारण वाष्पोत्सर्जन (ETo) गणना नहीं की जा सकी।",
            },
            "plan": None,
        }

    # Build fertilizer section — STRICTLY require N, P, K (never fabricate missing dosages!)
    has_npk = all(payload.get(k) is not None for k in ("nitrogen", "phosphorus", "potassium"))
    if has_npk:
        fert_input = {
            "nitrogen": float(payload["nitrogen"]),
            "phosphorus": float(payload["phosphorus"]),
            "potassium": float(payload["potassium"]),
            "land_area_acres": eff_acres,
            "rain_probability_next_5d": weather_raw["rain_probability_next_5d"] if weather_raw else 0.0,
            "forecast_rain_mm_5d": weather_raw["forecast_rain_mm_5d"] if weather_raw else 0.0,
            "rain_expected_window": (
                weather_raw["rain_expected_window"]["en"]
                if weather_raw and isinstance(weather_raw.get("rain_expected_window"), dict)
                else "unknown"
            ),
        }
        fert_plan = calculate_fertilizer_plan(crop_info, fert_input)
        if acres_supplied is None:
            fert_plan["total_farm_cost_inr"] = None
            for prod in fert_plan["products"]:
                prod["total_kg_for_farm"] = None
                prod["total_cost_inr"] = None
        if weather_raw is None:
            fert_plan["smart_weather_alert"] = {
                "active": False,
                "severity": "unavailable",
                "message": {
                    "en": "Weather forecast unavailable — verify 5-day rain risk locally before applying fertilizers.",
                    "mr": "हवामान अंदाज उपलब्ध नाही — खत देण्यापूर्वी स्थानिक पावसाची शक्यता तपासा.",
                    "hi": "मौसम पूर्वानुमान उपलब्ध नहीं है — उर्वरक देने से पहले स्थानीय वर्षा संभावना जांचें।",
                },
            }
        fertilizer_section = {
            "available": True,
            "status": "estimated-from-soil-input",
            "land_area_provided": acres_supplied is not None,
            "note": {
                "en": "Calculated stoichiometrically from ICAR-style crop targets and supplied soil N/P/K values using subsidized reference rates. Verify final doses with your Soil Health Card and local agronomist.",
                "mr": "तुमच्या दिलेल्या N/P/K मूल्यांवरून व संदर्भ दरांनुसार अंदाज काढला आहे. अंतिम मात्रेसाठी मृदा आरोग्य पत्रिका व कृषी तज्ज्ञांचा सल्ला घ्या.",
                "hi": "आपके द्वारा दिए गए N/P/K मानों और संदर्भ दरों के आधार पर अनुमानित गणना की गई है। अंतिम मात्रा हेतु मृदा स्वास्थ्य कार्ड व स्थानीय कृषि विशेषज्ञ से पुष्टि करें।",
            },
            "plan": fert_plan,
        }
    else:
        missing_npk = [k for k in ("nitrogen", "phosphorus", "potassium") if payload.get(k) is None]
        fertilizer_section = {
            "available": False,
            "status": "needs_soil_test",
            "missing_fields": missing_npk,
            "note": {
                "en": f"Fertilizer dosages are intentionally omitted because soil test values ({', '.join(missing_npk)}) were not provided. Obtain a Soil Health Card test to calculate accurate Urea/DAP/MOP dosages.",
                "mr": f"माती परीक्षणातील मूल्ये ({', '.join(missing_npk)}) दिलेली नसल्यामुळे खतांची मात्रा मुद्दाम दाखवलेली नाही. अचूक युरिया/डी.ए.पी./एम.ओ.पी. मात्रेसाठी मृदा आरोग्य पत्रिका तपासणी करा.",
                "hi": f"मिट्टी जांच के मान ({', '.join(missing_npk)}) उपलब्ध न होने के कारण उर्वरक मात्रा जानबूझकर नहीं दिखाई गई है। सटीक यूरिया/DAP/MOP मात्रा हेतु मृदा स्वास्थ्य कार्ड जांच कराएं।",
            },
            "plan": None,
        }

    # Weather advisory section (current vs forecast clearly separated)
    if weather_raw is not None:
        rain_alert_active = bool(
            weather_raw["rain_probability_next_5d"] >= 50.0 or weather_raw["forecast_rain_mm_5d"] >= 12.0
        )
        weather_section = {
            "available": True,
            "source": weather_raw["source"],
            "is_live": weather_raw["is_live"],
            "data_status": "live" if weather_raw["is_live"] else "fallback-climatology",
            "fallback_reason": weather_raw.get("fallback_reason"),
            "location_label": weather_raw["location_label"],
            "district": weather_raw["district"],
            "district_mr": weather_raw["district_mr"],
            "current": {
                "temperature_c": weather_raw["temperature"],
                "humidity_pct": weather_raw["humidity"],
                "current_rain_mm": weather_raw["current_rain_mm"],
                "wind_speed_kmh": weather_raw["wind_speed_kmh"],
                "pressure_hpa": weather_raw["pressure_hpa"],
                "cloud_cover_pct": weather_raw["cloud_cover_pct"],
                "condition": weather_raw["weather_condition"],
                "fetched_at": weather_raw["fetched_at"],
            },
            "forecast": {
                "seasonal_rainfall_mm": weather_raw["seasonal_rainfall_mm"],
                "rain_window": weather_raw["rain_expected_window"],
                "rain_probability_next_5d": weather_raw["rain_probability_next_5d"],
                "forecast_rain_mm_5d": weather_raw["forecast_rain_mm_5d"],
                "daily_forecast": weather_raw.get("daily_forecast", []),
                "is_estimated": bool(weather_raw.get("forecast_is_estimated", False)),
            },
            "rain_alert_active": rain_alert_active,
        }
    else:
        weather_section = {
            "available": False,
            "data_status": "unavailable",
            "error": weather_error,
            "rain_alert_active": False,
            "note": {
                "en": "Weather service could not be reached. Please retry or select a Maharashtra district.",
                "mr": "हवामान सेवेशी संपर्क होऊ शकला नाही. कृपया पुन्हा प्रयत्न करा किंवा जिल्हा निवडा.",
                "hi": "मौसम सेवा से संपर्क नहीं हो सका। कृपया पुनः प्रयास करें या जिला चुनें।",
            },
        }

    # Market intelligence (strict disclosure: synthetic vs live vs unavailable)
    try:
        mkt_raw = await get_market_intelligence(
            crop_info,
            {
                "district": payload.get("district") or (weather_raw["district"] if weather_raw else "Pune"),
                "latitude": payload.get("latitude") or (weather_raw["latitude"] if weather_raw else None),
                "longitude": payload.get("longitude") or (weather_raw["longitude"] if weather_raw else None),
                "land_area_acres": eff_acres,
            },
        )
        is_live_mkt = mkt_raw["recommended_market"]["data_source"] == "agmarknet-live"
        if acres_supplied is None:
            # Do not present fabricated total gross revenue when land area wasn't supplied
            mkt_raw["estimated_gross_revenue"] = None
        market_section = {
            "available": True,
            "data_status": "live" if is_live_mkt else "synthetic-reference",
            "forecast_status": "forecasted-from-synthetic-series",
            "disclosure": (
                {
                    "en": "Current modal rate fetched from live AGMARKNET feed; 3-month price bounds come from the quantile model trained on a synthetic reference series.",
                    "mr": "सध्याचा दर थेट AGMARKNET वरून घेतला आहे; ३ महिन्यांचा अंदाज कृत्रिम संदर्भ डेटावर प्रशिक्षित मॉडेलचा आहे.",
                    "hi": "वर्तमान मॉडल भाव लाइव AGMARKNET फीड से लिया गया है; 3-माह की मूल्य सीमा सिंथेटिक संदर्भ श्रृंखला पर प्रशिक्षित मॉडल से है।",
                }
                if is_live_mkt
                else {
                    "en": "Synthetic reference APMC dataset (NOT verified live mandi prices). Check live auction rates at your local APMC or e-NAM portal before selling.",
                    "mr": "कृत्रिम संदर्भ APMC डेटासेट (हे थेट प्रत्यक्ष बाजारभाव नाहीत). विक्रीपूर्वी स्थानिक बाजार समिती / e-NAM पोर्टलवर प्रत्यक्ष दर तपासा.",
                    "hi": "सिंथेटिक संदर्भ APMC डेटासेट (ये सत्यापित लाइव मंडी भाव नहीं हैं)। बिक्री से पहले अपनी स्थानीय मंडी या e-NAM पोर्टल पर लाइव भाव जांचें।",
                }
            ),
            "details": mkt_raw,
        }
    except Exception as exc:
        market_section = {
            "available": False,
            "data_status": "unavailable",
            "error": str(exc) or exc.__class__.__name__,
            "details": None,
        }

    schemes = _match_relevant_schemes(crop_info, payload)
    action_plan = _build_action_plan({**crop_info, "key": key}, suitability, soil_analysis, fertilizer_section, weather_section, schemes)

    return {
        "api_version": "v1",
        "crop_overview": {
            "crop_key": key,
            "name": enrich_crop_name(key, crop_info["name"]),
            "description": {
                "en": CROP_DESCRIPTIONS_EXTRA_EN.get(key, f"{crop_info['name']['en']} agronomic profile."),
                "mr": CROP_DESCRIPTIONS_EXTRA_MR.get(key, f"{crop_info['name']['mr']} पिकाची माहिती."),
                "hi": f"{enrich_crop_name(key, crop_info['name'])['hi']} ({crop_info['name']['en']}) फसल का कृषिवेद ज्ञानकोश प्रोफ़ाइल — उपयुक्त मौसम: {', '.join(SEASON_HI.get(s, s) for s in crop_info['seasons'])}।",
            },
            "color": crop_info["color"],
            "seasons": crop_info["seasons"],
            "seasons_mr": [SEASON_MR.get(s, s) for s in crop_info["seasons"]],
            "seasons_hi": [SEASON_HI.get(s, s) for s in crop_info["seasons"]],
            "soil_types": crop_info["soil_types"],
            "soil_types_mr": [SOIL_TYPE_MR.get(s, s) for s in crop_info["soil_types"]],
            "soil_types_hi": [SOIL_TYPE_HI.get(s, s) for s in crop_info["soil_types"]],
            "duration_days": crop_info["duration_days"],
            "water_mm": crop_info["water_mm"],
            "optimal_conditions": crop_info["optimal"],
            "timeline": enrich_timeline(crop_info["timeline"]),
            "risk_level": {
                "en": crop_info["risk_level"],
                "mr": RISK_MR.get(crop_info["risk_level"], crop_info["risk_level"]),
            },
            "waterlogging_sensitivity": crop_info["waterlogging_sensitivity"],
            "pests": crop_info["pests"],
            "weather_risk": crop_info["weather_risk"],
        },
        "crop_suitability": suitability,
        "soil_analysis": soil_analysis,
        "irrigation_recommendations": irrigation_section,
        "fertilizer_suggestions": fertilizer_section,
        "weather_advisory": weather_section,
        "market_information": market_section,
        "government_schemes": schemes,
        "action_plan": action_plan,
    }


async def compare_crops(crop_keys: list[str], payload: dict) -> dict:
    """Compares up to 3 crops strictly on agronomic/knowledge-base attributes (no unsupported revenue/yield)."""
    kb = get_crop_knowledge()
    weather_raw = None
    try:
        dist = payload.get("district")
        lat = payload.get("latitude")
        lon = payload.get("longitude")
        season = payload.get("season") or "Kharif"
        mode = "gps" if (lat is not None and lon is not None and not dist) else "district"
        weather_raw = await fetch_weather(district=dist, latitude=lat, longitude=lon, season=season, mode=mode)
    except Exception:
        weather_raw = None

    items = []
    unknown = []
    for raw_key in crop_keys:
        key = raw_key.lower().strip()
        if key not in kb:
            unknown.append(raw_key)
            continue
        crop_info = kb[key]
        suit = _compute_suitability_section(crop_info, payload, weather_raw)
        items.append({
            "crop_key": key,
            "name": enrich_crop_name(key, crop_info["name"]),
            "color": crop_info["color"],
            "suitability_pct": suit["suitability_pct"],
            "suitability_category": suit["category"],
            "score_basis": suit["score_basis"],
            "ml_probability_pct": suit["ml_probability_pct"],
            "seasons": crop_info["seasons"],
            "seasons_mr": [SEASON_MR.get(s, s) for s in crop_info["seasons"]],
            "seasons_hi": [SEASON_HI.get(s, s) for s in crop_info["seasons"]],
            "soil_types": crop_info["soil_types"],
            "soil_types_mr": [SOIL_TYPE_MR.get(s, s) for s in crop_info["soil_types"]],
            "soil_types_hi": [SOIL_TYPE_HI.get(s, s) for s in crop_info["soil_types"]],
            "optimal_ph": crop_info["optimal"]["ph"],
            "optimal_npk": {
                "N": crop_info["optimal"]["N"],
                "P": crop_info["optimal"]["P"],
                "K": crop_info["optimal"]["K"],
            },
            "optimal_temperature": crop_info["optimal"]["temperature"],
            "water_mm": crop_info["water_mm"],
            "duration_days": crop_info["duration_days"],
            "risk_level": {
                "en": crop_info["risk_level"],
                "mr": RISK_MR.get(crop_info["risk_level"], crop_info["risk_level"]),
            },
            "waterlogging_sensitivity": crop_info["waterlogging_sensitivity"],
            "cautions_count": len(suit["limitations_and_cautions"]),
        })

    return {
        "api_version": "v1",
        "comparisons": items,
        "unknown_crops": unknown,
        "omission_note": {
            "en": "Yield projections and financial returns are intentionally excluded from crop comparison because reliable field-verified economic data is not available.",
            "mr": "विश्वसनीय क्षेत्रीय आर्थिक डेटा उपलब्ध नसल्यामुळे पीक तुलनेत उत्पादन व आर्थिक परताव्याचे अंदाज मुद्दाम वगळले आहेत.",
        },
        "weather_used": bool(weather_raw),
    }
