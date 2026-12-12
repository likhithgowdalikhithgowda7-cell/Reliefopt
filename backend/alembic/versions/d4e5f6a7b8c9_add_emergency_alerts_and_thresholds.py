"""Add emergency_alerts and alert_thresholds tables.

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5f6a7b8
Create Date: 2026-11-30 21:15:00.000000
"""

from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d4e5f6a7b8c9"
down_revision: Union[str, None] = "c3d4e5f6a7b8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "alert_thresholds",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("disaster_type", sa.String(length=30), nullable=False),
        sa.Column("parameter_name", sa.String(length=60), nullable=False),
        sa.Column("parameter_label", sa.String(length=100), nullable=False),
        sa.Column("unit", sa.String(length=30), nullable=False),
        sa.Column(
            "comparison_operator",
            sa.String(length=5),
            nullable=False,
            server_default=">=",
        ),
        sa.Column("low_threshold", sa.Float(), nullable=False),
        sa.Column("moderate_threshold", sa.Float(), nullable=False),
        sa.Column("high_threshold", sa.Float(), nullable=False),
        sa.Column("critical_threshold", sa.Float(), nullable=False),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("disaster_type", "parameter_name", name="uq_threshold_type_param"),
        sa.CheckConstraint(
            "disaster_type IN ('Flood', 'Landslide', 'Cyclone')",
            name="ck_threshold_disaster_type",
        ),
        sa.CheckConstraint(
            "comparison_operator IN ('>=', '<=')",
            name="ck_threshold_operator",
        ),
    )
    op.create_index("ix_alert_thresholds_id", "alert_thresholds", ["id"], unique=False)
    op.create_index("ix_alert_thresholds_disaster_type", "alert_thresholds", ["disaster_type"], unique=False)

    op.create_table(
        "emergency_alerts",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column(
            "scenario_id",
            sa.String(length=64),
            nullable=False,
            server_default="original",
        ),
        sa.Column("village_id", sa.Integer(), nullable=True),
        sa.Column("location_name", sa.String(length=150), nullable=False),
        sa.Column("disaster_type", sa.String(length=30), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False),
        sa.Column(
            "status",
            sa.String(length=20),
            nullable=False,
            server_default="Active",
        ),
        sa.Column(
            "is_read",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "is_acknowledged",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("data_source", sa.String(length=50), nullable=False, server_default="open_meteo"),
        sa.Column("triggering_measurements", sa.JSON(), nullable=False),
        sa.Column("triggered_rules", sa.JSON(), nullable=False),
        sa.Column("source_timestamp", sa.DateTime(timezone=True), nullable=True),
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
        sa.Column(
            "last_evaluated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["village_id"], ["affected_villages.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "disaster_type IN ('Flood', 'Landslide', 'Cyclone')",
            name="ck_alert_disaster_type",
        ),
        sa.CheckConstraint(
            "severity IN ('Low', 'Moderate', 'High', 'Critical')",
            name="ck_alert_severity",
        ),
        sa.CheckConstraint(
            "status IN ('Active', 'Acknowledged', 'Resolved')",
            name="ck_alert_status",
        ),
    )
    op.create_index("ix_emergency_alerts_id", "emergency_alerts", ["id"], unique=False)
    op.create_index("ix_emergency_alerts_scenario_id", "emergency_alerts", ["scenario_id"], unique=False)
    op.create_index("ix_emergency_alerts_village_id", "emergency_alerts", ["village_id"], unique=False)
    op.create_index("ix_emergency_alerts_disaster_type", "emergency_alerts", ["disaster_type"], unique=False)
    op.create_index("ix_emergency_alerts_severity", "emergency_alerts", ["severity"], unique=False)
    op.create_index("ix_emergency_alerts_status", "emergency_alerts", ["status"], unique=False)
    op.create_index("ix_emergency_alerts_is_read", "emergency_alerts", ["is_read"], unique=False)
    op.create_index("ix_emergency_alerts_created_at", "emergency_alerts", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_emergency_alerts_created_at", table_name="emergency_alerts")
    op.drop_index("ix_emergency_alerts_is_read", table_name="emergency_alerts")
    op.drop_index("ix_emergency_alerts_status", table_name="emergency_alerts")
    op.drop_index("ix_emergency_alerts_severity", table_name="emergency_alerts")
    op.drop_index("ix_emergency_alerts_disaster_type", table_name="emergency_alerts")
    op.drop_index("ix_emergency_alerts_village_id", table_name="emergency_alerts")
    op.drop_index("ix_emergency_alerts_scenario_id", table_name="emergency_alerts")
    op.drop_index("ix_emergency_alerts_id", table_name="emergency_alerts")
    op.drop_table("emergency_alerts")

    op.drop_index("ix_alert_thresholds_disaster_type", table_name="alert_thresholds")
    op.drop_index("ix_alert_thresholds_id", table_name="alert_thresholds")
    op.drop_table("alert_thresholds")
