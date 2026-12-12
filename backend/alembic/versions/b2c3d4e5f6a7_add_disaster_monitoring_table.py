"""Add disaster_monitoring_records table for Disaster Monitoring Parameters module.

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-11-30 19:35:00.000000
"""

from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b2c3d4e5f6a7"
down_revision: Union[str, None] = "a1b2c3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "disaster_monitoring_records",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column(
            "scenario_id",
            sa.String(length=64),
            nullable=False,
            server_default="original",
        ),
        sa.Column("village_id", sa.Integer(), nullable=True),
        sa.Column("location_name", sa.String(length=150), nullable=True),
        sa.Column("disaster_type", sa.String(length=30), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False),
        sa.Column("people_affected", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("rainfall_intensity_mm_hr", sa.Float(), nullable=True),
        sa.Column("water_level_m", sa.Float(), nullable=True),
        sa.Column("water_level_change_m_hr", sa.Float(), nullable=True),
        sa.Column("soil_moisture_pct", sa.Float(), nullable=True),
        sa.Column("ground_movement_mm", sa.Float(), nullable=True),
        sa.Column("wind_speed_km_hr", sa.Float(), nullable=True),
        sa.Column("atmospheric_pressure_hpa", sa.Float(), nullable=True),
        sa.Column(
            "data_source",
            sa.String(length=50),
            nullable=False,
            server_default="manual",
        ),
        sa.Column("external_source_id", sa.String(length=120), nullable=True),
        sa.Column("raw_payload", sa.JSON(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["village_id"],
            ["affected_villages.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "disaster_type IN ('Flood', 'Landslide', 'Cyclone')",
            name="ck_monitoring_disaster_type",
        ),
        sa.CheckConstraint(
            "severity IN ('Low', 'Moderate', 'High', 'Critical')",
            name="ck_monitoring_severity",
        ),
        sa.CheckConstraint("people_affected >= 0", name="ck_monitoring_people_affected"),
        sa.CheckConstraint(
            "rainfall_intensity_mm_hr IS NULL OR rainfall_intensity_mm_hr >= 0",
            name="ck_monitoring_rainfall_non_negative",
        ),
        sa.CheckConstraint(
            "water_level_m IS NULL OR water_level_m >= 0",
            name="ck_monitoring_water_level_non_negative",
        ),
        sa.CheckConstraint(
            "soil_moisture_pct IS NULL OR (soil_moisture_pct >= 0 AND soil_moisture_pct <= 100)",
            name="ck_monitoring_soil_moisture_range",
        ),
        sa.CheckConstraint(
            "ground_movement_mm IS NULL OR ground_movement_mm >= 0",
            name="ck_monitoring_ground_movement_non_negative",
        ),
        sa.CheckConstraint(
            "wind_speed_km_hr IS NULL OR wind_speed_km_hr >= 0",
            name="ck_monitoring_wind_speed_non_negative",
        ),
        sa.CheckConstraint(
            "atmospheric_pressure_hpa IS NULL OR atmospheric_pressure_hpa > 0",
            name="ck_monitoring_pressure_positive",
        ),
    )
    op.create_index(
        "ix_disaster_monitoring_records_id",
        "disaster_monitoring_records",
        ["id"],
        unique=False,
    )
    op.create_index(
        "ix_disaster_monitoring_records_scenario_id",
        "disaster_monitoring_records",
        ["scenario_id"],
        unique=False,
    )
    op.create_index(
        "ix_disaster_monitoring_records_village_id",
        "disaster_monitoring_records",
        ["village_id"],
        unique=False,
    )
    op.create_index(
        "ix_disaster_monitoring_records_disaster_type",
        "disaster_monitoring_records",
        ["disaster_type"],
        unique=False,
    )
    op.create_index(
        "ix_disaster_monitoring_records_severity",
        "disaster_monitoring_records",
        ["severity"],
        unique=False,
    )
    op.create_index(
        "ix_disaster_monitoring_records_observed_at",
        "disaster_monitoring_records",
        ["observed_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_disaster_monitoring_records_observed_at", table_name="disaster_monitoring_records")
    op.drop_index("ix_disaster_monitoring_records_severity", table_name="disaster_monitoring_records")
    op.drop_index("ix_disaster_monitoring_records_disaster_type", table_name="disaster_monitoring_records")
    op.drop_index("ix_disaster_monitoring_records_village_id", table_name="disaster_monitoring_records")
    op.drop_index("ix_disaster_monitoring_records_scenario_id", table_name="disaster_monitoring_records")
    op.drop_index("ix_disaster_monitoring_records_id", table_name="disaster_monitoring_records")
    op.drop_table("disaster_monitoring_records")
