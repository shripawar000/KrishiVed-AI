"""
Explainable AI (XAI) module for KRISHIVED.
Computes exact additive tree-path feature attributions (Saabas decomposition)
directly from the trained RandomForestClassifier estimators, guaranteeing that:
    base_value + sum(contributions) == predicted_probability[crop]
Note: Saabas follows each decision tree's actual split path order; it is NOT
order-independent game-theoretic TreeSHAP (Shapley values).
Generates trilingual (English, Marathi & Hindi) farmer-friendly agronomic rationales.
"""

from __future__ import annotations

import numpy as np

from app.core.crop_i18n import enrich_crop_name

FEATURES = ["N", "P", "K", "temperature", "humidity", "ph", "rainfall"]

SAABAS_ATTRIBUTION_NOTE = {
    "en": "Computed via additive Saabas tree-path decomposition on the Random Forest (base prior + contributions = model probability). These are path-dependent approximations, not exact game-theoretic TreeSHAP values.",
    "mr": "Random Forest मॉडेलवरील अ‍ॅडिटिव्ह Saabas ट्री-पाथ पद्धतीने गणना (मूळ सरासरी + योगदान = मॉडेल संभाव्यता). हे पाथ-आधारित अंदाज आहेत, अचूक TreeSHAP मूल्ये नाहीत.",
    "hi": "Random Forest मॉडल पर एडिटिव Saabas ट्री-पाथ विधि से गणना (मूल आधार + योगदान = मॉडल वोट शेयर)। ये पाथ-आधारित अनुमान हैं, सटीक TreeSHAP मान नहीं।",
}

SOIL_TYPE_MR = {
    "Deep Black (Regur)": "खोल काळी (रेगूर)",
    "Medium Black": "मध्यम काळी",
    "Red Loamy": "तांबडी पोयटा",
    "Sandy Loam": "वालुकामय पोयटा",
    "Alluvial": "गाळाची",
    "Clay Loam": "चिकण पोयटा",
    "Lateritic": "जांभा मृदा",
}

SOIL_TYPE_HI = {
    "Deep Black (Regur)": "गहरी काली (रेगुर)",
    "Medium Black": "मध्यम काली",
    "Red Loamy": "लाल दोमट",
    "Sandy Loam": "बलुई दोमट",
    "Alluvial": "जलोढ़",
    "Clay Loam": "चिकनी दोमट",
    "Lateritic": "लैटेराइट",
}

SEASON_MR = {
    "Kharif": "खरीप",
    "Rabi": "रब्बी",
    "Summer": "उन्हाळी",
    "Whole Year": "बारमाही",
}

SEASON_HI = {
    "Kharif": "खरीफ",
    "Rabi": "रबी",
    "Summer": "जायद / गर्मी",
    "Whole Year": "वार्षिक / बारहमासी",
}

WATER_AVAIL_MR = {
    "Low": "कमी",
    "Moderate": "मध्यम",
    "High": "मुबलक",
}

WATER_AVAIL_HI = {
    "Low": "कम",
    "Moderate": "मध्यम",
    "High": "पर्याप्त",
}

IRRIGATION_MR = {
    "Drip": "ठिबक",
    "Sprinkler": "तुषार",
    "Flood": "पाट पाणी / प्रवाही",
}

IRRIGATION_HI = {
    "Drip": "ड्रिप (टपक)",
    "Sprinkler": "स्प्रिंकलर (फव्वारा)",
    "Flood": "बहाव / पारंपरिक",
}

FEATURE_LABELS = {
    "N": {"en": "Soil Nitrogen (N)", "mr": "जमिनीतील नत्र (N)", "hi": "मिट्टी में नाइट्रोजन (N)"},
    "P": {"en": "Soil Phosphorus (P)", "mr": "जमिनीतील स्फुरद (P)", "hi": "मिट्टी में फॉस्फोरस (P)"},
    "K": {"en": "Soil Potassium (K)", "mr": "जमिनीतील पालाश (K)", "hi": "मिट्टी में पोटैशियम (K)"},
    "temperature": {"en": "Ambient Temperature", "mr": "वातावरणातील तापमान", "hi": "वातावरणीय तापमान"},
    "humidity": {"en": "Relative Humidity", "mr": "सापेक्ष आर्द्रता", "hi": "सापेक्ष आर्द्रता"},
    "ph": {"en": "Soil pH", "mr": "जमिनीचा सामू (pH)", "hi": "मिट्टी का pH"},
    "rainfall": {"en": "Seasonal Rainfall", "mr": "हंगामी पाऊस", "hi": "मौसमी वर्षा"},
}


