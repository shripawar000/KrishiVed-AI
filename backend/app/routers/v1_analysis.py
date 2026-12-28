from __future__ import annotations

from typing import Literal, Optional
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.engines.crop_analysis import compare_crops, run_crop_analysis, search_crops

router = APIRouter(prefix="/api/v1", tags=["Crop Analysis v1"])


class V1CropAnalysisRequest(BaseModel):
    crop_key: str = Field(..., min_length=1, max_length=64)
    # Location (optional if omitted, weather lookup degrades safely)
    district: Optional[str] = Field(default=None, max_length=80)
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    # Required farm context
    season: Literal["Kharif", "Rabi", "Summer", "Whole Year"] = Field(...)
    soil_type: str = Field(..., min_length=1, max_length=64)
    water_availability: Literal["Low", "Moderate", "High"] = Field(...)
    irrigation_method: Literal["Drip", "Sprinkler", "Flood"] = Field(...)
    # Optional — never silently fabricated if omitted
    land_area_acres: Optional[float] = Field(default=None, gt=0, le=500)
    ph: Optional[float] = Field(default=None, ge=3.5, le=9.5)
    nitrogen: Optional[float] = Field(default=None, ge=0, le=300)
    phosphorus: Optional[float] = Field(default=None, ge=0, le=200)
    potassium: Optional[float] = Field(default=None, ge=0, le=300)


class V1CropCompareRequest(BaseModel):
    crop_keys: list[str] = Field(..., min_length=2, max_length=3)
    district: Optional[str] = Field(default=None, max_length=80)
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    season: Literal["Kharif", "Rabi", "Summer", "Whole Year"] = Field(...)
    soil_type: str = Field(..., min_length=1, max_length=64)
    water_availability: Literal["Low", "Moderate", "High"] = Field(...)
    irrigation_method: Literal["Drip", "Sprinkler", "Flood"] = Field(...)
    ph: Optional[float] = Field(default=None, ge=3.5, le=9.5)
    nitrogen: Optional[float] = Field(default=None, ge=0, le=300)
    phosphorus: Optional[float] = Field(default=None, ge=0, le=200)
    potassium: Optional[float] = Field(default=None, ge=0, le=300)


@router.get("/crops")
def v1_search_crops(q: str = Query(default="", max_length=80)):
    results = search_crops(q)
    return {"api_version": "v1", "crops": results, "total": len(results)}


@router.post("/analysis")
async def v1_analyze_crop(payload: V1CropAnalysisRequest):
    report = await run_crop_analysis(payload.crop_key, payload.model_dump())
    if report is None:
        raise HTTPException(status_code=404, detail=f"Unknown crop '{payload.crop_key}'")
    return report


@router.post("/compare")
async def v1_compare_crops(payload: V1CropCompareRequest):
    unique_keys = list(dict.fromkeys(k.strip().lower() for k in payload.crop_keys if k.strip()))
    if len(unique_keys) < 2:
        raise HTTPException(status_code=400, detail="Please select at least 2 distinct crops to compare.")
    result = await compare_crops(unique_keys, payload.model_dump())
    if len(result["comparisons"]) < 2:
        raise HTTPException(status_code=404, detail=f"Could not find at least 2 valid crops. Unknown: {result['unknown_crops']}")
    return result
