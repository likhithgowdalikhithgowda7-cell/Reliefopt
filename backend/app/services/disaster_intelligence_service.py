"""India-wide Disaster Intelligence synchronization, event management, and alert integration service."""

from datetime import datetime, timezone
import math
import re
import uuid
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import desc
from fastapi import HTTPException, status

from app.core.config import settings
from app.models.village import AffectedVillage
from app.models.alert import EmergencyAlert
from app.models.disaster_intelligence import (
    DisasterEvent,
    DisasterSourceSyncStatus,
    DisasterAssistanceAssessment,
)
from app.schemas.disaster_intelligence import (
    DisasterAssistanceAssessmentCreate,
    DisasterEventResponse,
    DisasterEventStatusUpdate,
    DisasterIntelligenceSummaryResponse,
    SourceSyncStatusResponse,
    SyncAllResponse,
)
from app.services.disaster_connectors import (
    ConnectorResult,
    ParsedExternalEvent,
    NdmaSachetConnector,
    NasaEonetConnector,
    _is_within_india,
)

ELIGIBLE_ALERT_VERIFICATIONS = {
    "Official Government Warning",
    "Confirmed Disaster Impact Report",
    "Field-Verified Disaster Report",
}

VALID_EVENT_STATUSES = {"Active", "Updated", "Closed", "Cancelled"}
VALID_VERIFICATION_STATUSES = {
    "Official Government Warning",
    "Satellite or Event Detection",
    "Confirmed Disaster Impact Report",
    "Field-Verified Disaster Report",
}


def _match_village_for_event(
    event: ParsedExternalEvent, villages: List[AffectedVillage]
) -> Tuple[Optional[int], Optional[str]]:
    """Match an external disaster event reliably to an active village in the same scenario.

    Only high-confidence matches (exact whole-word village name with consistent state,
    or coordinates within ~5.5 km / 0.05 deg) link to `matched_village_id`.
    Broader proximity (0.05-0.25 deg) remains informational until field-verified.
    """
    if not villages:
        return None, "No active villages registered in active scenario"

    text_haystack = " ".join(
        filter(None, [event.locality, event.district, event.event_title])
    ).lower()

    # 1. Whole-word village name match with state consistency check
    for v in villages:
        if not v.name:
            continue
        pattern = rf"\b{re.escape(v.name.lower())}\b"
        if re.search(pattern, text_haystack):
            if event.state and v.state and event.state.lower() != v.state.lower():
                continue
            return v.id, f"High confidence: exact location name match to {v.name} ({v.district}, {v.state})"

    # 2. Coordinate proximity check when valid coordinates exist
    if _is_within_india(event.latitude, event.longitude):
        best_v: Optional[AffectedVillage] = None
        best_dist = 0.25
        for v in villages:
            if _is_within_india(v.latitude, v.longitude):
                dist = math.hypot(event.latitude - v.latitude, event.longitude - v.longitude)
                if dist <= best_dist:
                    best_dist = dist
                    best_v = v
        if best_v is not None:
            approx_km = best_dist * 111.0
            if best_dist <= 0.05:
                return (
                    best_v.id,
                    f"High confidence: close coordinate match (~{approx_km:.1f} km) to {best_v.name}",
                )
            return (
                None,
                f"Uncertain proximity (~{approx_km:.1f} km from {best_v.name}) — informational only until field-verified",
            )

    return None, "Information only: no reliable village match in active scenario"


