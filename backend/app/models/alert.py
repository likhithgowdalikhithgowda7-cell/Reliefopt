"""Emergency Alert and Configurable Threshold SQLAlchemy ORM models."""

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
    CheckConstraint,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import relationship
from app.database.session import Base


class AlertThreshold(Base):
    """Configurable risk threshold rules per disaster type and parameter."""

    __tablename__ = "alert_thresholds"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    disaster_type = Column(String(30), nullable=False, index=True)  # Flood, Landslide, Cyclone
    parameter_name = Column(String(60), nullable=False)
    parameter_label = Column(String(100), nullable=False)
    unit = Column(String(30), nullable=False)
    comparison_operator = Column(String(5), nullable=False, default=">=")  # '>=' or '<='

    low_threshold = Column(Float, nullable=False)
    moderate_threshold = Column(Float, nullable=False)
    high_threshold = Column(Float, nullable=False)
    critical_threshold = Column(Float, nullable=False)

    is_active = Column(Boolean, nullable=False, default=True, server_default="true")
    description = Column(Text, nullable=True)

    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    __table_args__ = (
        UniqueConstraint("disaster_type", "parameter_name", name="uq_threshold_type_param"),
        CheckConstraint(
            "disaster_type IN ('Flood', 'Landslide', 'Cyclone')",
            name="ck_threshold_disaster_type",
        ),
        CheckConstraint(
            "comparison_operator IN ('>=', '<=')",
            name="ck_threshold_operator",
        ),
    )


class EmergencyAlert(Base):
    """Scenario-isolated, system-generated emergency risk alert."""

    __tablename__ = "emergency_alerts"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    scenario_id = Column(
        String(64), nullable=False, default="original", server_default="original", index=True
    )
    village_id = Column(
        Integer,
        ForeignKey("affected_villages.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    location_name = Column(String(150), nullable=False)
    disaster_type = Column(String(30), nullable=False, index=True)  # Flood, Landslide, Cyclone
    severity = Column(String(20), nullable=False, index=True)  # Low, Moderate, High, Critical
    status = Column(String(20), nullable=False, default="Active", server_default="Active", index=True)

    is_read = Column(Boolean, nullable=False, default=False, server_default="false", index=True)
    is_acknowledged = Column(Boolean, nullable=False, default=False, server_default="false")
    acknowledged_at = Column(DateTime(timezone=True), nullable=True)

    data_source = Column(String(50), nullable=False, default="open_meteo")
    disaster_event_id = Column(
        Integer,
        ForeignKey("disaster_events.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    external_event_key = Column(String(200), nullable=True, index=True)
    triggering_measurements = Column(JSON, nullable=False, default=dict)
    triggered_rules = Column(JSON, nullable=False, default=list)
    source_timestamp = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    last_evaluated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    village = relationship("AffectedVillage")

    __table_args__ = (
        CheckConstraint(
            "disaster_type IN ('Flood', 'Flash Flood', 'Landslide', 'Cyclone', 'Heavy Rainfall', 'Earthquake', 'Heatwave', 'Other')",
            name="ck_alert_disaster_type",
        ),
        CheckConstraint(
            "severity IN ('Low', 'Moderate', 'High', 'Critical')",
            name="ck_alert_severity",
        ),
        CheckConstraint(
            "status IN ('Active', 'Acknowledged', 'Resolved')",
            name="ck_alert_status",
        ),
    )
