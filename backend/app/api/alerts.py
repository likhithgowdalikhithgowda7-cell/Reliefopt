"""API router for Emergency Alerts and Configurable Thresholds."""

from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.core.dependencies import get_scenario_id
from app.schemas.alert import (
    AlertThresholdResponse,
    AlertThresholdUpdate,
    EmergencyAlertResponse,
    AlertSummaryResponse,
)
from app.services import alert_service

router = APIRouter(prefix="/alerts", tags=["Emergency Alerts"])


def _to_alert_response(a) -> EmergencyAlertResponse:
    return EmergencyAlertResponse(
        id=a.id,
        scenario_id=a.scenario_id,
        village_id=a.village_id,
        village_name=a.village.name if a.village else None,
        village_district=a.village.district if a.village else None,
        location_name=a.location_name,
        disaster_type=a.disaster_type,
        severity=a.severity,
        status=a.status,
        is_read=a.is_read,
        is_acknowledged=a.is_acknowledged,
        acknowledged_at=a.acknowledged_at,
        data_source=a.data_source,
        triggering_measurements=a.triggering_measurements or {},
        triggered_rules=a.triggered_rules or [],
        source_timestamp=a.source_timestamp,
        created_at=a.created_at,
        updated_at=a.updated_at,
        last_evaluated_at=a.last_evaluated_at,
    )


@router.get("", response_model=List[EmergencyAlertResponse])
def list_alerts(
    status: Optional[str] = Query(None, description="Filter by Active, Acknowledged, or Resolved"),
    severity: Optional[str] = Query(None, description="Filter by Low, Moderate, High, or Critical"),
    disaster_type: Optional[str] = Query(None, description="Filter by Flood, Landslide, or Cyclone"),
    unread_only: bool = Query(False, description="Only return unread alerts"),
    scenario_id: str = Depends(get_scenario_id),
    db: Session = Depends(get_db),
):
    """List system-generated risk alerts for the active scenario."""
    alerts = alert_service.list_alerts(
        db,
        scenario_id=scenario_id,
        status_filter=status,
        severity=severity,
        disaster_type=disaster_type,
        unread_only=unread_only,
    )
    return [_to_alert_response(a) for a in alerts]


@router.get("/summary", response_model=AlertSummaryResponse)
def get_alerts_summary(
    scenario_id: str = Depends(get_scenario_id),
    db: Session = Depends(get_db),
):
    """Get unread, active, and acknowledged alert counts for the active scenario."""
    return alert_service.get_alert_summary(db, scenario_id=scenario_id)


@router.post("/read-all", response_model=dict)
def mark_all_read(
    scenario_id: str = Depends(get_scenario_id),
    db: Session = Depends(get_db),
):
    """Mark all unread alerts in the active scenario as read."""
    count = alert_service.mark_all_alerts_read(db, scenario_id=scenario_id)
    return {"marked_read": count}


@router.get("/thresholds", response_model=List[AlertThresholdResponse])
def list_thresholds(db: Session = Depends(get_db)):
    """List configurable demonstration alert thresholds."""
    return alert_service.list_thresholds(db)


@router.put("/thresholds/{threshold_id}", response_model=AlertThresholdResponse)
def update_threshold(
    threshold_id: int,
    data: AlertThresholdUpdate,
    db: Session = Depends(get_db),
):
    """Update configurable alert threshold values."""
    return alert_service.update_threshold(db, threshold_id, data)


@router.post("/{alert_id}/read", response_model=EmergencyAlertResponse)
def mark_read(alert_id: int, db: Session = Depends(get_db)):
    """Mark a specific alert as read."""
    return _to_alert_response(alert_service.mark_alert_read(db, alert_id))


@router.post("/{alert_id}/acknowledge", response_model=EmergencyAlertResponse)
def acknowledge_alert(alert_id: int, db: Session = Depends(get_db)):
    """Acknowledge an alert while retaining it in alert history."""
    return _to_alert_response(alert_service.acknowledge_alert(db, alert_id))