def _sync_alert_for_event(
    db: Session, event: DisasterEvent
) -> Tuple[int, int, int]:
    """Create, update, or resolve linked EmergencyAlert for an eligible DisasterEvent."""
    ext_key = f"{event.source_name}:{event.external_source_id}"
    existing_alert = (
        db.query(EmergencyAlert)
        .filter(
            EmergencyAlert.scenario_id == event.scenario_id,
            EmergencyAlert.external_event_key == ext_key,
        )
        .order_by(desc(EmergencyAlert.id))
        .first()
    )

    # Close / cancel linked notification when source reports event closure
    if event.event_status in ("Closed", "Cancelled"):
        if existing_alert and existing_alert.status != "Resolved":
            existing_alert.status = "Resolved"
            existing_alert.last_evaluated_at = datetime.now(timezone.utc)
            return 0, 0, 1
        return 0, 0, 0

    # Never auto-generate alerts from unverified satellite detections
    if event.verification_status not in ELIGIBLE_ALERT_VERIFICATIONS:
        return 0, 0, 0

    alert_severity = event.severity if event.severity in ("Low", "Moderate", "High", "Critical") else "Moderate"
    location_parts = [p for p in [event.locality, event.district, event.state] if p]
    location_label = ", ".join(location_parts) if location_parts else event.event_title[:120]

    measurements = {
        "source_name": event.source_name,
        "external_source_id": event.external_source_id,
        "verification_status": event.verification_status,
        "event_status": event.event_status,
        "state": event.state,
        "district": event.district,
        "source_reference_url": event.source_reference_url,
    }
    rules = [f"{event.verification_status} ({event.source_name}): {event.event_title}"]

    if existing_alert:
        existing_alert.disaster_event_id = event.id
        existing_alert.village_id = event.matched_village_id
        existing_alert.location_name = location_label[:150]
        existing_alert.disaster_type = event.disaster_type
        existing_alert.severity = alert_severity
        existing_alert.triggering_measurements = measurements
        existing_alert.triggered_rules = rules
        existing_alert.source_timestamp = event.reported_at
        existing_alert.last_evaluated_at = datetime.now(timezone.utc)
        # Note: if status is Acknowledged, keep Acknowledged (acknowledgement does not end disaster)
        return 0, 1, 0

    new_alert = EmergencyAlert(
        scenario_id=event.scenario_id,
        village_id=event.matched_village_id,
        location_name=location_label[:150],
        disaster_type=event.disaster_type,
        severity=alert_severity,
        status="Active",
        is_read=False,
        is_acknowledged=False,
        data_source=event.source_name[:50],
        disaster_event_id=event.id,
        external_event_key=ext_key[:200],
        triggering_measurements=measurements,
        triggered_rules=rules,
        source_timestamp=event.reported_at,
    )
    db.add(new_alert)
    return 1, 0, 0


def _upsert_source_status(
    db: Session, result: ConnectorResult, new_count: int, now_dt: datetime
) -> DisasterSourceSyncStatus:
    row = (
        db.query(DisasterSourceSyncStatus)
        .filter(DisasterSourceSyncStatus.source_name == result.source_name)
        .first()
    )
    if not row:
        row = DisasterSourceSyncStatus(
            source_name=result.source_name,
            endpoint_url=result.endpoint_url,
            requires_credentials=result.requires_credentials,
            credentials_configured=result.credentials_configured,
            status=result.status,
            last_attempt_at=now_dt,
        )
        db.add(row)

    row.endpoint_url = result.endpoint_url
    row.requires_credentials = result.requires_credentials
    row.credentials_configured = result.credentials_configured
    row.status = result.status
    row.last_attempt_at = now_dt
    row.events_fetched_count = len(result.events)
    row.new_events_count = new_count
    row.error_message = result.error_message
    if result.status == "connected":
        row.last_success_at = now_dt
    return row


def ensure_default_source_statuses(db: Session) -> List[DisasterSourceSyncStatus]:
    """Ensure status rows exist for NDMA SACHET and NASA EONET (2 active external sources)."""
    defaults = [
        {
            "source_name": "NDMA SACHET",
            "endpoint_url": settings.NDMA_SACHET_RSS_URL,
            "requires_credentials": False,
            "credentials_configured": True,
            "status": "pending",
        },
        {
            "source_name": "NASA EONET",
            "endpoint_url": settings.NASA_EONET_API_URL,
            "requires_credentials": False,
            "credentials_configured": True,
            "status": "pending",
        },
    ]
    existing = {r.source_name: r for r in db.query(DisasterSourceSyncStatus).all()}
    changed = False
    if "IMD" in existing:
        db.delete(existing["IMD"])
        changed = True
    for d in defaults:
        if d["source_name"] not in existing:
            db.add(DisasterSourceSyncStatus(**d))
            changed = True
    if changed:
        db.commit()
    return (
        db.query(DisasterSourceSyncStatus)
        .filter(DisasterSourceSyncStatus.source_name.in_(["NDMA SACHET", "NASA EONET"]))
        .order_by(DisasterSourceSyncStatus.id)
        .all()
    )


def _fetch_connector_results(connectors: Optional[List[Any]] = None) -> List[ConnectorResult]:
    active_connectors = connectors or [
        NdmaSachetConnector(),
        NasaEonetConnector(),
    ]
    results: List[ConnectorResult] = []
    for connector in active_connectors:
        try:
            results.append(connector.fetch())
        except Exception as exc:  # Defensive isolation: one connector crash never stops others
            results.append(
                ConnectorResult(
                    source_name=getattr(connector, "source_name", "Unknown Source"),
                    endpoint_url="",
                    requires_credentials=False,
                    credentials_configured=True,
                    status="error",
                    error_message=str(exc),
                )
            )
    return results


