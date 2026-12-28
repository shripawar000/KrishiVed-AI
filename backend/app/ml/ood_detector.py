"""
Evidence-based Out-of-Distribution (OOD) Input Detector for KRISHIVED.

Reads observed minimum and maximum values for the 7 Random Forest input features
directly from the read-only training dataset (backend/app/data/crop_recommendation.csv).
- NEVER modifies, clips, or replaces user inputs.
- NEVER alters RF predictions, vote shares, Recommendation Fit Score, ranking, or Saabas output.
- Flags ONLY values strictly outside [observed_min, observed_max].
- Returns trilingual (English, Marathi, Hindi) uncertainty warnings with stable codes.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Optional

import pandas as pd

from app.ml.xai_explainer import FEATURE_LABELS, FEATURES

_DATASET_PATH = Path(__file__).resolve().parent.parent / "data" / "crop_recommendation.csv"

# Mapping from canonical model feature name to FarmerInput / analysis payload key
_FEATURE_INPUT_KEYS = {
    "N": ("nitrogen", "N"),
    "P": ("phosphorus", "P"),
    "K": ("potassium", "K"),
    "temperature": ("temperature",),
    "humidity": ("humidity",),
    "ph": ("ph",),
    "rainfall": ("rainfall_mm", "rainfall"),
}

_FEATURE_UNITS = {
    "N": "kg/acre",
    "P": "kg/acre",
    "K": "kg/acre",
    "temperature": "°C",
    "humidity": "%",
    "ph": "",
    "rainfall": "mm",
}

_RANGES_CACHE: dict[str, tuple[float, float]] | None = None


def get_observed_training_ranges() -> dict[str, tuple[float, float]]:
    """Computes and caches actual (min, max) for each of the 7 model features from crop_recommendation.csv."""
    global _RANGES_CACHE
    if _RANGES_CACHE is None:
        df = pd.read_csv(_DATASET_PATH, usecols=FEATURES)
        _RANGES_CACHE = {
            feat: (round(float(df[feat].min()), 2), round(float(df[feat].max()), 2))
            for feat in FEATURES
        }
    return dict(_RANGES_CACHE)


def _extract_feature_value(payload: dict, feature: str) -> Optional[float]:
    for key in _FEATURE_INPUT_KEYS[feature]:
        if key in payload and payload[key] is not None:
            try:
                val = float(payload[key])
            except (TypeError, ValueError):
                return None
            return val if math.isfinite(val) else None
    return None


def _fmt_val(value: float, unit: str) -> str:
    txt = f"{value:g}" if abs(value - round(value, 2)) < 1e-9 else f"{value:.2f}"
    return f"{txt} {unit}".strip() if unit else txt


def detect_ood_inputs(payload: dict) -> dict:
    """
    Checks supplied numeric features against observed training-data min/max bounds.
    Missing (None) features are skipped safely — never fabricated.
    Boundary values equal to observed_min or observed_max are treated as IN-range.
    """
    ranges = get_observed_training_ranges()
    affected: list[dict] = []
    checked = 0

    for feat in FEATURES:
        val = _extract_feature_value(payload, feat)
        if val is None:
            continue
        checked += 1
        obs_min, obs_max = ranges[feat]
        if val < obs_min or val > obs_max:
            direction = "below_min" if val < obs_min else "above_max"
            unit = _FEATURE_UNITS[feat]
            lbl = FEATURE_LABELS[feat]
            val_txt = _fmt_val(val, unit)
            range_txt = f"{_fmt_val(obs_min, unit)}–{_fmt_val(obs_max, unit)}"

            affected.append({
                "feature": feat,
                "label": lbl,
                "input_value": round(val, 2),
                "observed_min": obs_min,
                "observed_max": obs_max,
                "unit": unit,
                "direction": direction,
                "warning_code": "FEATURE_OUTSIDE_TRAINING_RANGE",
                "warning_message": {
                    "en": (
                        f"The {lbl['en']} value ({val_txt}) is outside the range observed in the "
                        f"model's training dataset ({range_txt}). The prediction may be less reliable for this input."
                    ),
                    "mr": (
                        f"{lbl['mr']} चे मूल्य ({val_txt}) मॉडेलच्या प्रशिक्षण डेटामध्ये आढळलेल्या "
                        f"मर्यादेबाहेर ({range_txt}) आहे. अशा इनपुटसाठी भविष्यवाणी कमी विश्वसनीय असू शकते."
                    ),
                    "hi": (
                        f"{lbl['hi']} का मान ({val_txt}) मॉडल के प्रशिक्षण डेटा में देखी गई "
                        f"सीमा ({range_txt}) से बाहर है। ऐसे इनपुट के लिए भविष्यवाणी कम विश्वसनीय हो सकती है।"
                    ),
                },
            })

    is_ood = len(affected) > 0
    if is_ood:
        names_en = ", ".join(a["label"]["en"] for a in affected)
        names_mr = ", ".join(a["label"]["mr"] for a in affected)
        names_hi = ", ".join(a["label"]["hi"] for a in affected)
        summary_msg = {
            "en": (
                f"Out-of-distribution input detected for {names_en}. Values fall outside the "
                "training dataset range; the model still produces results, but recommendations may be less reliable and are not guaranteed."
            ),
            "mr": (
                f"{names_mr} साठी प्रशिक्षण डेटाच्या मर्यादेबाहेरील इनपुट आढळले आहे. "
                "मॉडेल तरीही निकाल देते, परंतु शिफारसी कमी विश्वसनीय असू शकतात आणि यशाची हमी नाही."
            ),
            "hi": (
                f"{names_hi} के लिए प्रशिक्षण डेटा की सीमा से बाहर का इनपुट (Out-of-Distribution) पाया गया है। "
                "मॉडल फिर भी परिणाम देता है, लेकिन अनुशंसाएं कम विश्वसनीय हो सकती हैं और इनकी कोई गारंटी नहीं है।"
            ),
        }
    else:
        summary_msg = None

    return {
        "is_ood": is_ood,
        "warning_code": "INPUT_OUTSIDE_TRAINING_RANGE" if is_ood else None,
        "checked_features": checked,
        "data_source": "crop_recommendation.csv",
        "affected_features": affected,
        "warning_message": summary_msg,
    }
