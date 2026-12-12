"""Disaster Monitoring Parameters service handling CRUD and scenario isolation."""

from typing import List, Optional
from sqlalchemy.orm import Session, joinedload
from fastapi import HTTPException, status

from app.models.disaster_monitoring import DisasterMonitoringRecord
from app.models.village import AffectedVillage
from app.schemas.disaster_monitoring import (
    DisasterMonitoringCreate,
    DisasterMonitoringUpdate,
)


def _clear_irrelevant_fields(payload: dict, disaster_type: str) -> dict:
    """Keep only measurements relevant to the selected disaster_type."""
    if disaster_type == "Flood":
        payload["soil_moisture_pct"] = None
        payload["ground_movement_mm"] = None
        payload["wind_speed_km_hr"] = None
        payload["atmospheric_pressure_hpa"] = None
    elif disaster_type == "Landslide":
        payload["water_level_m"] = None
        payload["water_level_change_m_hr"] = None
        payload["wind_speed_km_hr"] = None
        payload["atmospheric_pressure_hpa"] = None
    elif disaster_type == "Cyclone":
        payload["water_level_m"] = None
        payload["water_level_change_m_hr"] = None
        payload["soil_moisture_pct"] = None
        payload["ground_movement_mm"] = None
    return payload


def list_monitoring_records(
    db: Session,
    scenario_id: str = "original",
    disaster_type: Optional[str] = None,
    severity: Optional[str] = None,
    village_id: Optional[int] = None,
) -> List[DisasterMonitoringRecord]:
    """List disaster monitoring records for a scenario with optional filters."""
    query = (
        db.query(DisasterMonitoringRecord)
        .options(joinedload(DisasterMonitoringRecord.village))
        .filter(DisasterMonitoringRecord.scenario_id == scenario_id)
    )
    if disaster_type:
        query = query.filter(
            DisasterMonitoringRecord.disaster_type == disaster_type.strip().capitalize()
        )
    if severity:
        query = query.filter(
            DisasterMonitoringRecord.severity == severity.strip().capitalize()
        )
    if village_id is not None:
        query = query.filter(DisasterMonitoringRecord.village_id == village_id)

    return query.order_by(
        DisasterMonitoringRecord.observed_at.desc(),
        DisasterMonitoringRecord.id.desc(),
    ).all()


def get_monitoring_record(
    db: Session, record_id: int
) -> Optional[DisasterMonitoringRecord]:
    """Retrieve a single disaster monitoring record by ID."""
    return (
        db.query(DisasterMonitoringRecord)
        .options(joinedload(DisasterMonitoringRecord.village))
        .filter(DisasterMonitoringRecord.id == record_id)
        .first()
    )