def _persist_results_for_scenario(
    db: Session,
    scenario_id: str,
    results: List[ConnectorResult],
    now_dt: datetime,
) -> Tuple[int, int, int, int, int, int, int]:
    """Persist fetched connector results into a specific scenario with deduplication."""
    villages = (
        db.query(AffectedVillage)
        .filter(AffectedVillage.scenario_id == scenario_id, AffectedVillage.is_active == True)
        .all()
    )

    total_fetched = 0
    new_events_created = 0
    events_updated = 0
    events_closed = 0
    alerts_created = 0
    alerts_updated = 0
    alerts_resolved = 0

    for result in results:
        source_new_count = 0
        total_fetched += len(result.events)

        for parsed in result.events:
            existing_evt = (
                db.query(DisasterEvent)
                .filter(
                    DisasterEvent.scenario_id == scenario_id,
                    DisasterEvent.source_name == parsed.source_name,
                    DisasterEvent.external_source_id == parsed.external_source_id,
                )
                .first()
            )
            matched_vid, match_note = _match_village_for_event(parsed, villages)

            if existing_evt is None:
                evt = DisasterEvent(
                    scenario_id=scenario_id,
                    event_uid=f"evt_{uuid.uuid4().hex[:10]}",
                    external_source_id=parsed.external_source_id,
                    source_name=parsed.source_name,
                    source_reference_url=parsed.source_reference_url,
                    disaster_type=parsed.disaster_type,
                    event_title=parsed.event_title,
                    description=parsed.description,
                    state=parsed.state,
                    district=parsed.district,
                    locality=parsed.locality,
                    latitude=parsed.latitude,
                    longitude=parsed.longitude,
                    severity=parsed.severity,
                    event_status=parsed.event_status,
                    verification_status=parsed.verification_status,
                    geographic_confidence=parsed.geographic_confidence,
                    matched_village_id=matched_vid,
                    location_match_note=match_note,
                    reported_at=parsed.reported_at,
                    retrieved_at=now_dt,
                    last_updated_at=now_dt,
                    raw_payload=parsed.raw_payload,
                )
                db.add(evt)
                db.flush()
                new_events_created += 1
                source_new_count += 1
                target_evt = evt
            else:
                changed = (
                    existing_evt.event_title != parsed.event_title
                    or existing_evt.description != parsed.description
                    or existing_evt.severity != parsed.severity
                    or existing_evt.event_status != parsed.event_status
                    or existing_evt.latitude != parsed.latitude
                    or existing_evt.longitude != parsed.longitude
                )
                existing_evt.event_title = parsed.event_title
                existing_evt.description = parsed.description
                existing_evt.severity = parsed.severity
                existing_evt.latitude = parsed.latitude
                existing_evt.longitude = parsed.longitude
                existing_evt.geographic_confidence = parsed.geographic_confidence
                existing_evt.matched_village_id = matched_vid
                existing_evt.location_match_note = match_note
                existing_evt.raw_payload = parsed.raw_payload
                existing_evt.last_updated_at = now_dt

                if parsed.event_status in ("Closed", "Cancelled"):
                    if existing_evt.event_status not in ("Closed", "Cancelled"):
                        events_closed += 1
                    existing_evt.event_status = parsed.event_status
                elif changed:
                    existing_evt.event_status = "Updated"
                    events_updated += 1
                target_evt = existing_evt

            ac, au, ar = _sync_alert_for_event(db, target_evt)
            alerts_created += ac
            alerts_updated += au
            alerts_resolved += ar

        _upsert_source_status(db, result, source_new_count, now_dt)

    return (
        total_fetched,
        new_events_created,
        events_updated,
        events_closed,
        alerts_created,
        alerts_updated,
        alerts_resolved,
    )


def sync_all_sources(
    db: Session,
    scenario_id: str = "india_real_world",
    connectors: Optional[List[Any]] = None,
) -> SyncAllResponse:
    """Synchronize all configured external disaster feeds independently for a scenario."""
    now_dt = datetime.now(timezone.utc)
    results = _fetch_connector_results(connectors)
    (
        total_fetched,
        new_events_created,
        events_updated,
        events_closed,
        alerts_created,
        alerts_updated,
        alerts_resolved,
    ) = _persist_results_for_scenario(db, scenario_id, results, now_dt)

    db.query(DisasterSourceSyncStatus).filter(DisasterSourceSyncStatus.source_name == "IMD").delete()
    db.commit()
    statuses = (
        db.query(DisasterSourceSyncStatus)
        .filter(DisasterSourceSyncStatus.source_name.in_(["NDMA SACHET", "NASA EONET"]))
        .order_by(DisasterSourceSyncStatus.id)
        .all()
    )
    return SyncAllResponse(
        synced_at=now_dt,
        scenario_id=scenario_id,
        total_fetched=total_fetched,
        new_events_created=new_events_created,
        events_updated=events_updated,
        events_closed=events_closed,
        alerts_created=alerts_created,
        alerts_updated=alerts_updated,
        alerts_resolved=alerts_resolved,
        sources=[SourceSyncStatusResponse.model_validate(s) for s in statuses],
    )


