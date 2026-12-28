"""
Weather Telemetry & Smart Rain-Window Engine.
Supports keyless Open-Meteo real-time + 7-day forecast (primary), optional OpenWeatherMap
(via KRISHIVED_OPENWEATHER_API_KEY), parallel Nominatim reverse-geocoding for exact
Maharashtra administrative district identification in GPS mode, and district-calibrated
regional climatology fallback when offline.
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

import httpx

from app.config import settings
from app.core.crop_i18n import get_district_hi

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

WMO_CODES = {
    0: {"en": "Clear Sky", "mr": "निरभ्र आकाश", "hi": "साफ़ आसमान"},
    1: {"en": "Mainly Clear", "mr": "मुख्यतः निरभ्र", "hi": "मुख्यतः साफ़"},
    2: {"en": "Partly Cloudy", "mr": "अंशतः ढगाळ", "hi": "आंशिक रूप से बादल"},
    3: {"en": "Overcast", "mr": "पूर्ण ढगाळ", "hi": "घने बादल"},
    45: {"en": "Foggy", "mr": "धुके", "hi": "कोहरा"},
    48: {"en": "Depositing Rime Fog", "mr": "दाट धुके", "hi": "घना कोहरा"},
    51: {"en": "Light Drizzle", "mr": "हलकी रिमझिम", "hi": "हल्की बूंदाबांदी"},
    53: {"en": "Moderate Drizzle", "mr": "मध्यम रिमझिम", "hi": "मध्यम बूंदाबांदी"},
    55: {"en": "Dense Drizzle", "mr": "दाट रिमझिम", "hi": "तेज़ बूंदाबांदी"},
    61: {"en": "Light Rain", "mr": "हलका पाऊस", "hi": "हल्की बारिश"},
    63: {"en": "Moderate Rain", "mr": "मध्यम पाऊस", "hi": "मध्यम बारिश"},
    65: {"en": "Heavy Rain", "mr": "जोरदार पाऊस", "hi": "भारी बारिश"},
    56: {"en": "Light Freezing Drizzle", "mr": "हलकी थंड रिमझिम", "hi": "हल्की ठंडी बूंदाबांदी"},
    57: {"en": "Dense Freezing Drizzle", "mr": "दाट थंड रिमझिम", "hi": "घनी ठंडी बूंदाबांदी"},
    66: {"en": "Light Freezing Rain", "mr": "हलका थंड पाऊस", "hi": "हल्की बर्फीली बारिश"},
    67: {"en": "Heavy Freezing Rain", "mr": "जोरदार थंड पाऊस", "hi": "तेज़ बर्फीली बारिश"},
    71: {"en": "Light Snow", "mr": "हलकी बर्फवृष्टी", "hi": "हल्की बर्फबारी"},
    73: {"en": "Moderate Snow", "mr": "मध्यम बर्फवृष्टी", "hi": "मध्यम बर्फबारी"},
    75: {"en": "Heavy Snow", "mr": "जोरदार बर्फवृष्टी", "hi": "भारी बर्फबारी"},
    80: {"en": "Rain Showers", "mr": "पावसाच्या सरी", "hi": "बारिश की बौछारें"},
    81: {"en": "Moderate Rain Showers", "mr": "मध्यम पावसाच्या सरी", "hi": "मध्यम बौछारें"},
    82: {"en": "Violent Rain Showers", "mr": "मुसळधार सरी", "hi": "मूसलाधार बौछारें"},
    85: {"en": "Light Snow Showers", "mr": "हलक्या हिम सरी", "hi": "हल्की हिम बौछारें"},
    86: {"en": "Heavy Snow Showers", "mr": "जोरदार हिम सरी", "hi": "तेज़ हिम बौछारें"},
    95: {"en": "Thunderstorm", "mr": "वादळी पाऊस", "hi": "आंधी-तूफान"},
    96: {"en": "Thunderstorm with Light Hail", "mr": "हलक्या गारपीटीसह वादळी पाऊस", "hi": "हल्की ओलावृष्टि के साथ आंधी"},
    99: {"en": "Thunderstorm with Heavy Hail", "mr": "जोरदार गारपीटीसह वादळी पाऊस", "hi": "तेज़ ओलावृष्टि के साथ आंधी"},
}


def load_mandis() -> list[dict]:
    with open(DATA_DIR / "mandis.json", "r", encoding="utf-8") as f:
        return json.load(f)


def load_districts() -> list[dict]:
    path = DATA_DIR / "maharashtra_districts.json"
    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return load_mandis()


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def find_district_by_name(district_name: str) -> Optional[dict]:
    if not district_name:
        return None
    cleaned = district_name.strip().lower()
    for prefix in ("dist. ", "dist ", "district ", "zilla ", "जिल्हा "):
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix) :].strip()
    for suffix in (" district", " taluka", " division", " city", " तहसील", " जिल्हा"):
        if cleaned.endswith(suffix):
            cleaned = cleaned[: -len(suffix)].strip()

    for d in load_districts():
        if d["district"].lower() == cleaned:
            return d
        for alias in d.get("aliases", []):
            if alias.lower() == cleaned:
                return d
    return None


def find_nearest_district(lat: float, lon: float) -> tuple[dict, float]:
    districts = load_districts()
    nearest = min(districts, key=lambda d: haversine_km(lat, lon, d["lat"], d["lon"]))
    dist_km = round(haversine_km(lat, lon, nearest["lat"], nearest["lon"]), 1)
    return nearest, dist_km


def validate_coordinates(lat: float, lon: float) -> tuple[float, float]:
    """Strictly validate finite latitude and longitude bounds."""
    if lat is None or lon is None:
        raise ValueError("Both latitude and longitude are required.")
    lat_f = float(lat)
    lon_f = float(lon)
    if not (math.isfinite(lat_f) and math.isfinite(lon_f)):
        raise ValueError("Coordinates must be finite numbers.")
    if not (-90.0 <= lat_f <= 90.0) or not (-180.0 <= lon_f <= 180.0):
        raise ValueError("Coordinates out of valid bounds (lat: -90..90, lon: -180..180).")
    return lat_f, lon_f


def resolve_location(
    district: Optional[str] = None,
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
    mode: Optional[str] = None,
) -> tuple[str, dict, float, float, float]:
    """
    Strictly separates GPS coordinates from manual district selection so a selected
    district never falls back to another city, and GPS coordinates are always preserved.
    """
    if mode == "gps" or (latitude is not None and longitude is not None and not district):
        lat_f, lon_f = validate_coordinates(latitude, longitude)
        nearest, dist_km = find_nearest_district(lat_f, lon_f)
        return "gps", nearest, lat_f, lon_f, dist_km

    if district:
        rec = find_district_by_name(district)
        if rec is None:
            raise ValueError(f"Unknown Maharashtra district '{district}'.")
        return "district", rec, float(rec["lat"]), float(rec["lon"]), 0.0

    default_rec = find_district_by_name("Pune") or load_districts()[0]
    return "district", default_rec, float(default_rec["lat"]), float(default_rec["lon"]), 0.0


MAX_CONSISTENT_DISTRICT_KM = 180.0


def _build_hierarchy_from_address(addr: dict, matched_dist: Optional[dict]) -> dict:
    locality = (
        addr.get("village")
        or addr.get("hamlet")
        or addr.get("suburb")
        or addr.get("neighbourhood")
        or addr.get("quarter")
        or addr.get("isolated_dwelling")
    )
    town_city = addr.get("town") or addr.get("city") or addr.get("municipality")
    taluka = addr.get("subdistrict") or addr.get("county") or addr.get("city_district")
    raw_district = addr.get("state_district") or addr.get("district") or addr.get("county") or town_city
    district = matched_dist["district"] if matched_dist else raw_district
    # Avoid duplicating identical district string inside taluka
    if taluka and district and taluka.strip().lower() == str(district).strip().lower():
        taluka = None
    return {
        "locality": str(locality).strip() if locality else None,
        "town_city": str(town_city).strip() if town_city else None,
        "taluka": str(taluka).strip() if taluka else None,
        "district": str(district).strip() if district else None,
        "state": str(addr.get("state")).strip() if addr.get("state") else None,
        "country": str(addr.get("country")).strip() if addr.get("country") else None,
        "postcode": str(addr.get("postcode")).strip() if addr.get("postcode") else None,
    }


def _format_hierarchy_label(hierarchy: dict) -> Optional[str]:
    parts: list[str] = []
    for key in ("locality", "town_city", "taluka", "district", "state"):
        val = hierarchy.get(key)
        if val and val.lower() not in [p.lower() for p in parts]:
            parts.append(val)
    return ", ".join(parts[:3]) if parts else None


async def _reverse_geocode_gps(lat: float, lon: float) -> dict:
    """
    Reverse-geocodes GPS coordinates via Nominatim (zoom=14, addressdetails=1) to extract
    full administrative hierarchy and validate consistency against actual coordinates.
    Never silently substitutes a wrong/default district on failure.
    """
    try:
        lat_f, lon_f = validate_coordinates(lat, lon)
    except ValueError as exc:
        return {
            "status": "invalid",
            "label": None,
            "hierarchy": {},
            "matched_district": None,
            "error": str(exc),
        }

    try:
        async with httpx.AsyncClient(
            timeout=6.0,
            http2=False,
            headers={"User-Agent": "KRISHIVED-ADSS/1.0 (agricultural-dss)"},
        ) as client:
            resp = await client.get(
                "https://nominatim.openstreetmap.org/reverse",
                params={
                    "format": "jsonv2",
                    "lat": round(lat_f, 5),
                    "lon": round(lon_f, 5),
                    "zoom": 14,
                    "addressdetails": 1,
                },
            )
            if resp.status_code != 200:
                return {
                    "status": "failed",
                    "label": None,
                    "hierarchy": {},
                    "matched_district": None,
                    "error": f"Reverse geocoding returned HTTP {resp.status_code}.",
                }
            data = resp.json()
            addr = data.get("address") or {}
            if not addr:
                return {
                    "status": "failed",
                    "label": None,
                    "hierarchy": {},
                    "matched_district": None,
                    "error": "No address hierarchy returned for these coordinates.",
                }

            matched_dist = None
            for field in ("state_district", "district", "county", "city", "town"):
                cand = addr.get(field)
                if cand:
                    found = find_district_by_name(str(cand))
                    if found:
                        matched_dist = found
                        break

            # Sanity-check coordinate consistency: reject reverse-geocode district match if
            # the matched Maharashtra district HQ contradicts the coordinates by > 180 km.
            status_flag = "ok"
            error_msg = None
            if matched_dist is not None:
                dist_check_km = haversine_km(lat_f, lon_f, matched_dist["lat"], matched_dist["lon"])
                if dist_check_km > MAX_CONSISTENT_DISTRICT_KM:
                    logger.warning(
                        "Rejecting inconsistent reverse-geocode district %s (%.1f km away from %s, %s)",
                        matched_dist["district"],
                        dist_check_km,
                        lat_f,
                        lon_f,
                    )
                    status_flag = "mismatch"
                    error_msg = (
                        f"Resolved district '{matched_dist['district']}' is {dist_check_km:.0f} km from coordinates; "
                        "please confirm your district manually."
                    )
                    matched_dist = None

            hierarchy = _build_hierarchy_from_address(addr, matched_dist)
            label = _format_hierarchy_label(hierarchy)
            return {
                "status": status_flag,
                "label": label,
                "hierarchy": hierarchy,
                "matched_district": matched_dist,
                "error": error_msg,
            }
    except Exception as exc:
        logger.warning("Reverse geocode failed for (%s, %s): %s", lat_f, lon_f, exc)
        return {
            "status": "failed",
            "label": None,
            "hierarchy": {},
            "matched_district": None,
            "error": str(exc) or exc.__class__.__name__,
        }


async def reverse_geocode_location(lat: float, lon: float) -> dict:
    """Public reverse-geocode lookup preserving actual coordinates regardless of provider outcome."""
    lat_f, lon_f = validate_coordinates(lat, lon)
    geo = await _reverse_geocode_gps(lat_f, lon_f)
    matched = geo.get("matched_district")
    return {
        "latitude": round(lat_f, 5),
        "longitude": round(lon_f, 5),
        "coordinates_preserved": True,
        "reverse_geocode_status": geo["status"],
        "error": geo.get("error"),
        "location_label": geo.get("label"),
        "location_hierarchy": geo.get("hierarchy") or {},
        "matched_district": matched["district"] if matched else None,
        "matched_district_mr": matched["district_mr"] if matched else None,
        "matched_zone": matched.get("zone") if matched else None,
    }


def _compute_rain_window(daily_probs: list[float], daily_sums: list[float]) -> tuple[dict, float, float]:
    rainy_days = [
        idx + 1
        for idx, (p, s) in enumerate(zip(daily_probs, daily_sums))
        if (p is not None and p >= 50) or (s is not None and s >= 4.0)
    ]
    next_5_prob = max([p for p in daily_probs[:5] if p is not None], default=0.0)
    next_5_sum = sum([s for s in daily_sums[:5] if s is not None])

    if not rainy_days:
        window = {
            "en": "No significant rain expected in the next 7 days",
            "mr": "पुढील ७ दिवसांत लक्षणीय पावसाची शक्यता नाही",
            "hi": "अगले 7 दिनों में भारी बारिश की संभावना नहीं है",
        }
    else:
        first_day = rainy_days[0]
        last_day = min(7, max(first_day + 2, rainy_days[-1]))
        if first_day == 1:
            hi_end = min(3, last_day)
            window = {
                "en": f"1–{hi_end} days",
                "mr": f"१–{hi_end} दिवसांत",
                "hi": f"1–{hi_end} दिनों में",
            }
        else:
            lo = max(1, first_day - 1)
            hi = min(7, max(lo + 2, last_day))
            window = {
                "en": f"{lo}–{hi} days",
                "mr": f"{lo}–{hi} दिवसांत",
                "hi": f"{lo}–{hi} दिनों में",
            }

    return window, round(float(next_5_prob), 1), round(float(next_5_sum), 1)


def _build_daily_forecast_list(daily: dict) -> list[dict]:
    dates = daily.get("time", [])
    t_max = daily.get("temperature_2m_max", [])
    t_min = daily.get("temperature_2m_min", [])
    p_sum = daily.get("precipitation_sum", [])
    p_prob = daily.get("precipitation_probability_max", [])
    codes = daily.get("weather_code", [])

    items = []
    for idx, d_str in enumerate(dates[:7]):
        code = int(codes[idx]) if idx < len(codes) and codes[idx] is not None else 2
        items.append({
            "date": d_str,
            "temp_max": round(float(t_max[idx]), 1) if idx < len(t_max) and t_max[idx] is not None else None,
            "temp_min": round(float(t_min[idx]), 1) if idx < len(t_min) and t_min[idx] is not None else None,
            "precip_sum_mm": round(float(p_sum[idx]), 1) if idx < len(p_sum) and p_sum[idx] is not None else 0.0,
            "precip_prob_pct": round(float(p_prob[idx]), 0) if idx < len(p_prob) and p_prob[idx] is not None else 0.0,
            "weather_condition": WMO_CODES.get(code, WMO_CODES[2]),
        })
    return items


def _build_regional_fallback(
    resolved_mode: str,
    ref_rec: dict,
    lat: float,
    lon: float,
    dist_km: float,
    season: str,
    reason: str,
    gps_place: Optional[str] = None,
    geo_info: Optional[dict] = None,
) -> dict:
    season_baselines = {
        "Kharif": {"temp": 27.6, "hum": 74.0, "rain_24h": 5.2, "press": 1007.5, "cloud": 62.0, "wmo": 2, "prob_5d": 68.0, "sum_5d": 28.0},
        "Rabi": {"temp": 22.8, "hum": 48.0, "rain_24h": 0.0, "press": 1014.8, "cloud": 18.0, "wmo": 1, "prob_5d": 12.0, "sum_5d": 0.8},
        "Summer": {"temp": 34.0, "hum": 38.0, "rain_24h": 0.0, "press": 1007.2, "cloud": 20.0, "wmo": 0, "prob_5d": 15.0, "sum_5d": 1.2},
        "Whole Year": {"temp": 26.8, "hum": 64.0, "rain_24h": 2.4, "press": 1010.5, "cloud": 44.0, "wmo": 2, "prob_5d": 54.0, "sum_5d": 18.0},
    }
    base = season_baselines.get(season, season_baselines["Kharif"])
    offset = ref_rec.get("climate_offset", {"temp_delta": 0.0, "hum_delta": 0.0, "wind_base": 11.0})

    temp = round(base["temp"] + float(offset.get("temp_delta", 0.0)), 1)
    hum = round(max(18.0, min(96.0, base["hum"] + float(offset.get("hum_delta", 0.0)))), 1)
    wind = round(float(offset.get("wind_base", 11.0)), 1)
    seasonal_rain = ref_rec["seasonal_rainfall_mm"].get(season, ref_rec["seasonal_rainfall_mm"]["Kharif"])

    today = date.today()
    probs = []
    sums = []
    daily_list = []
    for i in range(7):
        d = today + timedelta(days=i)
        wave = math.sin((i + (lat % 3)) * 0.9)
        day_max = round(temp + 4.2 + wave * 1.1, 1)
        day_min = round(temp - 6.5 + wave * 0.7, 1)
        day_prob = round(max(5.0, min(92.0, base["prob_5d"] - (i * 4.0) + (offset.get("hum_delta", 0.0) * 0.6))), 0)
        day_sum = round(max(0.0, (base["sum_5d"] / 5.0) * (day_prob / 65.0)), 1) if day_prob >= 45 else 0.0
        probs.append(day_prob)
        sums.append(day_sum)
        code = 61 if day_prob >= 65 else (2 if day_prob >= 35 else 1)
        daily_list.append({
            "date": d.isoformat(),
            "temp_max": day_max,
            "temp_min": day_min,
            "precip_sum_mm": day_sum,
            "precip_prob_pct": day_prob,
            "weather_condition": WMO_CODES[code],
        })

    window, prob_5d, sum_5d = _compute_rain_window(probs, sums)
    geo_status = (geo_info or {}).get("status", "ok" if resolved_mode == "district" else "failed")
    geo_hierarchy = (geo_info or {}).get("hierarchy") or {}
    geo_error = (geo_info or {}).get("error")
    district_match_method = (
        "district_list"
        if resolved_mode == "district"
        else ("reverse_geocode" if (geo_info or {}).get("matched_district") is not None else "unverified_nearest")
    )
    if resolved_mode == "gps":
        if gps_place:
            loc_label = {"en": gps_place, "mr": gps_place, "hi": gps_place}
        else:
            coord_lbl = f"GPS ({lat:.4f}°N, {lon:.4f}°E)"
            loc_label = {"en": coord_lbl, "mr": coord_lbl, "hi": coord_lbl}
    else:
        loc_label = {
            "en": ref_rec["district"],
            "mr": ref_rec["district_mr"],
            "hi": get_district_hi(ref_rec["district"], ref_rec["district_mr"]),
        }

    return {
        "source": "regional-climatology-fallback",
        "is_live": False,
        "fallback_reason": reason,
        "location_mode": resolved_mode,
        "location_source": "gps" if resolved_mode == "gps" else "manual",
        "coordinates_preserved": True,
        "reverse_geocode_status": geo_status,
        "reverse_geocode_error": geo_error,
        "district_match_method": district_match_method,
        "location_hierarchy": geo_hierarchy,
        "location_label": loc_label,
        "district": ref_rec["district"],
        "district_mr": ref_rec["district_mr"],
        "zone": ref_rec.get("zone", "Maharashtra"),
        "nearest_distance_km": dist_km,
        "latitude": round(lat, 5),
        "longitude": round(lon, 5),
        "temperature": temp,
        "humidity": hum,
        "current_rain_mm": base["rain_24h"],
        "seasonal_rainfall_mm": seasonal_rain,
        "wind_speed_kmh": wind,
        "pressure_hpa": base["press"],
        "cloud_cover_pct": base["cloud"],
        "weather_condition": WMO_CODES[base["wmo"]],
        "rain_expected_window": window,
        "rain_probability_next_5d": prob_5d,
        "forecast_rain_mm_5d": sum_5d,
        "daily_forecast": daily_list,
        "timezone": "Asia/Kolkata",
        "fetched_at": datetime.now().isoformat(timespec="seconds"),
    }


async def _fetch_open_meteo_payload(lat: float, lon: float) -> dict:
    params = {
        "latitude": round(lat, 5),
        "longitude": round(lon, 5),
        "current": "temperature_2m,relative_humidity_2m,precipitation,weather_code,cloud_cover,surface_pressure,wind_speed_10m",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max",
        "forecast_days": 7,
        "timezone": "Asia/Kolkata",
    }
    timeout = max(2.0, float(settings.weather_timeout_seconds))
    last_exc = None
    for attempt in range(2):
        try:
            async with httpx.AsyncClient(
                timeout=timeout,
                http2=False,
                headers={"User-Agent": "KRISHIVED-ADSS/1.0"},
            ) as client:
                resp = await client.get("https://api.open-meteo.com/v1/forecast", params=params)
                resp.raise_for_status()
                return resp.json()
        except Exception as exc:
            last_exc = exc
            if attempt == 0:
                await asyncio.sleep(0.35)
    raise last_exc


async def fetch_weather(
    district: Optional[str] = None,
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
    season: str = "Kharif",
    mode: Optional[str] = None,
) -> dict:
    resolved_mode, ref_rec, lat, lon, dist_km = resolve_location(
        district=district,
        latitude=latitude,
        longitude=longitude,
        mode=mode,
    )

    # 1. Try OpenWeatherMap if explicitly configured
    if settings.weather_provider == "openweather" and settings.openweather_api_key:
        try:
            async with httpx.AsyncClient(timeout=settings.weather_timeout_seconds) as client:
                r = await client.get(
                    "https://api.openweathermap.org/data/2.5/weather",
                    params={"lat": lat, "lon": lon, "appid": settings.openweather_api_key, "units": "metric"},
                )
                r.raise_for_status()
                d = r.json()
                cond_en = d["weather"][0]["description"].title()
                seasonal_rain = ref_rec["seasonal_rainfall_mm"].get(season, ref_rec["seasonal_rainfall_mm"]["Kharif"])
                return {
                    "source": "openweather",
                    "is_live": True,
                    "fallback_reason": None,
                    "location_mode": resolved_mode,
                    "location_label": {"en": ref_rec["district"], "mr": ref_rec["district_mr"]},
                    "district": ref_rec["district"],
                    "district_mr": ref_rec["district_mr"],
                    "zone": ref_rec.get("zone", "Maharashtra"),
                    "nearest_distance_km": dist_km,
                    "latitude": round(lat, 4),
                    "longitude": round(lon, 4),
                    "temperature": round(float(d["main"]["temp"]), 1),
                    "humidity": round(float(d["main"]["humidity"]), 1),
                    "current_rain_mm": round(float(d.get("rain", {}).get("1h", 0.0)), 1),
                    "seasonal_rainfall_mm": seasonal_rain,
                    "wind_speed_kmh": round(float(d["wind"]["speed"]) * 3.6, 1),
                    "pressure_hpa": round(float(d["main"]["pressure"]), 1),
                    "cloud_cover_pct": round(float(d["clouds"]["all"]), 1),
                    "weather_condition": {"en": cond_en, "mr": cond_en},
                    "rain_expected_window": {"en": "Estimated (no 7-day forecast from OpenWeather current API)", "mr": "अंदाजित (सध्याच्या OpenWeather डेटामध्ये ७-दिवसांचा अंदाज उपलब्ध नाही)"},
                    "rain_probability_next_5d": 62.0 if d["clouds"]["all"] > 50 else 25.0,
                    "forecast_rain_mm_5d": 22.0 if d["clouds"]["all"] > 50 else 4.0,
                    "daily_forecast": [],
                    "forecast_is_estimated": True,
                    "fetched_at": datetime.now().isoformat(timespec="seconds"),
                }
        except Exception as exc:
            logger.warning("OpenWeather lookup failed for (%s, %s): %s", lat, lon, exc)

    # 2. Primary Live Provider: Open-Meteo (plus parallel Nominatim district resolution in GPS mode)
    gps_place = None
    geo_info: Optional[dict] = None
    try:
        if resolved_mode == "gps":
            payload, geo_info = await asyncio.gather(
                _fetch_open_meteo_payload(lat, lon),
                _reverse_geocode_gps(lat, lon),
            )
            gps_place = geo_info.get("label")
            geo_dist = geo_info.get("matched_district")
            if geo_dist is not None:
                ref_rec = geo_dist
                dist_km = round(haversine_km(lat, lon, ref_rec["lat"], ref_rec["lon"]), 1)
        else:
            payload = await _fetch_open_meteo_payload(lat, lon)

        seasonal_rain = ref_rec["seasonal_rainfall_mm"].get(season, ref_rec["seasonal_rainfall_mm"]["Kharif"])
        geo_status = (geo_info or {}).get("status", "ok" if resolved_mode == "district" else "failed")
        geo_hierarchy = (geo_info or {}).get("hierarchy") or {}
        geo_error = (geo_info or {}).get("error")
        district_match_method = (
            "district_list"
            if resolved_mode == "district"
            else ("reverse_geocode" if (geo_info or {}).get("matched_district") is not None else "unverified_nearest")
        )
        if resolved_mode == "gps":
            # Never conflate unverified Haversine fallback district with confirmed administrative district
            if gps_place:
                loc_label = {"en": gps_place, "mr": gps_place, "hi": gps_place}
            else:
                coord_lbl = f"GPS ({lat:.4f}°N, {lon:.4f}°E)"
                loc_label = {"en": coord_lbl, "mr": coord_lbl, "hi": coord_lbl}
        else:
            loc_label = {
            "en": ref_rec["district"],
            "mr": ref_rec["district_mr"],
            "hi": get_district_hi(ref_rec["district"], ref_rec["district_mr"]),
        }

        curr = payload["current"]
        daily = payload.get("daily", {})
        probs = daily.get("precipitation_probability_max", [])
        sums = daily.get("precipitation_sum", [])
        window, prob_5d, sum_5d = _compute_rain_window(probs, sums)
        wmo = WMO_CODES.get(int(curr.get("weather_code", 2)), WMO_CODES[2])

        return {
            "source": "open-meteo",
            "is_live": True,
            "fallback_reason": None,
            "location_mode": resolved_mode,
            "location_source": "gps" if resolved_mode == "gps" else "manual",
            "coordinates_preserved": True,
            "reverse_geocode_status": geo_status,
            "reverse_geocode_error": geo_error,
            "district_match_method": district_match_method,
            "location_hierarchy": geo_hierarchy,
            "location_label": loc_label,
            "district": ref_rec["district"],
            "district_mr": ref_rec["district_mr"],
            "zone": ref_rec.get("zone", "Maharashtra"),
            "nearest_distance_km": dist_km,
            "latitude": round(lat, 5),
            "longitude": round(lon, 5),
            "weather_grid_latitude": payload.get("latitude"),
            "weather_grid_longitude": payload.get("longitude"),
            "temperature": round(float(curr["temperature_2m"]), 1),
            "humidity": round(float(curr["relative_humidity_2m"]), 1),
            "current_rain_mm": round(float(curr.get("precipitation", 0.0)), 1),
            "seasonal_rainfall_mm": seasonal_rain,
            "wind_speed_kmh": round(float(curr.get("wind_speed_10m", 10.0)), 1),
            "pressure_hpa": round(float(curr.get("surface_pressure", 1010.0)), 1),
            "cloud_cover_pct": round(float(curr.get("cloud_cover", 40.0)), 1),
            "weather_condition": wmo,
            "rain_expected_window": window,
            "rain_probability_next_5d": prob_5d,
            "forecast_rain_mm_5d": sum_5d,
            "daily_forecast": _build_daily_forecast_list(daily),
            "timezone": payload.get("timezone", "Asia/Kolkata"),
            "fetched_at": datetime.now().isoformat(timespec="seconds"),
        }
    except Exception as exc:
        logger.warning("Open-Meteo fetch failed for (%s, %s): %s", lat, lon, exc)
        if resolved_mode == "gps":
            geo_info = await _reverse_geocode_gps(lat, lon)
            gps_place = geo_info.get("label")
            geo_dist = geo_info.get("matched_district")
            if geo_dist is not None:
                ref_rec = geo_dist
                dist_km = round(haversine_km(lat, lon, ref_rec["lat"], ref_rec["lon"]), 1)
        return _build_regional_fallback(
            resolved_mode=resolved_mode,
            ref_rec=ref_rec,
            lat=lat,
            lon=lon,
            dist_km=dist_km,
            season=season,
            reason=str(exc) or exc.__class__.__name__,
            gps_place=gps_place,
            geo_info=geo_info,
        )
