"""
Dynamic Time-Series Market Intelligence Engine.
- Maps farmer location to nearest regional APMC mandi using Haversine distance.
- Supports optional live data.gov.in AGMARKNET API integration via KRISHIVED_AGMARKNET_API_KEY
  with seamless fallback to the APMC Mandi Price Dataset (apmc_mandi_prices.csv).
- Uses the trained quantile Gradient Boosting model to forecast future price ranges (₹/Quintal).
- Computes Estimated Gross Revenue Range (Land Area × Yield Potential × Predicted Price Range).
- Intentionally omits Net Profit and includes the mandatory bilingual explanation.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Optional

import httpx
import joblib
import numpy as np
import pandas as pd

from app.config import settings
from app.core.crop_i18n import enrich_crop_name, enrich_months, get_district_hi
from app.engines.weather import find_district_by_name, haversine_km, load_mandis

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
FORECASTER_PATH = BASE_DIR / "ml" / "artifacts" / "price_quantile_forecaster.joblib"

# Maps mandi district labels in mandis.json (preserved unmodified) to official Maharashtra district names
MANDI_TO_OFFICIAL_DISTRICT = {
    "ahmednagar": "Ahilyanagar",
    "baramati": "Pune",
    "lasalgaon": "Nashik",
}

_PRICE_DF_CACHE: pd.DataFrame | None = None
_SERIES_INDEX_CACHE: dict[tuple[str, str], pd.DataFrame] | None = None
_CROP_FALLBACK_CACHE: dict[str, pd.DataFrame] | None = None
_FORECASTER_CACHE: dict | None = None


def _get_price_df() -> pd.DataFrame:
    global _PRICE_DF_CACHE, _SERIES_INDEX_CACHE, _CROP_FALLBACK_CACHE
    if _PRICE_DF_CACHE is None:
        df = pd.read_csv(DATA_DIR / "apmc_mandi_prices.csv").sort_values("date")
        _PRICE_DF_CACHE = df
        _SERIES_INDEX_CACHE = {
            (str(crop), str(mid)): grp.reset_index(drop=True)
            for (crop, mid), grp in df.groupby(["crop", "mandi_id"], sort=False)
        }
        _CROP_FALLBACK_CACHE = {
            str(crop): grp.tail(36).reset_index(drop=True)
            for crop, grp in df.groupby("crop", sort=False)
        }
    return _PRICE_DF_CACHE


def _get_series(crop_key: str, mandi_id: str) -> pd.DataFrame:
    _get_price_df()
    sub = _SERIES_INDEX_CACHE.get((crop_key, mandi_id))
    if sub is not None and not sub.empty:
        return sub
    return _CROP_FALLBACK_CACHE.get(crop_key, pd.DataFrame())


def _get_forecaster() -> dict:
    global _FORECASTER_CACHE
    if _FORECASTER_CACHE is None:
        if not FORECASTER_PATH.exists():
            from app.ml.train_price_model import train_and_save
            train_and_save()
        _FORECASTER_CACHE = joblib.load(FORECASTER_PATH)
    return _FORECASTER_CACHE


def _normalize_mandi_district(raw_district: str) -> str:
    cleaned = (raw_district or "").strip()
    mapped = MANDI_TO_OFFICIAL_DISTRICT.get(cleaned.lower())
    if mapped:
        return mapped
    found = find_district_by_name(cleaned)
    return found["district"] if found else cleaned


def find_nearest_mandi(district: Optional[str], lat: Optional[float], lon: Optional[float]) -> tuple[dict, float]:
    mandis = load_mandis()
    if lat is not None and lon is not None:
        nearest = min(mandis, key=lambda m: haversine_km(lat, lon, m["lat"], m["lon"]))
        dist = round(haversine_km(lat, lon, nearest["lat"], nearest["lon"]), 1)
        return nearest, dist
    if district:
        norm_target = _normalize_mandi_district(district).lower()
        for m in mandis:
            if m["district"].lower() == district.strip().lower() or _normalize_mandi_district(m["district"]).lower() == norm_target:
                return m, 0.0
    return mandis[0], 0.0


async def _try_live_agmarknet(crop_en: str, district: str) -> tuple[Optional[int], str]:
    """
    Returns (modal_price_or_none, status_code) where status_code explicitly classifies errors:
    'ok' | 'not_configured' | 'no_data' | 'timeout' | 'http_error' | 'parse_error' | 'network_error'.
    """
    if not settings.agmarknet_api_key:
        return None, "not_configured"
    official_district = _normalize_mandi_district(district)
    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            resp = await client.get(
                "https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070",
                params={
                    "api-key": settings.agmarknet_api_key,
                    "format": "json",
                    "limit": 5,
                    "filters[commodity]": crop_en.split("(")[0].strip(),
                    "filters[district]": official_district,
                },
            )
            resp.raise_for_status()
            payload = resp.json()
            recs = payload.get("records", [])
            if not recs:
                return None, "no_data"
            modal = float(recs[0].get("modal_price", 0))
            if modal > 0:
                return round(modal), "ok"
            return None, "no_data"
    except httpx.TimeoutException:
        return None, "timeout"
    except httpx.HTTPStatusError:
        return None, "http_error"
    except ValueError:
        return None, "parse_error"
    except httpx.RequestError:
        return None, "network_error"


def _forecast_future_price_range(crop_key: str, mandi_id: str, series_df: pd.DataFrame, horizon_months: int = 3) -> tuple[int, int, int]:
    bundle = _get_forecaster()
    models = bundle["models"]
    encoder = bundle["encoder"]

    last_rows = series_df.sort_values("date").tail(12)
    modals = last_rows["modal_price"].tolist()
    lag_1 = modals[-1]
    lag_3 = modals[-3] if len(modals) >= 3 else modals[0]
    lag_12 = modals[0]
    roll_3 = float(np.mean(modals[-3:]))

    last_dt = pd.to_datetime(last_rows["date"].iloc[-1])
    target_month = ((last_dt.month - 1 + horizon_months) % 12) + 1
    time_idx = (last_dt.year - 2024) * 12 + (last_dt.month - 1) + horizon_months

    enc_df = pd.DataFrame([[crop_key, mandi_id]], columns=["crop", "mandi_id"])
    enc_vals = encoder.transform(enc_df)
    X_pred = pd.DataFrame([{
        "crop_enc": enc_vals[0, 0],
        "mandi_enc": enc_vals[0, 1],
        "time_idx": time_idx,
        "month_sin": math.sin(2 * math.pi * target_month / 12.0),
        "month_cos": math.cos(2 * math.pi * target_month / 12.0),
        "lag_1": lag_1,
        "lag_3": lag_3,
        "lag_12": lag_12,
        "roll_3": roll_3,
    }])

    p_low = float(models["low"].predict(X_pred)[0])
    p_med = float(models["median"].predict(X_pred)[0])
    p_high = float(models["high"].predict(X_pred)[0])

    # Ensure sensible ordering and minimum spread for range display
    lo = max(100, round(min(p_low, p_med * 0.94), -1))
    med = max(lo, round(p_med, -1))
    hi = max(lo + 100, round(max(p_high, p_med * 1.06), -1))
    return int(lo), int(med), int(hi)


async def get_market_intelligence(crop_info: dict, farmer_input: dict, use_live_api: bool = True) -> dict:
    crop_key = crop_info["key"]
    mandi, distance_km = find_nearest_mandi(
        farmer_input.get("district"),
        farmer_input.get("latitude"),
        farmer_input.get("longitude"),
    )

    sub = _get_series(crop_key, mandi["id"])

    history = [
        {
            "date": row["date"][:7],
            "min_price": int(row["min_price"]),
            "modal_price": int(row["modal_price"]),
            "max_price": int(row["max_price"]),
            "arrivals_quintals": int(row["arrivals_quintals"]),
        }
        for _, row in sub.tail(24).iterrows()
    ]

    latest_modal = history[-1]["modal_price"]
    prev_modal = history[-4]["modal_price"] if len(history) >= 4 else history[0]["modal_price"]
    if use_live_api:
        live_modal, market_api_status = await _try_live_agmarknet(crop_info["name"]["en"], mandi["district"])
    else:
        live_modal, market_api_status = None, "disabled"
    current_price = live_modal if live_modal else latest_modal

    pred_low, pred_med, pred_high = _forecast_future_price_range(crop_key, mandi["id"], sub, horizon_months=3)

    acres = float(farmer_input["land_area_acres"])
    y_min, y_max = crop_info["yield_q_acre"]
    rev_min = round(acres * y_min * pred_low, -2)
    rev_max = round(acres * y_max * pred_high, -2)

    pct_change_q = ((latest_modal - prev_modal) / max(1, prev_modal)) * 100
    if crop_info["demand_trend"] == "High" or pct_change_q >= 2.0:
        demand_obj = {
            "en": "High & Rising Regional Demand",
            "mr": "उच्च व वाढती प्रादेशिक मागणी",
            "hi": "उच्च और बढ़ती क्षेत्रीय मांग",
        }
    elif crop_info["demand_trend"] == "Moderate-High":
        demand_obj = {
            "en": "Moderate-High Steady Demand",
            "mr": "मध्यम-उच्च व स्थिर मागणी",
            "hi": "मध्यम-उच्च और स्थिर मांग",
        }
    else:
        demand_obj = {
            "en": "Steady Baseline Demand",
            "mr": "स्थिर व नियमित बाजार मागणी",
            "hi": "स्थिर और नियमित बाजार मांग",
        }

    official_mandi_dist = _normalize_mandi_district(mandi["district"])
    return {
        "recommended_market": {
            "id": mandi["id"],
            "name": mandi["name"],
            "district": {
                "en": official_mandi_dist,
                "mr": mandi["district_mr"],
                "hi": get_district_hi(official_mandi_dist, mandi["district_mr"]),
            },
            "distance_km": distance_km,
            "data_source": "agmarknet-live" if live_modal else "apmc-mandi-dataset",
            "live_api_status": market_api_status,
            "synthetic_dataset": not bool(live_modal),
        },
        "current_price_per_quintal_inr": int(current_price),
        "historical_prices": history,
        "best_selling_months": enrich_months(crop_info["best_months"]),
        "demand_trend": demand_obj,
        "ai_predicted_price_range": {
            "min_inr": pred_low,
            "median_inr": pred_med,
            "max_inr": pred_high,
            "unit": {"en": "₹ / Quintal", "mr": "₹ / क्विंटल", "hi": "₹ / क्विंटल"},
        },
        "estimated_gross_revenue": {
            "min_inr": int(rev_min),
            "max_inr": int(rev_max),
            "yield_range_q_per_acre": crop_info["yield_q_acre"],
            "land_area_acres": acres,
        },
        "net_profit_omission_note": {
            "en": "Note on Profit Prediction: Net profit is intentionally omitted because actual profit depends on dynamic, uncontrollable factors (such as labor cost surges, transportation variations, storage losses, and market shifts) that cannot be accurately evaluated or predicted.",
            "mr": "नफ्याच्या अंदाजाबाबत नोंद: निव्वळ नफा (Net Profit) मुद्दाम दाखवलेला नाही कारण प्रत्यक्ष नफा मजुरी दरातील चढउतार, वाहतूक खर्च, साठवणूक नुकसान आणि बाजारातील अकल्पित बदल यांसारख्या गतिमान व अनियंत्रित घटकांवर अवलंबून असतो, ज्यांचा अचूक अंदाज बांधता येत नाही.",
            "hi": "लाभ पूर्वानुमान पर नोट: शुद्ध लाभ (Net Profit) जानबूझकर शामिल नहीं किया गया है क्योंकि वास्तविक लाभ मजदूरी लागत में उतार-चढ़ाव, परिवहन खर्च, भंडारण हानि और बाजार के बदलाव जैसे अनियंत्रित कारकों पर निर्भर करता है, जिनका सटीक अनुमान संभव नहीं है।",
        },
    }


def quick_revenue_estimate_sync(crop_info: dict, district: Optional[str], lat: Optional[float], lon: Optional[float], acres: float) -> tuple[int, int]:
    """Fast synchronous revenue estimate for the Top-5 Quick Comparison Chart."""
    mandi, _ = find_nearest_mandi(district, lat, lon)
    sub = _get_series(crop_info["key"], mandi["id"])
    pred_low, _, pred_high = _forecast_future_price_range(crop_info["key"], mandi["id"], sub, horizon_months=3)
    y_min, y_max = crop_info["yield_q_acre"]
    return int(round(acres * y_min * pred_low, -2)), int(round(acres * y_max * pred_high, -2))


def list_mandis_public() -> list[dict]:
    """Returns regional APMC mandi catalog with normalized district names."""
    return [
        {
            "id": m["id"],
            "name": m["name"],
            "district": {"en": _normalize_mandi_district(m["district"]), "mr": m["district_mr"]},
            "lat": m["lat"],
            "lon": m["lon"],
        }
        for m in load_mandis()
    ]


def get_market_overview_sync(
    crop_knowledge: dict,
    district: Optional[str],
    lat: Optional[float],
    lon: Optional[float],
    mandi_id: Optional[str] = None,
) -> dict:
    """Returns a regional APMC price & forecast overview across all crops from the local indexed dataset."""
    mandis = load_mandis()
    if mandi_id:
        match = next((m for m in mandis if m["id"] == mandi_id), None)
        if match is not None:
            mandi = match
            distance_km = round(haversine_km(lat, lon, mandi["lat"], mandi["lon"]), 1) if (lat is not None and lon is not None) else 0.0
        else:
            mandi, distance_km = find_nearest_mandi(district, lat, lon)
    else:
        mandi, distance_km = find_nearest_mandi(district, lat, lon)

    items = []
    for crop_key, crop_info in crop_knowledge.items():
        sub = _get_series(crop_key, mandi["id"])
        if sub.empty:
            continue
        latest = sub.iloc[-1]
        prev = sub.iloc[-4] if len(sub) >= 4 else sub.iloc[0]
        latest_modal = int(latest["modal_price"])
        prev_modal = int(prev["modal_price"])
        change_pct = round(((latest_modal - prev_modal) / max(1, prev_modal)) * 100.0, 1)
        pred_low, pred_med, pred_high = _forecast_future_price_range(crop_key, mandi["id"], sub, horizon_months=3)
        last_dt = pd.to_datetime(latest["date"])
        target_year = last_dt.year + (last_dt.month - 1 + 3) // 12
        target_month = (last_dt.month - 1 + 3) % 12 + 1
        items.append({
            "crop_key": crop_key,
            "name": enrich_crop_name(crop_key, crop_info["name"]),
            "color": crop_info["color"],
            "latest_date": str(latest["date"])[:7],
            "forecast_horizon_months": 3,
            "forecast_target_period": f"{target_year:04d}-{target_month:02d}",
            "min_price_inr": int(latest["min_price"]),
            "modal_price_inr": latest_modal,
            "max_price_inr": int(latest["max_price"]),
            "arrivals_quintals": int(latest["arrivals_quintals"]),
            "quarter_change_pct": change_pct,
            "forecast_low_inr": pred_low,
            "forecast_median_inr": pred_med,
            "forecast_high_inr": pred_high,
            "best_selling_months": enrich_months(crop_info["best_months"]),
            "demand_trend": crop_info["demand_trend"],
        })
    items.sort(key=lambda r: r["modal_price_inr"], reverse=True)
    return {
        "mandi": {
            "id": mandi["id"],
            "name": mandi["name"],
            "district": {
                "en": _normalize_mandi_district(mandi["district"]),
                "mr": mandi["district_mr"],
                "hi": get_district_hi(_normalize_mandi_district(mandi["district"]), mandi["district_mr"]),
            },
            "distance_km": distance_km,
            "data_source": "apmc-mandi-dataset",
            "live_api_status": "not_configured" if not settings.agmarknet_api_key else "dataset-overview",
            "synthetic_dataset": True,
        },
        "disclaimer": {
            "en": "These are synthetic reference APMC prices, not verified live auction rates. Check your local APMC or e-NAM portal before making selling decisions.",
            "mr": "हे कृत्रिम (Synthetic) संदर्भ APMC दर आहेत, प्रत्यक्ष लिलाव दर नाहीत. विक्रीचा निर्णय घेण्यापूर्वी स्थानिक APMC बाजार समिती किंवा e-NAM पोर्टलवर दर तपासा.",
            "hi": "ये सिंथेटिक संदर्भ APMC भाव हैं, सत्यापित लाइव नीलामी दर नहीं। बिक्री का निर्णय लेने से पहले अपनी स्थानीय APMC मंडी या e-NAM पोर्टल पर भाव जांचें।",
        },
        "prices": items,
    }