def sync_scheduled_sources(
    db: Session,
    connectors: Optional[List[Any]] = None,
) -> List[SyncAllResponse]:
    """Fetch external feeds once and sync into configured automatic-polling scenarios (default: india_real_world)."""
    now_dt = datetime.now(timezone.utc)
    results = _fetch_connector_results(connectors)
    responses: List[SyncAllResponse] = []
    target_scenarios = settings.disaster_poll_scenario_list

    for sc_id in target_scenarios:
        (
            total_fetched,
            new_events_created,
            events_updated,
            events_closed,
            alerts_created,
            alerts_updated,
            alerts_resolved,
        ) = _persist_results_for_scenario(db, sc_id, results, now_dt)
        responses.append(
            SyncAllResponse(
                synced_at=now_dt,
                scenario_id=sc_id,
                total_fetched=total_fetched,
                new_events_created=new_events_created,
                events_updated=events_updated,
                events_closed=events_closed,
                alerts_created=alerts_created,
                alerts_updated=alerts_updated,
                alerts_resolved=alerts_resolved,
                sources=[],
            )
        )

    db.query(DisasterSourceSyncStatus).filter(DisasterSourceSyncStatus.source_name == "IMD").delete()
    db.commit()
    statuses = [
        SourceSyncStatusResponse.model_validate(s)
        for s in db.query(DisasterSourceSyncStatus)
        .filter(DisasterSourceSyncStatus.source_name.in_(["NDMA SACHET", "NASA EONET"]))
        .order_by(DisasterSourceSyncStatus.id)
        .all()
    ]
    for r in responses:
        r.sources = statuses
    return responses


def _serialize_event(evt: DisasterEvent) -> DisasterEventResponse:
    return DisasterEventResponse(
        id=evt.id,
        scenario_id=evt.scenario_id,
        event_uid=evt.event_uid,
        external_source_id=evt.external_source_id,
        source_name=evt.source_name,
        source_reference_url=evt.source_reference_url,
        disaster_type=evt.disaster_type,
        event_title=evt.event_title,
        description=evt.description,
        state=evt.state,
        district=evt.district,
        locality=evt.locality,
        latitude=evt.latitude,
        longitude=evt.longitude,
        severity=evt.severity,
        event_status=evt.event_status,
        verification_status=evt.verification_status,
        geographic_confidence=evt.geographic_confidence,
        matched_village_id=evt.matched_village_id,
        matched_village_name=evt.matched_village.name if evt.matched_village else None,
        location_match_note=evt.location_match_note,
        reported_at=evt.reported_at,
        retrieved_at=evt.retrieved_at,
        last_updated_at=evt.last_updated_at,
        assessments=evt.assessments or [],
        has_verified_assessment=len(evt.assessments or []) > 0,
    )


def list_events(
    db: Session,
    scenario_id: str = "original",
    state: Optional[str] = None,
    disaster_type: Optional[str] = None,
    severity: Optional[str] = None,
    source_name: Optional[str] = None,
    event_status: Optional[str] = None,
) -> List[DisasterEventResponse]:
    """List disaster intelligence events scoped strictly to scenario_id."""
    query = (
        db.query(DisasterEvent)
        .options(joinedload(DisasterEvent.matched_village), joinedload(DisasterEvent.assessments))
        .filter(DisasterEvent.scenario_id == scenario_id)
    )
    if state:
        query = query.filter(DisasterEvent.state == state)
    if disaster_type:
        query = query.filter(DisasterEvent.disaster_type == disaster_type)
    if severity:
        query = query.filter(DisasterEvent.severity == severity)
    if source_name:
        query = query.filter(DisasterEvent.source_name == source_name)
    if event_status:
        query = query.filter(DisasterEvent.event_status == event_status)

    rows = query.order_by(desc(DisasterEvent.reported_at), desc(DisasterEvent.id)).all()
    return [_serialize_event(r) for r in rows]


