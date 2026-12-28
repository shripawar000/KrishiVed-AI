from __future__ import annotations

from typing import Literal, Optional
from fastapi import APIRouter, HTTPException, Query

from app.engines.weather import fetch_weather, load_districts, reverse_geocode_location

router = APIRouter(prefix="/api/weather", tags=["Weather"])


@router.get("/districts")
def list_districts():
    districts = load_districts()
    return {
        "districts": [
            {
                "district": d["district"],
                "district_mr": d["district_mr"],
                "zone": d.get("zone", "Maharashtra"),
                "state": "Maharashtra",
                "lat": d["lat"],
                "lon": d["lon"],
                "default_soil": d["default_soil"],
                "seasonal_rainfall_mm": d["seasonal_rainfall_mm"],
            }
            for d in districts
        ]
    }


@router.get("/reverse-geocode")
async def reverse_geocode(
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
):
    try:
        return await reverse_geocode_location(lat, lon)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/current")
async def get_current_weather(
    district: Optional[str] = Query(default=None),
    lat: Optional[float] = Query(default=None, ge=-90, le=90),
    lon: Optional[float] = Query(default=None, ge=-180, le=180),
    season: Literal["Kharif", "Rabi", "Summer", "Whole Year"] = Query(default="Kharif"),
    mode: Optional[Literal["gps", "district"]] = Query(default=None),
):
    try:
        return await fetch_weather(
            district=district,
            latitude=lat,
            longitude=lon,
            season=season,
            mode=mode,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
