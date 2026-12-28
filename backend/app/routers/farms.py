from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_db, require_csrf
from app.db.models import Farm, User

router = APIRouter(prefix="/api/farms", tags=["My Farms"])


class FarmCreateUpdate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    state: Optional[str] = Field(default=None, max_length=80)
    district: str = Field(..., min_length=2, max_length=80)
    taluka: str = Field(..., min_length=2, max_length=80)
    locality: str = Field(..., min_length=2, max_length=120)
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    land_area_acres: Optional[float] = Field(default=None, gt=0, le=500)
    soil_type: str = Field(..., min_length=1, max_length=64)
    ph: Optional[float] = Field(default=None, ge=3.5, le=9.5)
    nitrogen: Optional[float] = Field(default=None, ge=0, le=300)
    phosphorus: Optional[float] = Field(default=None, ge=0, le=200)
    potassium: Optional[float] = Field(default=None, ge=0, le=300)
    water_availability: Literal["Low", "Moderate", "High"] = Field(...)
    water_source: Optional[str] = Field(default=None, max_length=64)
    irrigation_method: Literal["Drip", "Sprinkler", "Flood"] = Field(...)
    season: Literal["Kharif", "Rabi", "Summer", "Whole Year"] = Field(default="Kharif")
    is_default: bool = Field(default=False)

    @field_validator("taluka", "locality", mode="before")
    @classmethod
    def _strip_required_location(cls, value, info):
        if value is None:
            raise ValueError(f"{'Taluka' if info.field_name == 'taluka' else 'Village / Locality'} is required.")
        cleaned = str(value).strip()
        if len(cleaned) < 2:
            raise ValueError(
                f"{'Taluka' if info.field_name == 'taluka' else 'Village / Locality'} is required (minimum 2 characters)."
            )
        return cleaned


def _serialize_farm(farm: Farm) -> dict:
    return {
        "id": farm.id,
        "name": farm.name,
        "state": farm.state,
        "district": farm.district,
        "taluka": farm.taluka,
        "locality": farm.locality,
        "latitude": farm.latitude,
        "longitude": farm.longitude,
        "land_area_acres": farm.land_area_acres,
        "soil_type": farm.soil_type,
        "ph": farm.ph,
        "nitrogen": farm.nitrogen,
        "phosphorus": farm.phosphorus,
        "potassium": farm.potassium,
        "water_availability": farm.water_availability,
        "water_source": farm.water_source,
        "irrigation_method": farm.irrigation_method,
        "season": farm.season,
        "is_default": farm.is_default,
        "created_at": farm.created_at.isoformat(),
        "updated_at": farm.updated_at.isoformat(),
    }


def _get_owned_farm(db: Session, farm_id: str, user_id: str) -> Farm:
    farm = db.query(Farm).filter(Farm.id == farm_id, Farm.user_id == user_id).first()
    if farm is None:
        raise HTTPException(status_code=404, detail="Farm not found.")
    return farm


@router.get("")
def list_farms(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    farms = (
        db.query(Farm)
        .filter(Farm.user_id == user.id)
        .order_by(Farm.is_default.desc(), Farm.updated_at.desc())
        .all()
    )
    return {"farms": [_serialize_farm(f) for f in farms]}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_farm(
    payload: FarmCreateUpdate,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    existing_count = db.query(Farm.id).filter(Farm.user_id == user.id).count()
    should_default = payload.is_default or existing_count == 0
    if should_default:
        db.query(Farm).filter(Farm.user_id == user.id, Farm.is_default.is_(True)).update({"is_default": False})

    farm = Farm(
        user_id=user.id,  # Ownership strictly from authenticated session
        name=payload.name.strip(),
        state=payload.state.strip() if payload.state else None,
        district=payload.district.strip(),
        taluka=payload.taluka.strip() if payload.taluka else None,
        locality=payload.locality.strip() if payload.locality else None,
        latitude=payload.latitude,
        longitude=payload.longitude,
        land_area_acres=payload.land_area_acres,
        soil_type=payload.soil_type.strip(),
        ph=payload.ph,
        nitrogen=payload.nitrogen,
        phosphorus=payload.phosphorus,
        potassium=payload.potassium,
        water_availability=payload.water_availability,
        water_source=payload.water_source.strip() if payload.water_source else None,
        irrigation_method=payload.irrigation_method,
        season=payload.season,
        is_default=should_default,
    )
    db.add(farm)
    db.commit()
    db.refresh(farm)
    return {"farm": _serialize_farm(farm)}


@router.get("/{farm_id}")
def get_farm(farm_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"farm": _serialize_farm(_get_owned_farm(db, farm_id, user.id))}


@router.put("/{farm_id}")
def update_farm(
    farm_id: str,
    payload: FarmCreateUpdate,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    farm = _get_owned_farm(db, farm_id, user.id)
    if payload.is_default and not farm.is_default:
        db.query(Farm).filter(Farm.user_id == user.id, Farm.is_default.is_(True)).update({"is_default": False})

    farm.name = payload.name.strip()
    farm.state = payload.state.strip() if payload.state else None
    farm.district = payload.district.strip()
    farm.taluka = payload.taluka.strip() if payload.taluka else None
    farm.locality = payload.locality.strip() if payload.locality else None
    farm.latitude = payload.latitude
    farm.longitude = payload.longitude
    farm.land_area_acres = payload.land_area_acres
    farm.soil_type = payload.soil_type.strip()
    farm.ph = payload.ph
    farm.nitrogen = payload.nitrogen
    farm.phosphorus = payload.phosphorus
    farm.potassium = payload.potassium
    farm.water_availability = payload.water_availability
    farm.water_source = payload.water_source.strip() if payload.water_source else None
    farm.irrigation_method = payload.irrigation_method
    farm.season = payload.season
    farm.is_default = payload.is_default or farm.is_default
    db.commit()
    db.refresh(farm)
    return {"farm": _serialize_farm(farm)}


@router.post("/{farm_id}/default")
def set_default_farm(
    farm_id: str,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    farm = _get_owned_farm(db, farm_id, user.id)
    db.query(Farm).filter(Farm.user_id == user.id, Farm.is_default.is_(True)).update({"is_default": False})
    farm.is_default = True
    db.commit()
    db.refresh(farm)
    return {"farm": _serialize_farm(farm)}


@router.delete("/{farm_id}")
def delete_farm(
    farm_id: str,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    farm = _get_owned_farm(db, farm_id, user.id)
    was_default = farm.is_default
    db.delete(farm)
    db.commit()

    if was_default:
        replacement = (
            db.query(Farm)
            .filter(Farm.user_id == user.id)
            .order_by(Farm.updated_at.desc())
            .first()
        )
        if replacement is not None:
            replacement.is_default = True
            db.commit()

    return {"status": "deleted", "id": farm_id}