def get_event_detail(
    db: Session, event_id: int, scenario_id: str = "original"
) -> DisasterEventResponse:
    """Fetch complete disaster event details and assessments for a scenario."""
    row = (
        db.query(DisasterEvent)
        .options(joinedload(DisasterEvent.matched_village), joinedload(DisasterEvent.assessments))
        .filter(DisasterEvent.id == event_id, DisasterEvent.scenario_id == scenario_id)
        .first()
    )
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Disaster event {event_id} not found in scenario '{scenario_id}'",
        )
    return _serialize_event(row)


def submit_assistance_assessment(
    db: Session,
    event_id: int,
    payload: DisasterAssistanceAssessmentCreate,
    scenario_id: str = "original",
) -> DisasterEventResponse:
    """Record a verified official or field-reported assistance assessment without inventing quantities."""
    row = (
        db.query(DisasterEvent)
        .filter(DisasterEvent.id == event_id, DisasterEvent.scenario_id == scenario_id)
        .first()
    )
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Disaster event {event_id} not found in scenario '{scenario_id}'",
        )

    assessment = DisasterAssistanceAssessment(
        scenario_id=scenario_id,
        disaster_event_id=row.id,
        assessment_type=payload.assessment_type,
        drinking_water_needed=payload.drinking_water_needed,
        drinking_water_notes=payload.drinking_water_notes,
        food_supplies_needed=payload.food_supplies_needed,
        food_supplies_notes=payload.food_supplies_notes,
        medical_kits_needed=payload.medical_kits_needed,
        medical_kits_notes=payload.medical_kits_notes,
        shelter_materials_needed=payload.shelter_materials_needed,
        shelter_materials_notes=payload.shelter_materials_notes,
        rescue_evacuation_needed=payload.rescue_evacuation_needed,
        rescue_evacuation_notes=payload.rescue_evacuation_notes,
        other_assistance_needed=payload.other_assistance_needed,
        other_assistance_notes=payload.other_assistance_notes,
        assessor_name=payload.assessor_name,
        source_reference=payload.source_reference,
    )
    db.add(assessment)
    db.commit()
    return get_event_detail(db, event_id=row.id, scenario_id=scenario_id)


def update_event_status(
    db: Session,
    event_id: int,
    payload: DisasterEventStatusUpdate,
    scenario_id: str = "original",
) -> DisasterEventResponse:
    """Update event status or verification classification and sync linked EmergencyAlert."""
    row = (
        db.query(DisasterEvent)
        .filter(DisasterEvent.id == event_id, DisasterEvent.scenario_id == scenario_id)
        .first()
    )
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Disaster event {event_id} not found in scenario '{scenario_id}'",
        )

    if payload.event_status:
        if payload.event_status not in VALID_EVENT_STATUSES:
            raise HTTPException(status_code=400, detail="Invalid event_status")
        row.event_status = payload.event_status
    if payload.verification_status:
        if payload.verification_status not in VALID_VERIFICATION_STATUSES:
            raise HTTPException(status_code=400, detail="Invalid verification_status")
        row.verification_status = payload.verification_status

    row.last_updated_at = datetime.now(timezone.utc)
    _sync_alert_for_event(db, row)
    db.commit()
    return get_event_detail(db, event_id=row.id, scenario_id=scenario_id)


def get_intelligence_summary(
    db: Session, scenario_id: str = "original"
) -> DisasterIntelligenceSummaryResponse:
    """Compute summary KPIs and source health status for India Disaster Intelligence."""
    statuses = ensure_default_source_statuses(db)
    events = (
        db.query(DisasterEvent)
        .filter(DisasterEvent.scenario_id == scenario_id)
        .all()
    )

    active_official = sum(
        1
        for e in events
        if e.verification_status == "Official Government Warning"
        and e.event_status in ("Active", "Updated")
    )
    newly_detected = sum(
        1
        for e in events
        if e.verification_status == "Satellite or Event Detection"
        and e.event_status in ("Active", "Updated")
    )
    confirmed_impact = sum(
        1
        for e in events
        if e.verification_status in ("Confirmed Disaster Impact Report", "Field-Verified Disaster Report")
    )
    connected_count = sum(1 for s in statuses if s.status == "connected")
    success_times = [s.last_success_at for s in statuses if s.last_success_at is not None]
    last_success = max(success_times) if success_times else None

    return DisasterIntelligenceSummaryResponse(
        total_events=len(events),
        active_official_warnings=active_official,
        newly_detected_events=newly_detected,
        confirmed_impact_reports=confirmed_impact,
        connected_sources_count=connected_count,
        total_sources_count=len(statuses),
        last_successful_sync=last_success,
        polling_interval_seconds=settings.DISASTER_POLL_INTERVAL_SECONDS,
        sources=[SourceSyncStatusResponse.model_validate(s) for s in statuses],
    )
