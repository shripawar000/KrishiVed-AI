from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Query

from app.core.crop_i18n import enrich_crop_name
from app.engines.market import get_market_overview_sync, list_mandis_public
from app.engines.recommender import get_crop_knowledge

router = APIRouter(prefix="/api", tags=["Market & Crops"])


@router.get("/crops")
def list_crops():
    kb = get_crop_knowledge()
    crops = [
        {
            "crop_key": k,
            "name": enrich_crop_name(k, v["name"]),
            "color": v["color"],
            "seasons": v["seasons"],
            "duration_days": v["duration_days"],
            "water_mm": v["water_mm"],
            "risk_level": v["risk_level"],
        }
        for k, v in kb.items()
    ]
    crops.sort(key=lambda c: c["name"]["en"])
    return {"crops": crops, "total": len(crops)}


@router.get("/market/mandis")
def list_market_mandis():
    mandis = list_mandis_public()
    return {"mandis": mandis, "total": len(mandis)}


@router.get("/market/prices")
def market_prices_overview(
    district: Optional[str] = Query(default="Pune"),
    mandi_id: Optional[str] = Query(default=None, max_length=64),
    lat: Optional[float] = Query(default=None, ge=-90, le=90),
    lon: Optional[float] = Query(default=None, ge=-180, le=180),
):
    kb = get_crop_knowledge()
    return get_market_overview_sync(kb, district=district, lat=lat, lon=lon, mandi_id=mandi_id)