def create_monitoring_record(
    db: Session,
    data: DisasterMonitoringCreate,
    scenario_id: str = "original",
) -> DisasterMonitoringRecord:
    """Create a new scenario-scoped disaster monitoring record."""
    resolved_location = data.location_name.strip() if data.location_name else None

    if data.village_id is not None:
        village = (
            db.query(AffectedVillage)
            .filter(AffectedVillage.id == data.village_id)
            .first()
        )
        if not village:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Affected village with ID {data.village_id} not found.",
            )
        if village.scenario_id != scenario_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Selected village does not belong to the active scenario.",
            )
        if not resolved_location:
            resolved_location = f"{village.name} ({village.district})"

    fields = _clear_irrelevant_fields(
        {
            "rainfall_intensity_mm_hr": data.rainfall_intensity_mm_hr,
            "water_level_m": data.water_level_m,
            "water_level_change_m_hr": data.water_level_change_m_hr,
            "soil_moisture_pct": data.soil_moisture_pct,
            "ground_movement_mm": data.ground_movement_mm,
            "wind_speed_km_hr": data.wind_speed_km_hr,
            "atmospheric_pressure_hpa": data.atmospheric_pressure_hpa,
        },
        data.disaster_type,
    )

    record = DisasterMonitoringRecord(
        scenario_id=scenario_id,
        village_id=data.village_id,
        location_name=resolved_location,
        disaster_type=data.disaster_type,
        severity=data.severity,
        people_affected=data.people_affected,
        observed_at=data.observed_at,
        data_source=(data.data_source or "manual").strip(),
        source_timestamp=data.source_timestamp,
        retrieved_at=data.retrieved_at,
        is_forecast=bool(data.is_forecast),
        external_source_id=data.external_source_id,
        raw_payload=data.raw_payload,
        notes=data.notes.strip() if data.notes else None,
        **fields,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    saved = get_monitoring_record(db, record.id)

    if saved and not saved.is_forecast:
        from app.services.alert_service import evaluate_measurements_and_generate_alerts

        loc = (
            f"{saved.village.name} ({saved.village.district})"
            if saved.village
            else (saved.location_name or "Unspecified")
        )
        evaluate_measurements_and_generate_alerts(
            db,
            scenario_id=saved.scenario_id,
            village_id=saved.village_id,
            location_name=loc,
            measurements={
                "rainfall_intensity_mm_hr": saved.rainfall_intensity_mm_hr,
                "water_level_m": saved.water_level_m,
                "soil_moisture_pct": saved.soil_moisture_pct,
                "ground_movement_mm": saved.ground_movement_mm,
                "wind_speed_km_hr": saved.wind_speed_km_hr,
                "atmospheric_pressure_hpa": saved.atmospheric_pressure_hpa,
            },
            data_source=saved.data_source or "manual",
            source_timestamp=saved.observed_at,
            disaster_types=[saved.disaster_type],
        )

    return saved


def update_monitoring_record(
    db: Session,
    record: DisasterMonitoringRecord,
    data: DisasterMonitoringUpdate,
) -> DisasterMonitoringRecord:
    """Update an existing disaster monitoring record."""
    update_data = data.model_dump(exclude_unset=True)

    if "village_id" in update_data and update_data["village_id"] is not None:
        village = (
            db.query(AffectedVillage)
            .filter(AffectedVillage.id == update_data["village_id"])
            .first()
        )
        if not village:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Affected village with ID {update_data['village_id']} not found.",
            )
        if village.scenario_id != record.scenario_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Selected village does not belong to this record's scenario.",
            )
        if not update_data.get("location_name"):
            update_data["location_name"] = f"{village.name} ({village.district})"

    for field, value in update_data.items():
        if isinstance(value, str):
            value = value.strip()
        setattr(record, field, value)

    # Ensure fields not applicable to the resulting disaster_type are cleared
    cleaned = _clear_irrelevant_fields(
        {
            "rainfall_intensity_mm_hr": record.rainfall_intensity_mm_hr,
            "water_level_m": record.water_level_m,
            "water_level_change_m_hr": record.water_level_change_m_hr,
            "soil_moisture_pct": record.soil_moisture_pct,
            "ground_movement_mm": record.ground_movement_mm,
            "wind_speed_km_hr": record.wind_speed_km_hr,
            "atmospheric_pressure_hpa": record.atmospheric_pressure_hpa,
        },
        record.disaster_type,
    )
    for k, v in cleaned.items():
        setattr(record, k, v)

    db.commit()
    db.refresh(record)
    saved = get_monitoring_record(db, record.id)

    if saved and not saved.is_forecast:
        from app.services.alert_service import evaluate_measurements_and_generate_alerts

        loc = (
            f"{saved.village.name} ({saved.village.district})"
            if saved.village
            else (saved.location_name or "Unspecified")
        )
        evaluate_measurements_and_generate_alerts(
            db,
            scenario_id=saved.scenario_id,
            village_id=saved.village_id,
            location_name=loc,
            measurements={
                "rainfall_intensity_mm_hr": saved.rainfall_intensity_mm_hr,
                "water_level_m": saved.water_level_m,
                "soil_moisture_pct": saved.soil_moisture_pct,
                "ground_movement_mm": saved.ground_movement_mm,
                "wind_speed_km_hr": saved.wind_speed_km_hr,
                "atmospheric_pressure_hpa": saved.atmospheric_pressure_hpa,
            },
            data_source=saved.data_source or "manual",
            source_timestamp=saved.observed_at,
            disaster_types=[saved.disaster_type],
        )

    return saved


def delete_monitoring_record(db: Session, record: DisasterMonitoringRecord) -> None:
    """Delete a disaster monitoring record."""
    db.delete(record)
    db.commit()
