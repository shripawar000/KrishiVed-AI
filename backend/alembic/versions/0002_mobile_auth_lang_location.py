"""Add nullable unique mobile_number, Hindi language support, and saved location hierarchy.

Revision ID: 0002_mobile_auth_lang_location
Revises: 0001_initial_auth_persistence
Create Date: 2026-12-26
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_mobile_auth_lang_location"
down_revision: Union[str, None] = "0001_initial_auth_persistence"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    is_sqlite = bind.dialect.name == "sqlite"
    if is_sqlite:
        bind.execute(sa.text("PRAGMA foreign_keys=OFF"))

    try:
        if is_sqlite:
            # SQLite batch recreation preserves existing rows while updating CHECK constraints cleanly.
            with op.batch_alter_table("users", recreate="always") as batch_op:
                batch_op.drop_constraint("ck_users_language", type_="check")
                batch_op.add_column(sa.Column("mobile_number", sa.String(length=16), nullable=True))
                batch_op.add_column(
                    sa.Column("mobile_verified", sa.Boolean(), nullable=False, server_default=sa.false())
                )
                batch_op.add_column(sa.Column("default_state", sa.String(length=80), nullable=True))
                batch_op.add_column(sa.Column("default_taluka", sa.String(length=80), nullable=True))
                batch_op.add_column(sa.Column("default_locality", sa.String(length=120), nullable=True))
                batch_op.add_column(sa.Column("default_lat", sa.Float(), nullable=True))
                batch_op.add_column(sa.Column("default_lon", sa.Float(), nullable=True))
                batch_op.add_column(sa.Column("default_location_source", sa.String(length=24), nullable=True))
                batch_op.create_check_constraint(
                    "ck_users_language", "preferred_language IN ('en', 'mr', 'hi')"
                )
                batch_op.create_check_constraint(
                    "ck_users_loc_source",
                    "default_location_source IS NULL OR default_location_source IN ('gps', 'manual')",
                )
                batch_op.create_unique_constraint("uq_users_mobile_number", ["mobile_number"])
                batch_op.create_index("ix_users_mobile_number", ["mobile_number"], unique=True)

            with op.batch_alter_table("farms") as batch_op:
                batch_op.add_column(sa.Column("state", sa.String(length=80), nullable=True))
                batch_op.add_column(sa.Column("taluka", sa.String(length=80), nullable=True))
                batch_op.add_column(sa.Column("locality", sa.String(length=120), nullable=True))
        else:
            op.drop_constraint("ck_users_language", "users", type_="check")
            op.add_column("users", sa.Column("mobile_number", sa.String(length=16), nullable=True))
            op.add_column(
                "users",
                sa.Column("mobile_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
            )
            op.add_column("users", sa.Column("default_state", sa.String(length=80), nullable=True))
            op.add_column("users", sa.Column("default_taluka", sa.String(length=80), nullable=True))
            op.add_column("users", sa.Column("default_locality", sa.String(length=120), nullable=True))
            op.add_column("users", sa.Column("default_lat", sa.Float(), nullable=True))
            op.add_column("users", sa.Column("default_lon", sa.Float(), nullable=True))
            op.add_column("users", sa.Column("default_location_source", sa.String(length=24), nullable=True))
            op.create_check_constraint(
                "ck_users_language", "users", "preferred_language IN ('en', 'mr', 'hi')"
            )
            op.create_check_constraint(
                "ck_users_loc_source",
                "users",
                "default_location_source IS NULL OR default_location_source IN ('gps', 'manual')",
            )
            op.create_unique_constraint("uq_users_mobile_number", "users", ["mobile_number"])
            op.create_index("ix_users_mobile_number", "users", ["mobile_number"], unique=True)

            op.add_column("farms", sa.Column("state", sa.String(length=80), nullable=True))
            op.add_column("farms", sa.Column("taluka", sa.String(length=80), nullable=True))
            op.add_column("farms", sa.Column("locality", sa.String(length=120), nullable=True))
    finally:
        if is_sqlite:
            bind.execute(sa.text("PRAGMA foreign_keys=ON"))
            fk_issues = bind.execute(sa.text("PRAGMA foreign_key_check")).fetchall()
            if fk_issues:
                raise RuntimeError(f"SQLite foreign key integrity check failed: {fk_issues}")


def downgrade() -> None:
    bind = op.get_bind()
    is_sqlite = bind.dialect.name == "sqlite"
    if is_sqlite:
        bind.execute(sa.text("PRAGMA foreign_keys=OFF"))
        bind.execute(sa.text("UPDATE users SET preferred_language = 'en' WHERE preferred_language = 'hi'"))

    try:
        if is_sqlite:
            with op.batch_alter_table("farms") as batch_op:
                batch_op.drop_column("locality")
                batch_op.drop_column("taluka")
                batch_op.drop_column("state")

            with op.batch_alter_table("users", recreate="always") as batch_op:
                batch_op.drop_index("ix_users_mobile_number")
                batch_op.drop_constraint("uq_users_mobile_number", type_="unique")
                batch_op.drop_constraint("ck_users_loc_source", type_="check")
                batch_op.drop_constraint("ck_users_language", type_="check")
                batch_op.drop_column("default_location_source")
                batch_op.drop_column("default_lon")
                batch_op.drop_column("default_lat")
                batch_op.drop_column("default_locality")
                batch_op.drop_column("default_taluka")
                batch_op.drop_column("default_state")
                batch_op.drop_column("mobile_verified")
                batch_op.drop_column("mobile_number")
                batch_op.create_check_constraint(
                    "ck_users_language", "preferred_language IN ('en', 'mr')"
                )
        else:
            op.drop_column("farms", "locality")
            op.drop_column("farms", "taluka")
            op.drop_column("farms", "state")

            op.drop_index("ix_users_mobile_number", table_name="users")
            op.drop_constraint("uq_users_mobile_number", "users", type_="unique")
            op.drop_constraint("ck_users_loc_source", "users", type_="check")
            op.drop_constraint("ck_users_language", "users", type_="check")
            op.drop_column("users", "default_location_source")
            op.drop_column("users", "default_lon")
            op.drop_column("users", "default_lat")
            op.drop_column("users", "default_locality")
            op.drop_column("users", "default_taluka")
            op.drop_column("users", "default_state")
            op.drop_column("users", "mobile_verified")
            op.drop_column("users", "mobile_number")
            op.create_check_constraint(
                "ck_users_language", "users", "preferred_language IN ('en', 'mr')"
            )
    finally:
        if is_sqlite:
            bind.execute(sa.text("PRAGMA foreign_keys=ON"))
