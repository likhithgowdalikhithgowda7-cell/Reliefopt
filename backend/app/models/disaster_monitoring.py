"""Disaster Monitoring Parameters SQLAlchemy ORM model."""

from sqlalchemy import (
    Column,
    Integer,
    Float,
    String,
    Text,
    Boolean,
    ForeignKey,
    DateTime,
    JSON,
    CheckConstraint,
    func,
)
from sqlalchemy.orm import relationship
from app.database.session import Base


class DisasterMonitoringRecord(Base):
    """Scenario-isolated disaster monitoring observation record.

    Supports manual field entry for Flood, Landslide, and Cyclone parameters,
    with extensible metadata columns for future weather/satellite/government feeds.
    """

    __tablename__ = "disaster_monitoring_records"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    scenario_id = Column(
        String(64), nullable=False, default="original", server_default="original", index=True
    )

    # Common parameters
    village_id = Column(
        Integer,
        ForeignKey("affected_villages.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    location_name = Column(String(150), nullable=True)
    disaster_type = Column(String(30), nullable=False, index=True)  # Flood, Landslide, Cyclone
    severity = Column(String(20), nullable=False, index=True)  # Low, Moderate, High, Critical
    people_affected = Column(Integer, nullable=False, default=0)
    observed_at = Column(DateTime(timezone=True), nullable=False, index=True)

    # Flood, Landslide & Cyclone shared parameter
    rainfall_intensity_mm_hr = Column(Float, nullable=True)

    # Flood-specific parameters
    water_level_m = Column(Float, nullable=True)
    water_level_change_m_hr = Column(Float, nullable=True)

    # Landslide-specific parameters
    soil_moisture_pct = Column(Float, nullable=True)
    ground_movement_mm = Column(Float, nullable=True)

    # Cyclone-specific parameters
    wind_speed_km_hr = Column(Float, nullable=True)
    atmospheric_pressure_hpa = Column(Float, nullable=True)

    # Future external source compatibility (manual by default)
    data_source = Column(
        String(50), nullable=False, default="manual", server_default="manual"
    )
    source_timestamp = Column(DateTime(timezone=True), nullable=True)
    retrieved_at = Column(DateTime(timezone=True), nullable=True)
    is_forecast = Column(Boolean, nullable=False, default=False, server_default="false")
    external_source_id = Column(String(120), nullable=True)
    raw_payload = Column(JSON, nullable=True)
    notes = Column(Text, nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # Relationships
    village = relationship("AffectedVillage")

    __table_args__ = (
        CheckConstraint(
            "disaster_type IN ('Flood', 'Landslide', 'Cyclone')",
            name="ck_monitoring_disaster_type",
        ),
        CheckConstraint(
            "severity IN ('Low', 'Moderate', 'High', 'Critical')",
            name="ck_monitoring_severity",
        ),
        CheckConstraint("people_affected >= 0", name="ck_monitoring_people_affected"),
        CheckConstraint(
            "rainfall_intensity_mm_hr IS NULL OR rainfall_intensity_mm_hr >= 0",
            name="ck_monitoring_rainfall_non_negative",
        ),
        CheckConstraint(
            "water_level_m IS NULL OR water_level_m >= 0",
            name="ck_monitoring_water_level_non_negative",
        ),
        CheckConstraint(
            "soil_moisture_pct IS NULL OR (soil_moisture_pct >= 0 AND soil_moisture_pct <= 100)",
            name="ck_monitoring_soil_moisture_range",
        ),
        CheckConstraint(
            "ground_movement_mm IS NULL OR ground_movement_mm >= 0",
            name="ck_monitoring_ground_movement_non_negative",
        ),
        CheckConstraint(
            "wind_speed_km_hr IS NULL OR wind_speed_km_hr >= 0",
            name="ck_monitoring_wind_speed_non_negative",
        ),
        CheckConstraint(
            "atmospheric_pressure_hpa IS NULL OR atmospheric_pressure_hpa > 0",
            name="ck_monitoring_pressure_positive",
        ),
    )

    def __repr__(self) -> str:
        return (
            f"<DisasterMonitoringRecord id={self.id} scenario='{self.scenario_id}' "
            f"type='{self.disaster_type}' severity='{self.severity}'>"
        )
