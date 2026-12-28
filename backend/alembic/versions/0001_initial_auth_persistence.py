"""Initial users, sessions, farms, and saved_reports schema.

Revision ID: 0001_initial_auth_persistence
Revises: None
Create Date: 2026-12-26
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001_initial_auth_persistence"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("preferred_language", sa.String(length=2), nullable=False, server_default="en"),
        sa.Column("default_district", sa.String(length=80), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("preferred_language IN ('en', 'mr')", name="ck_users_language"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "sessions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("csrf_token_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index("ix_sessions_user_id", "sessions", ["user_id"])
    op.create_index("ix_sessions_token_hash", "sessions", ["token_hash"], unique=True)
    op.create_index("ix_sessions_expires_at", "sessions", ["expires_at"])
    op.create_index("ix_sessions_user_active", "sessions", ["user_id", "revoked_at"])

    op.create_table(
        "farms",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("district", sa.String(length=80), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column("land_area_acres", sa.Float(), nullable=True),
        sa.Column("soil_type", sa.String(length=64), nullable=False),
        sa.Column("ph", sa.Float(), nullable=True),
        sa.Column("nitrogen", sa.Float(), nullable=True),
        sa.Column("phosphorus", sa.Float(), nullable=True),
        sa.Column("potassium", sa.Float(), nullable=True),
        sa.Column("water_availability", sa.String(length=24), nullable=False),
        sa.Column("water_source", sa.String(length=64), nullable=True),
        sa.Column("irrigation_method", sa.String(length=24), nullable=False),
        sa.Column("season", sa.String(length=24), nullable=False, server_default="Kharif"),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("land_area_acres IS NULL OR (land_area_acres > 0 AND land_area_acres <= 500)", name="ck_farms_area"),
        sa.CheckConstraint("ph IS NULL OR (ph >= 3.5 AND ph <= 9.5)", name="ck_farms_ph"),
        sa.CheckConstraint("season IN ('Kharif', 'Rabi', 'Summer', 'Whole Year')", name="ck_farms_season"),
        sa.CheckConstraint("water_availability IN ('Low', 'Moderate', 'High')", name="ck_farms_water"),
        sa.CheckConstraint("irrigation_method IN ('Drip', 'Sprinkler', 'Flood')", name="ck_farms_irrigation"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_farms_user_id", "farms", ["user_id"])
    op.create_index("ix_farms_user_default", "farms", ["user_id", "is_default"])

    op.create_table(
        "saved_reports",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("farm_id", sa.String(length=36), nullable=True),
        sa.Column("crop_key", sa.String(length=64), nullable=False),
        sa.Column("crop_name_en", sa.String(length=120), nullable=False),
        sa.Column("crop_name_mr", sa.String(length=120), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("schema_version", sa.String(length=16), nullable=False, server_default="v1"),
        sa.Column("input_snapshot", sa.JSON(), nullable=False),
        sa.Column("result_snapshot", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["farm_id"], ["farms.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_reports_user_id", "saved_reports", ["user_id"])
    op.create_index("ix_reports_farm_id", "saved_reports", ["farm_id"])
    op.create_index("ix_reports_user_created", "saved_reports", ["user_id", "created_at"])
    op.create_index("ix_reports_user_crop", "saved_reports", ["user_id", "crop_key"])


def downgrade() -> None:
    op.drop_table("saved_reports")
    op.drop_table("farms")
    op.drop_table("sessions")
    op.drop_table("users")
