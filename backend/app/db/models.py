from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    JSON,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _uuid_str() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("preferred_language IN ('en', 'mr', 'hi')", name="ck_users_language"),
        CheckConstraint(
            "default_location_source IS NULL OR default_location_source IN ('gps', 'manual')",
            name="ck_users_loc_source",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    mobile_number: Mapped[Optional[str]] = mapped_column(String(16), unique=True, index=True, nullable=True)
    mobile_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    preferred_language: Mapped[str] = mapped_column(String(2), nullable=False, default="en")
    default_state: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    default_district: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    default_taluka: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    default_locality: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    default_lat: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    default_lon: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    default_location_source: Mapped[Optional[str]] = mapped_column(String(24), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    sessions: Mapped[list["UserSession"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    farms: Mapped[list["Farm"]] = relationship(back_populates="owner", cascade="all, delete-orphan")
    reports: Mapped[list["SavedReport"]] = relationship(back_populates="owner", cascade="all, delete-orphan")


class UserSession(Base):
    __tablename__ = "sessions"
    __table_args__ = (
        Index("ix_sessions_user_active", "user_id", "revoked_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    csrf_token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped[User] = relationship(back_populates="sessions")


class Farm(Base):
    __tablename__ = "farms"
    __table_args__ = (
        CheckConstraint("land_area_acres IS NULL OR (land_area_acres > 0 AND land_area_acres <= 500)", name="ck_farms_area"),
        CheckConstraint("ph IS NULL OR (ph >= 3.5 AND ph <= 9.5)", name="ck_farms_ph"),
        CheckConstraint("season IN ('Kharif', 'Rabi', 'Summer', 'Whole Year')", name="ck_farms_season"),
        CheckConstraint("water_availability IN ('Low', 'Moderate', 'High')", name="ck_farms_water"),
        CheckConstraint("irrigation_method IN ('Drip', 'Sprinkler', 'Flood')", name="ck_farms_irrigation"),
        Index("ix_farms_user_default", "user_id", "is_default"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    state: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    district: Mapped[str] = mapped_column(String(80), nullable=False)
    taluka: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    locality: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    land_area_acres: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    soil_type: Mapped[str] = mapped_column(String(64), nullable=False)
    ph: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    nitrogen: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    phosphorus: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    potassium: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    water_availability: Mapped[str] = mapped_column(String(24), nullable=False)
    water_source: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    irrigation_method: Mapped[str] = mapped_column(String(24), nullable=False)
    season: Mapped[str] = mapped_column(String(24), nullable=False, default="Kharif")
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    owner: Mapped[User] = relationship(back_populates="farms")
    reports: Mapped[list["SavedReport"]] = relationship(back_populates="farm")


class SavedReport(Base):
    __tablename__ = "saved_reports"
    __table_args__ = (
        Index("ix_reports_user_created", "user_id", "created_at"),
        Index("ix_reports_user_crop", "user_id", "crop_key"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    farm_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("farms.id", ondelete="SET NULL"), nullable=True, index=True
    )
    crop_key: Mapped[str] = mapped_column(String(64), nullable=False)
    crop_name_en: Mapped[str] = mapped_column(String(120), nullable=False)
    crop_name_mr: Mapped[str] = mapped_column(String(120), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    schema_version: Mapped[str] = mapped_column(String(16), nullable=False, default="v1")
    input_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    result_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    owner: Mapped[User] = relationship(back_populates="reports")
    farm: Mapped[Optional[Farm]] = relationship(back_populates="reports")
