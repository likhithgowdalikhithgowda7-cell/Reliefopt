"""SQLAlchemy ORM models for India-wide Disaster Intelligence & Assistance Assessment."""

from sqlalchemy import (
    Column,
    Integer,
    Float,
    String,
    Boolean,
    ForeignKey,
    DateTime,
    JSON,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import relationship
from app.database.session import Base


class DisasterEvent(Base):
    """Centralized, scenario-isolated disaster intelligence event."""

    __tablename__ = "disaster_events"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    scenario_id = Column(
        String(64), nullable=False, default="original", server_default="original", index=True
    )
    event_uid = Column(String(80), nullable=False, unique=True, index=True)
    external_source_id = Column(String(200), nullable=False, index=True)
    source_name = Column(String(80), nullable=False, index=True)
    source_reference_url = Column(String(500), nullable=True)

    disaster_type = Column(String(50), nullable=False, index=True)
    event_title = Column(String(300), nullable=False)
    description = Column(Text, nullable=True)

    state = Column(String(100), nullable=True, index=True)
    district = Column(String(100), nullable=True)
    locality = Column(String(150), nullable=True)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)

    severity = Column(String(20), nullable=True, index=True)
    event_status = Column(
        String(30), nullable=False, default="Active", server_default="Active", index=True
    )
    verification_status = Column(
        String(60),
        nullable=False,
        default="Satellite or Event Detection",
        server_default="Satellite or Event Detection",
        index=True,
    )
    geographic_confidence = Column(
        String(40),
        nullable=False,
        default="Unverified / Missing",
        server_default="Unverified / Missing",
    )

    matched_village_id = Column(
        Integer,
        ForeignKey("affected_villages.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    location_match_note = Column(String(255), nullable=True)

    reported_at = Column(DateTime(timezone=True), nullable=True, index=True)
    retrieved_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    last_updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    raw_payload = Column(JSON, nullable=True)

    matched_village = relationship("AffectedVillage")
    assessments = relationship(
        "DisasterAssistanceAssessment",
        back_populates="disaster_event",
        cascade="all, delete-orphan",
        order_by="desc(DisasterAssistanceAssessment.assessed_at)",
    )

    __table_args__ = (
        UniqueConstraint(
            "scenario_id",
            "source_name",
            "external_source_id",
            name="uq_disaster_event_scenario_source_ext",
        ),
    )


class DisasterSourceSyncStatus(Base):
    """Tracks synchronization health, errors, and timestamps for external disaster feeds."""

    __tablename__ = "disaster_source_sync_status"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    source_name = Column(String(80), nullable=False, unique=True, index=True)
    endpoint_url = Column(String(500), nullable=False)
    requires_credentials = Column(Boolean, nullable=False, default=False, server_default="false")
    credentials_configured = Column(Boolean, nullable=False, default=True, server_default="true")
    status = Column(String(40), nullable=False, default="pending", server_default="pending")

    last_attempt_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    last_success_at = Column(DateTime(timezone=True), nullable=True)
    events_fetched_count = Column(Integer, nullable=False, default=0, server_default="0")
    new_events_count = Column(Integer, nullable=False, default=0, server_default="0")
    error_message = Column(Text, nullable=True)


class DisasterAssistanceAssessment(Base):
    """Verified official or field-reported relief assistance assessment for a disaster event."""

    __tablename__ = "disaster_assistance_assessments"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    scenario_id = Column(
        String(64), nullable=False, default="original", server_default="original", index=True
    )
    disaster_event_id = Column(
        Integer,
        ForeignKey("disaster_events.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    assessment_type = Column(
        String(40), nullable=False, default="Field-Reported", server_default="Field-Reported"
    )

    drinking_water_needed = Column(Boolean, nullable=False, default=False, server_default="false")
    drinking_water_notes = Column(Text, nullable=True)

    food_supplies_needed = Column(Boolean, nullable=False, default=False, server_default="false")
    food_supplies_notes = Column(Text, nullable=True)

    medical_kits_needed = Column(Boolean, nullable=False, default=False, server_default="false")
    medical_kits_notes = Column(Text, nullable=True)

    shelter_materials_needed = Column(Boolean, nullable=False, default=False, server_default="false")
    shelter_materials_notes = Column(Text, nullable=True)

    rescue_evacuation_needed = Column(Boolean, nullable=False, default=False, server_default="false")
    rescue_evacuation_notes = Column(Text, nullable=True)

    other_assistance_needed = Column(Boolean, nullable=False, default=False, server_default="false")
    other_assistance_notes = Column(Text, nullable=True)

    assessor_name = Column(String(120), nullable=True)
    source_reference = Column(String(255), nullable=True)
    assessed_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    disaster_event = relationship("DisasterEvent", back_populates="assessments")
