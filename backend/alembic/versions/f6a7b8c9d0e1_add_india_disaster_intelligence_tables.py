"""Add India-wide Disaster Intelligence, sync status, assistance assessment tables and alert links.

Revision ID: f6a7b8c9d0e1
Revises: e5f6a7b8c9d0
Create Date: 2026-12-11 19:45:00.000000
"""

from alembic import op
import sqlalchemy as sa

revision = "f6a7b8c9d0e1"
down_revision = "e5f6a7b8c9d0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "disaster_events",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("scenario_id", sa.String(length=64), server_default="original", nullable=False),
        sa.Column("event_uid", sa.String(length=80), nullable=False),
        sa.Column("external_source_id", sa.String(length=200), nullable=False),
        sa.Column("source_name", sa.String(length=80), nullable=False),
        sa.Column("source_reference_url", sa.String(length=500), nullable=True),
        sa.Column("disaster_type", sa.String(length=50), nullable=False),
        sa.Column("event_title", sa.String(length=300), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("state", sa.String(length=100), nullable=True),
        sa.Column("district", sa.String(length=100), nullable=True),
        sa.Column("locality", sa.String(length=150), nullable=True),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column("severity", sa.String(length=20), nullable=True),
        sa.Column("event_status", sa.String(length=30), server_default="Active", nullable=False),
        sa.Column(
            "verification_status",
            sa.String(length=60),
            server_default="Satellite or Event Detection",
            nullable=False,
        ),
        sa.Column(
            "geographic_confidence",
            sa.String(length=40),
            server_default="Unverified / Missing",
            nullable=False,
        ),
        sa.Column("matched_village_id", sa.Integer(), nullable=True),
        sa.Column("location_match_note", sa.String(length=255), nullable=True),
        sa.Column("reported_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "retrieved_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "last_updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("raw_payload", sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(["matched_village_id"], ["affected_villages.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "scenario_id",
            "source_name",
            "external_source_id",
            name="uq_disaster_event_scenario_source_ext",
        ),
    )
    op.create_index("ix_disaster_events_id", "disaster_events", ["id"])
    op.create_index("ix_disaster_events_scenario_id", "disaster_events", ["scenario_id"])
    op.create_index("ix_disaster_events_event_uid", "disaster_events", ["event_uid"], unique=True)
    op.create_index("ix_disaster_events_external_source_id", "disaster_events", ["external_source_id"])
    op.create_index("ix_disaster_events_source_name", "disaster_events", ["source_name"])
    op.create_index("ix_disaster_events_disaster_type", "disaster_events", ["disaster_type"])
    op.create_index("ix_disaster_events_state", "disaster_events", ["state"])
    op.create_index("ix_disaster_events_severity", "disaster_events", ["severity"])
    op.create_index("ix_disaster_events_event_status", "disaster_events", ["event_status"])
    op.create_index("ix_disaster_events_verification_status", "disaster_events", ["verification_status"])
    op.create_index("ix_disaster_events_matched_village_id", "disaster_events", ["matched_village_id"])
    op.create_index("ix_disaster_events_reported_at", "disaster_events", ["reported_at"])

    op.create_table(
        "disaster_source_sync_status",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("source_name", sa.String(length=80), nullable=False),
        sa.Column("endpoint_url", sa.String(length=500), nullable=False),
        sa.Column("requires_credentials", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("credentials_configured", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("status", sa.String(length=40), server_default="pending", nullable=False),
        sa.Column(
            "last_attempt_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("events_fetched_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("new_events_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_name"),
    )
    op.create_index("ix_disaster_source_sync_status_id", "disaster_source_sync_status", ["id"])
    op.create_index("ix_disaster_source_sync_status_source_name", "disaster_source_sync_status", ["source_name"])

    op.create_table(
        "disaster_assistance_assessments",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("scenario_id", sa.String(length=64), server_default="original", nullable=False),
        sa.Column("disaster_event_id", sa.Integer(), nullable=False),
        sa.Column("assessment_type", sa.String(length=40), server_default="Field-Reported", nullable=False),
        sa.Column("drinking_water_needed", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("drinking_water_notes", sa.Text(), nullable=True),
        sa.Column("food_supplies_needed", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("food_supplies_notes", sa.Text(), nullable=True),
        sa.Column("medical_kits_needed", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("medical_kits_notes", sa.Text(), nullable=True),
        sa.Column("shelter_materials_needed", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("shelter_materials_notes", sa.Text(), nullable=True),
        sa.Column("rescue_evacuation_needed", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("rescue_evacuation_notes", sa.Text(), nullable=True),
        sa.Column("other_assistance_needed", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("other_assistance_notes", sa.Text(), nullable=True),
        sa.Column("assessor_name", sa.String(length=120), nullable=True),
        sa.Column("source_reference", sa.String(length=255), nullable=True),
        sa.Column(
            "assessed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["disaster_event_id"], ["disaster_events.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_disaster_assistance_assessments_id", "disaster_assistance_assessments", ["id"])
    op.create_index("ix_disaster_assistance_assessments_scenario_id", "disaster_assistance_assessments", ["scenario_id"])
    op.create_index("ix_disaster_assistance_assessments_disaster_event_id", "disaster_assistance_assessments", ["disaster_event_id"])

    op.add_column("emergency_alerts", sa.Column("disaster_event_id", sa.Integer(), nullable=True))
    op.add_column("emergency_alerts", sa.Column("external_event_key", sa.String(length=200), nullable=True))
    op.create_index("ix_emergency_alerts_disaster_event_id", "emergency_alerts", ["disaster_event_id"])
    op.create_index("ix_emergency_alerts_external_event_key", "emergency_alerts", ["external_event_key"])
    op.create_foreign_key(
        "fk_emergency_alerts_disaster_event_id",
        "emergency_alerts",
        "disaster_events",
        ["disaster_event_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.drop_constraint("ck_alert_disaster_type", "emergency_alerts", type_="check")
    op.create_check_constraint(
        "ck_alert_disaster_type",
        "emergency_alerts",
        "disaster_type IN ('Flood', 'Flash Flood', 'Landslide', 'Cyclone', 'Heavy Rainfall', 'Earthquake', 'Heatwave', 'Other')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_alert_disaster_type", "emergency_alerts", type_="check")
    op.create_check_constraint(
        "ck_alert_disaster_type",
        "emergency_alerts",
        "disaster_type IN ('Flood', 'Landslide', 'Cyclone')",
    )
    op.drop_constraint("fk_emergency_alerts_disaster_event_id", "emergency_alerts", type_="foreignkey")
    op.drop_index("ix_emergency_alerts_external_event_key", table_name="emergency_alerts")
    op.drop_index("ix_emergency_alerts_disaster_event_id", table_name="emergency_alerts")
    op.drop_column("emergency_alerts", "external_event_key")
    op.drop_column("emergency_alerts", "disaster_event_id")

    op.drop_table("disaster_assistance_assessments")
    op.drop_table("disaster_source_sync_status")
    op.drop_table("disaster_events")
