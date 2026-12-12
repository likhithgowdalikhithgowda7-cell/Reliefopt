"""API router for India-wide Disaster Intelligence & Automatic Notification System."""

from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.dependencies import get_scenario_id
from app.database.session import get_db
from app.schemas.disaster_intelligence import (
    DisasterAssistanceAssessmentCreate,
    DisasterEventResponse,
    DisasterEventStatusUpdate,
    DisasterIntelligenceSummaryResponse,
    SyncAllResponse,
)
from app.services import disaster_intelligence_service

router = APIRouter(prefix="/disaster-intelligence", tags=["India Disaster Intelligence"])


@router.get("/summary", response_model=DisasterIntelligenceSummaryResponse)
def get_intelligence_summary(
    scenario_id: str = Depends(get_scenario_id),
    db: Session = Depends(get_db),
):
    """Return summary KPIs and external source sync statuses for the active scenario."""
    return disaster_intelligence_service.get_intelligence_summary(db, scenario_id=scenario_id)


@router.get("/events", response_model=List[DisasterEventResponse])
def list_disaster_events(
    state: Optional[str] = Query(None),
    disaster_type: Optional[str] = Query(None),
    severity: Optional[str] = Query(None),
    source_name: Optional[str] = Query(None),
    event_status: Optional[str] = Query(None),
    scenario_id: str = Depends(get_scenario_id),
    db: Session = Depends(get_db),
):
    """List reported disaster intelligence events for the active scenario."""
    return disaster_intelligence_service.list_events(
        db,
        scenario_id=scenario_id,
        state=state,
        disaster_type=disaster_type,
        severity=severity,
        source_name=source_name,
        event_status=event_status,
    )


@router.get("/events/{event_id}", response_model=DisasterEventResponse)
def get_disaster_event(
    event_id: int,
    scenario_id: str = Depends(get_scenario_id),
    db: Session = Depends(get_db),
):
    """Get full details and verified assistance assessments for a disaster event."""
    return disaster_intelligence_service.get_event_detail(
        db, event_id=event_id, scenario_id=scenario_id
    )


@router.post("/sync", response_model=SyncAllResponse)
def sync_disaster_sources(
    scenario_id: str = Depends(get_scenario_id),
    db: Session = Depends(get_db),
):
    """Manually trigger synchronization across NDMA SACHET and NASA EONET."""
    return disaster_intelligence_service.sync_all_sources(db, scenario_id=scenario_id)


@router.post("/events/{event_id}/assessments", response_model=DisasterEventResponse)
def create_assistance_assessment(
    event_id: int,
    payload: DisasterAssistanceAssessmentCreate,
    scenario_id: str = Depends(get_scenario_id),
    db: Session = Depends(get_db),
):
    """Record a verified official or field-reported assistance requirement assessment."""
    return disaster_intelligence_service.submit_assistance_assessment(
        db, event_id=event_id, payload=payload, scenario_id=scenario_id
    )


@router.put("/events/{event_id}/status", response_model=DisasterEventResponse)
def update_disaster_event_status(
    event_id: int,
    payload: DisasterEventStatusUpdate,
    scenario_id: str = Depends(get_scenario_id),
    db: Session = Depends(get_db),
):
    """Update event status or verification classification and synchronize linked alerts."""
    return disaster_intelligence_service.update_event_status(
        db, event_id=event_id, payload=payload, scenario_id=scenario_id
    )