def compute_tree_contributions(rf_model, x_row: np.ndarray, class_idx: int) -> dict:
    """
    Computes exact additive feature contributions across all trees in the Random Forest
    for a single sample `x_row` (shape (1, 7)) and target `class_idx`.
    """
    n_features = x_row.shape[1]
    total_contribs = np.zeros(n_features, dtype=float)
    total_base = 0.0

    for estimator in rf_model.estimators_:
        tree = estimator.tree_
        node_indicator = estimator.decision_path(x_row)
        node_index = node_indicator.indices[node_indicator.indptr[0] : node_indicator.indptr[1]]

        root_vals = tree.value[0][0]
        root_sum = root_vals.sum()
        prev_prob = float(root_vals[class_idx] / root_sum) if root_sum > 0 else 0.0
        total_base += prev_prob

        for k in range(len(node_index) - 1):
            curr_node = int(node_index[k])
            next_node = int(node_index[k + 1])
            feat_idx = int(tree.feature[curr_node])
            if feat_idx >= 0:
                next_vals = tree.value[next_node][0]
                next_sum = next_vals.sum()
                next_prob = float(next_vals[class_idx] / next_sum) if next_sum > 0 else prev_prob
                total_contribs[feat_idx] += next_prob - prev_prob
                prev_prob = next_prob

    n_trees = len(rf_model.estimators_)
    mean_base = total_base / n_trees
    mean_contribs = total_contribs / n_trees

    items = []
    for i, feat in enumerate(FEATURES):
        val = float(x_row[0, i])
        shap_val = float(mean_contribs[i])
        items.append({
            "feature": feat,
            "label": FEATURE_LABELS[feat],
            "input_value": round(val, 2),
            "shap_contribution": round(shap_val, 4),
            "shap_pct": round(shap_val * 100, 2),
            "direction": "positive" if shap_val >= 0 else "negative",
        })

    items.sort(key=lambda d: abs(d["shap_contribution"]), reverse=True)
    return {
        "base_probability_pct": round(mean_base * 100, 2),
        "predicted_probability_pct": round((mean_base + float(mean_contribs.sum())) * 100, 2),
        "attribution_method": "saabas-tree-path",
        "attribution_note": SAABAS_ATTRIBUTION_NOTE,
        "feature_contributions": items,
    }


