"""API router for Disaster Monitoring Parameters."""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.core.dependencies import get_scenario_id
from app.schemas.disaster_monitoring import (
    DisasterMonitoringCreate,
    DisasterMonitoringUpdate,
    DisasterMonitoringResponse,
    LiveWeatherResponse,
)
from app.services import disaster_monitoring_service, external_weather_service

router = APIRouter(prefix="/disaster-monitoring", tags=["Disaster Monitoring"])


def _to_response(record) -> DisasterMonitoringResponse:
    """Format ORM record with denormalized village fields."""
    return DisasterMonitoringResponse(
        id=record.id,
        scenario_id=record.scenario_id,
        disaster_type=record.disaster_type,
        village_id=record.village_id,
        location_name=record.location_name,
        village_name=record.village.name if record.village else None,
        village_district=record.village.district if record.village else None,
        severity=record.severity,
        people_affected=record.people_affected,
        observed_at=record.observed_at,
        rainfall_intensity_mm_hr=record.rainfall_intensity_mm_hr,
        water_level_m=record.water_level_m,
        water_level_change_m_hr=record.water_level_change_m_hr,
        soil_moisture_pct=record.soil_moisture_pct,
        ground_movement_mm=record.ground_movement_mm,
        wind_speed_km_hr=record.wind_speed_km_hr,
        atmospheric_pressure_hpa=record.atmospheric_pressure_hpa,
        data_source=record.data_source,
        source_timestamp=record.source_timestamp,
        retrieved_at=record.retrieved_at,
        is_forecast=bool(record.is_forecast),
        external_source_id=record.external_source_id,
        raw_payload=record.raw_payload,
        notes=record.notes,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


@router.get("", response_model=List[DisasterMonitoringResponse])
def list_monitoring_records(
    disaster_type: Optional[str] = Query(None, description="Filter by Flood, Landslide, or Cyclone"),
    severity: Optional[str] = Query(None, description="Filter by Low, Moderate, High, or Critical"),
    village_id: Optional[int] = Query(None, description="Filter by affected village ID"),
    scenario_id: str = Depends(get_scenario_id),
    db: Session = Depends(get_db),
):
    """List disaster monitoring observations for the active scenario."""
    records = disaster_monitoring_service.list_monitoring_records(
        db,
        scenario_id=scenario_id,
        disaster_type=disaster_type,
        severity=severity,
        village_id=village_id,
    )
    return [_to_response(r) for r in records]


@router.post("", response_model=DisasterMonitoringResponse, status_code=status.HTTP_201_CREATED)
def create_monitoring_record(
    data: DisasterMonitoringCreate,
    scenario_id: str = Depends(get_scenario_id),
    db: Session = Depends(get_db),
):
    """Record a new disaster monitoring observation."""
    record = disaster_monitoring_service.create_monitoring_record(
        db, data, scenario_id=scenario_id
    )
    return _to_response(record)


@router.get("/live-weather", response_model=LiveWeatherResponse)
def fetch_live_weather(
    village_id: int = Query(..., gt=0, description="Affected village ID to fetch coordinates from"),
    scenario_id: str = Depends(get_scenario_id),
    db: Session = Depends(get_db),
):
    """Fetch live external weather & disaster status for a village via FastAPI."""
    return external_weather_service.fetch_live_weather_for_village(
        db, village_id=village_id, scenario_id=scenario_id
    )


@router.get("/{record_id}", response_model=DisasterMonitoringResponse)
def get_monitoring_record(
    record_id: int,
    db: Session = Depends(get_db),
):
    """Retrieve a single disaster monitoring observation by ID."""
    record = disaster_monitoring_service.get_monitoring_record(db, record_id)
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Disaster monitoring record with ID {record_id} not found.",
        )
    return _to_response(record)


@router.put("/{record_id}", response_model=DisasterMonitoringResponse)
def update_monitoring_record(
    record_id: int,
    data: DisasterMonitoringUpdate,
    db: Session = Depends(get_db),
):
    """Update an existing disaster monitoring observation."""
    record = disaster_monitoring_service.get_monitoring_record(db, record_id)
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Disaster monitoring record with ID {record_id} not found.",
        )
    updated = disaster_monitoring_service.update_monitoring_record(db, record, data)
    return _to_response(updated)


@router.delete("/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_monitoring_record(
    record_id: int,
    db: Session = Depends(get_db),
):
    """Delete a disaster monitoring observation."""
    record = disaster_monitoring_service.get_monitoring_record(db, record_id)
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Disaster monitoring record with ID {record_id} not found.",
        )
    disaster_monitoring_service.delete_monitoring_record(db, record)
    return None
