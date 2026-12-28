from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field


class BilingualText(BaseModel):
    en: str
    mr: str
    hi: Optional[str] = None


class FarmerInput(BaseModel):
    # Location & Weather (Auto or Manual)
    district: str = Field(default="Pune")
    latitude: Optional[float] = Field(default=18.5204)
    longitude: Optional[float] = Field(default=73.8567)
    temperature: float = Field(default=27.5, ge=-5, le=55)
    humidity: float = Field(default=72.0, ge=5, le=100)
    rainfall_mm: float = Field(default=580.0, ge=0, le=4000, description="Effective seasonal rainfall (mm)")
    current_rain_mm: float = Field(default=4.0, ge=0, le=500, description="Recent/current 24h precipitation (mm)")
    wind_speed_kmh: float = Field(default=11.5, ge=0, le=150)
    pressure_hpa: float = Field(default=1009.0, ge=850, le=1085)
    cloud_cover_pct: float = Field(default=48.0, ge=0, le=100)
    weather_condition: str = Field(default="Partly Cloudy")
    rain_expected_window: Optional[str] = Field(default="3–5 days")
    rain_probability_next_5d: float = Field(default=68.0, ge=0, le=100)
    forecast_rain_mm_5d: float = Field(default=28.0, ge=0, le=500)

    # Farm & Soil (Manual)
    land_area_acres: float = Field(default=2.0, gt=0, le=500)
    soil_type: str = Field(default="Medium Black")
    ph: float = Field(default=6.8, ge=3.5, le=9.5)
    nitrogen: float = Field(default=42.0, ge=0, le=300)
    phosphorus: float = Field(default=46.0, ge=0, le=200)
    potassium: float = Field(default=38.0, ge=0, le=300)
    water_availability: Literal["Low", "Moderate", "High"] = Field(default="Moderate")
    water_source: str = Field(default="Borewell & Rainfed")
    irrigation_method: Literal["Drip", "Sprinkler", "Flood"] = Field(default="Drip")
    season: Literal["Kharif", "Rabi", "Summer", "Whole Year"] = Field(default="Kharif")
    budget_inr: Optional[float] = Field(default=35000.0, ge=0)


class CropRankCard(BaseModel):
    rank: int = Field(..., description="1-based ranking position sorted by recommendation_fit_score, then ml_probability_pct, then context_score_pct, then crop_key.")
    crop_key: str = Field(..., description="Stable language-independent crop identifier.")
    name: BilingualText = Field(..., description="Localized crop display names (en, mr, hi).")
    recommendation_fit_score: Optional[float] = Field(
        default=None,
        description="CANONICAL weighted Recommendation Fit Score (0–100 index, NOT a probability): 0.40 * ml_probability_pct + 0.60 * context_score_pct.",
    )
    suitability_pct: float = Field(
        ...,
        deprecated=True,
        description="LEGACY ALIAS of recommendation_fit_score (0–100 index, NOT contextual suitability alone and NOT a probability of crop success). Retained for backward compatibility.",
    )
    ml_probability_pct: float = Field(
        ...,
        description="Raw Random Forest predict_proba * 100 (model vote share across forest trees). NOT a calibrated real-world probability of crop success.",
    )
    context_score_pct: float = Field(
        ...,
        description="Rule-based Contextual Suitability score (0–100): season 30%, water 22%, agronomic feature bands 22%, soil type 18%, budget 8%.",
    )
    contextual_suitability_pct: Optional[float] = Field(
        default=None,
        description="Explicit alias of context_score_pct (rule-based Contextual Suitability, 0–100).",
    )
    revenue_min_inr: int
    revenue_max_inr: int
    water_mm_min: int
    water_mm_max: int
    duration_days_min: int
    duration_days_max: int
    fertilizer_cost_inr: int
    risk_level: BilingualText
    color: str
    short_reason: BilingualText
    supporting_factors: list[BilingualText] = Field(default_factory=list)
    cautions: list[BilingualText] = Field(default_factory=list)


class OODFeatureWarning(BaseModel):
    feature: str
    label: BilingualText
    input_value: float
    observed_min: float
    observed_max: float
    unit: str = ""
    direction: Literal["below_min", "above_max"]
    warning_code: str = Field(default="FEATURE_OUTSIDE_TRAINING_RANGE")
    warning_message: BilingualText


class OODWarning(BaseModel):
    is_ood: bool
    warning_code: Optional[str] = None
    checked_features: int = 0
    data_source: str = "crop_recommendation.csv"
    affected_features: list[OODFeatureWarning] = Field(default_factory=list)
    warning_message: Optional[BilingualText] = None


class RecommendResponse(BaseModel):
    top_crops: list[CropRankCard]
    model_info: dict
    weather_summary: dict
    input_echo: FarmerInput
    ood_warning: Optional[OODWarning] = Field(
        default=None,
        description="Backward-compatible Out-of-Distribution warning checking the 7 inputs against observed crop_recommendation.csv min/max bounds. Does not alter predictions or scores.",
    )