def build_agronomic_rationale(crop_info: dict, farmer_input: dict, xai_data: dict) -> list[dict]:
    """
    Produces 4 structured, trilingual (EN / MR / HI) farmer-comprehensible XAI explanations covering:
    1. Soil pH & texture fit
    2. Ambient temperature alignment
    3. Water & rainfall alignment
    4. Season & top Saabas path driver
    """
    opt = crop_info["optimal"]
    ph = float(farmer_input["ph"])
    ph_lo, ph_hi = opt["ph"]
    temp = float(farmer_input["temperature"])
    t_lo, t_hi = opt["temperature"]
    rain = float(farmer_input["rainfall_mm"])
    w_lo, w_hi = crop_info["water_mm"]
    soil_type = farmer_input["soil_type"]
    soil_type_mr = SOIL_TYPE_MR.get(soil_type, soil_type)
    soil_type_hi = SOIL_TYPE_HI.get(soil_type, soil_type)
    season = farmer_input["season"]
    season_mr = SEASON_MR.get(season, season)
    season_hi = SEASON_HI.get(season, season)
    water_avail = farmer_input["water_availability"]
    water_avail_mr = WATER_AVAIL_MR.get(water_avail, water_avail)
    water_avail_hi = WATER_AVAIL_HI.get(water_avail, water_avail)
    irr_method = farmer_input["irrigation_method"]
    irr_method_mr = IRRIGATION_MR.get(irr_method, irr_method)
    irr_method_hi = IRRIGATION_HI.get(irr_method, irr_method)
    seasons_mr = ", ".join(SEASON_MR.get(s, s) for s in crop_info["seasons"])
    seasons_hi = ", ".join(SEASON_HI.get(s, s) for s in crop_info["seasons"])
    w_mid = (w_lo + w_hi) / 2.0

    crop_key = str(crop_info.get("crop_key") or "")
    names = enrich_crop_name(crop_key, crop_info.get("name"))
    crop_en = names["en"]
    crop_mr = names["mr"]
    crop_hi = names["hi"]

    soil_match = soil_type in crop_info["soil_types"]
    ph_match = ph_lo <= ph <= ph_hi
    temp_match = t_lo <= temp <= t_hi
    season_match = season in crop_info["seasons"] or "Whole Year" in crop_info["seasons"]

    reasons = []

    # 1. Soil pH & Texture Fit
    if ph_match and soil_match:
        reasons.append({
            "axis": {"en": "Soil Chemistry & Texture", "mr": "मातीचा सामू व पोत", "hi": "मिट्टी का pH और बनावट"},
            "status": "optimal",
            "text": {
                "en": f"Soil pH ({ph:.1f}) and {soil_type} texture align directly with optimal root growth standards ({ph_lo}–{ph_hi}) for {crop_en}.",
                "mr": f"जमिनीचा सामू ({ph:.1f}) आणि {soil_type_mr} पोत {crop_mr} पिकाच्या मुळांच्या उत्तम वाढीसाठी आदर्श ({ph_lo}–{ph_hi}) आहे.",
                "hi": f"मिट्टी का pH ({ph:.1f}) और {soil_type_hi} बनावट {crop_hi} की जड़ वृद्धि की आदर्श सीमा ({ph_lo}–{ph_hi}) के अनुकूल हैं।",
            },
        })
    elif ph_match:
        reasons.append({
            "axis": {"en": "Soil Chemistry & Texture", "mr": "मातीचा सामू व पोत", "hi": "मिट्टी का pH और बनावट"},
            "status": "good",
            "text": {
                "en": f"Soil pH ({ph:.1f}) sits within the ideal {ph_lo}–{ph_hi} range; organic FYM incorporation will optimize {soil_type} soil structure.",
                "mr": f"जमिनीचा सामू ({ph:.1f}) योग्य ({ph_lo}–{ph_hi}) मर्यादेत आहे; शेणखताच्या वापराने {soil_type_mr} जमिनीची रचना सुधारेल.",
                "hi": f"मिट्टी का pH ({ph:.1f}) उपयुक्त सीमा ({ph_lo}–{ph_hi}) में है; गोबर की खाद से {soil_type_hi} मिट्टी की संरचना बेहतर होगी।",
            },
        })
    else:
        reasons.append({
            "axis": {"en": "Soil Chemistry & Texture", "mr": "मातीचा सामू व पोत", "hi": "मिट्टी का pH और बनावट"},
            "status": "caution",
            "text": {
                "en": f"Soil pH ({ph:.1f}) is outside the {ph_lo}–{ph_hi} target for {crop_en}; gypsum or organic compost buffering is advised.",
                "mr": f"जमिनीचा सामू ({ph:.1f}) {crop_mr} च्या आदर्श ({ph_lo}–{ph_hi}) पातळीपेक्षा वेगळा आहे; सेंद्रिय खत किंवा जिप्सम वापरण्याचा सल्ला.",
                "hi": f"मिट्टी का pH ({ph:.1f}) {crop_hi} के उपयुक्त स्तर ({ph_lo}–{ph_hi}) से बाहर है; जिप्सम या जैविक खाद का उपयोग सुझाया जाता है।",
            },
        })

    # 2. Temperature Alignment
    if temp_match:
        reasons.append({
            "axis": {"en": "Climatic Temperature Fit", "mr": "तापमान सुसंगतता", "hi": "तापमान अनुकूलता"},
            "status": "optimal",
            "text": {
                "en": f"Current ambient temperature ({temp:.1f}°C) aligns well with vegetative and flowering thermal thresholds ({t_lo}–{t_hi}°C).",
                "mr": f"सध्याचे तापमान ({temp:.1f}°C) पिकाच्या वाढीसाठी व फुलोऱ्यासाठी अनुकूल ({t_lo}–{t_hi}°C) आहे.",
                "hi": f"वर्तमान तापमान ({temp:.1f}°C) फसल की वृद्धि और फूल आने के अनुकूल स्तर ({t_lo}–{t_hi}°C) के अनुरूप है।",
            },
        })
    else:
        reasons.append({
            "axis": {"en": "Climatic Temperature Fit", "mr": "तापमान सुसंगतता", "hi": "तापमान अनुकूलता"},
            "status": "caution",
            "text": {
                "en": f"Ambient temperature ({temp:.1f}°C) deviates from the {t_lo}–{t_hi}°C comfort zone; schedule sowing and irrigation during cooler hours.",
                "mr": f"तापमान ({temp:.1f}°C) आदर्श ({t_lo}–{t_hi}°C) श्रेणीपेक्षा वेगळे आहे; पेरणी व सिंचन सकाळ-संध्याकाळच्या वेळेत करावे.",
                "hi": f"तापमान ({temp:.1f}°C) आदर्श सीमा ({t_lo}–{t_hi}°C) से भिन्न है; बुवाई और सिंचाई सुबह या शाम के समय करें।",
            },
        })

    # 3. Water Availability & Requirement
    if water_avail == "High" or (rain >= w_lo * 0.75 and water_avail != "Low"):
        reasons.append({
            "axis": {"en": "Water & Hydrology Fit", "mr": "पाणी उपलब्धता व गरज", "hi": "जल उपलब्धता और आवश्यकता"},
            "status": "optimal",
            "text": {
                "en": f"Available water ({water_avail}) and seasonal rainfall (~{rain:.0f} mm) match {crop_en}'s seasonal requirement ({w_lo}–{w_hi} mm).",
                "mr": f"उपलब्ध पाणी ({water_avail_mr}) आणि हंगामी पाऊस (~{rain:.0f} मिमी) {crop_mr} पिकाच्या एकूण गरजेशी ({w_lo}–{w_hi} मिमी) सुसंगत आहे.",
                "hi": f"उपलब्ध पानी ({water_avail_hi}) और मौसमी वर्षा (~{rain:.0f} मिमी) {crop_hi} की कुल आवश्यकता ({w_lo}–{w_hi} मिमी) के अनुकूल हैं।",
            },
        })
    elif water_avail == "Low" and (w_mid > 750 or rain < w_lo * 0.65):
        reasons.append({
            "axis": {"en": "Water & Hydrology Fit", "mr": "पाणी उपलब्धता व गरज", "hi": "जल उपलब्धता और आवश्यकता"},
            "status": "caution",
            "text": {
                "en": f"Low water availability and ~{rain:.0f} mm seasonal rainfall fall short of {crop_en}'s demand ({w_lo}–{w_hi} mm); consider drought-tolerant crops or assured {irr_method} irrigation.",
                "mr": f"कमी पाणी उपलब्धता व ~{rain:.0f} मिमी हंगामी पाऊस {crop_mr} च्या गरजेपेक्षा ({w_lo}–{w_hi} मिमी) अपुरा आहे; दुष्काळ सहनशील पिके किंवा शाश्वत {irr_method_mr} सिंचन वापरा.",
                "hi": f"कम जल उपलब्धता और ~{rain:.0f} मिमी मौसमी वर्षा {crop_hi} की मांग ({w_lo}–{w_hi} मिमी) से कम हैं; सूखा-सहिष्णु फसल या सुनिश्चित {irr_method_hi} सिंचाई अपनाएं।",
            },
        })
    elif water_avail == "Moderate" and rain < w_lo * 0.55 and w_mid > 950:
        reasons.append({
            "axis": {"en": "Water & Hydrology Fit", "mr": "पाणी उपलब्धता व गरज", "hi": "जल उपलब्धता और आवश्यकता"},
            "status": "caution",
            "text": {
                "en": f"{crop_en} is water-intensive ({w_lo}–{w_hi} mm), and moderate water availability with ~{rain:.0f} mm rainfall may cause stress during peak growth without supplemental irrigation.",
                "mr": f"{crop_mr} हे जास्त पाण्याची गरज असलेले पीक ({w_lo}–{w_hi} मिमी) आहे; मध्यम पाणी व ~{rain:.0f} मिमी पावसामुळे वाढीच्या काळात पूरक सिंचन आवश्यक ठरेल.",
                "hi": f"{crop_hi} अधिक पानी चाहने वाली फसल ({w_lo}–{w_hi} मिमी) है; मध्यम पानी और ~{rain:.0f} मिमी वर्षा में पूरक सिंचाई आवश्यक होगी।",
            },
        })
    else:
        reasons.append({
            "axis": {"en": "Water & Hydrology Fit", "mr": "पाणी उपलब्धता व गरज", "hi": "जल उपलब्धता और आवश्यकता"},
            "status": "good",
            "text": {
                "en": f"Seasonal water demand is {w_lo}–{w_hi} mm; adopting {irr_method} irrigation bridges moisture gaps efficiently.",
                "mr": f"पिकाची हंगामी पाण्याची गरज {w_lo}–{w_hi} मिमी आहे; {irr_method_mr} सिंचन पद्धतीमुळे पाण्याची कार्यक्षम बचत होईल.",
                "hi": f"मौसमी जल आवश्यकता {w_lo}–{w_hi} मिमी है; {irr_method_hi} सिंचाई से नमी की कमी कुशलतापूर्वक पूरी होगी।",
            },
        })

    # 4. Season & Top Saabas Path Driver
    top_driver = xai_data["feature_contributions"][0]
    drv_en = top_driver["label"]["en"]
    drv_mr = top_driver["label"]["mr"]
    drv_hi = top_driver["label"]["hi"]
    if season_match:
        reasons.append({
            "axis": {"en": "Season & Key Model Driver", "mr": "हंगाम व मुख्य मॉडेल घटक", "hi": "मौसम और प्रमुख मॉडल कारक"},
            "status": "optimal",
            "text": {
                "en": f"Selected {season} season matches {crop_en}'s sowing calendar; {drv_en} ({top_driver['input_value']}) was the top path driver ({top_driver['shap_pct']:+.1f}%).",
                "mr": f"निवडलेला {season_mr} हंगाम {crop_mr} पिकासाठी योग्य आहे; मॉडेलच्या निर्णयात {drv_mr} ({top_driver['input_value']}) हा प्रमुख घटक ({top_driver['shap_pct']:+.1f}%) ठरला.",
                "hi": f"चुना गया {season_hi} मौसम {crop_hi} की बुवाई के अनुकूल है; मॉडल निर्णय में {drv_hi} ({top_driver['input_value']}) प्रमुख कारक ({top_driver['shap_pct']:+.1f}%) रहा।",
            },
        })
    else:
        reasons.append({
            "axis": {"en": "Season & Key Model Driver", "mr": "हंगाम व मुख्य मॉडेल घटक", "hi": "मौसम और प्रमुख मॉडल कारक"},
            "status": "caution",
            "text": {
                "en": f"{crop_en} is primarily suited to {', '.join(crop_info['seasons'])} rather than {season}; verify local sowing window before planting.",
                "mr": f"{crop_mr} हे प्रामुख्याने {seasons_mr} हंगामातील पीक आहे ({season_mr} नाही); लागवडीपूर्वी स्थानिक पेरणीचा कालावधी तपासा.",
                "hi": f"{crop_hi} मुख्यतः {seasons_hi} मौसम की फसल है ({season_hi} नहीं); बुवाई से पहले स्थानीय मौसम समय की पुष्टि करें।",
            },
        })

    return reasons
