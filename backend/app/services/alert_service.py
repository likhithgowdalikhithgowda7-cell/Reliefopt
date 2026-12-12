"""Emergency Alert & Configurable Threshold evaluation service.

Evaluates available meteorological and field measurements against configurable
demonstration thresholds, prevents duplicate active alerts for continuing events,
and updates severity when conditions escalate or change.
"""

import math
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func
from fastapi import HTTPException, status

from app.models.alert import AlertThreshold, EmergencyAlert
from app.schemas.alert import (
    AlertThresholdUpdate,
    AlertSummaryResponse,
)

SEVERITY_RANK = {"Low": 1, "Moderate": 2, "High": 3, "Critical": 4}

# Initial configurable demonstration thresholds (explicitly NOT official IMD/government thresholds)
DEFAULT_THRESHOLDS: List[Dict[str, Any]] = [
    # Flood
    {
        "disaster_type": "Flood",
        "parameter_name": "rainfall_intensity_mm_hr",
        "parameter_label": "Rainfall Intensity",
        "unit": "mm/hour",
        "comparison_operator": ">=",
        "low_threshold": 5.0,
        "moderate_threshold": 15.0,
        "high_threshold": 35.0,
        "critical_threshold": 65.0,
        "description": "Configurable demonstration threshold for rainfall intensity.",
    },
    {
        "disaster_type": "Flood",
        "parameter_name": "precipitation_mm",
        "parameter_label": "Current Precipitation",
        "unit": "mm",
        "comparison_operator": ">=",
        "low_threshold": 5.0,
        "moderate_threshold": 15.0,
        "high_threshold": 35.0,
        "critical_threshold": 65.0,
        "description": "Configurable demonstration threshold for current precipitation.",
    },
    {
        "disaster_type": "Flood",
        "parameter_name": "water_level_m",
        "parameter_label": "River / Gauge Water Level",
        "unit": "metres",
        "comparison_operator": ">=",
        "low_threshold": 2.0,
        "moderate_threshold": 3.5,
        "high_threshold": 5.0,
        "critical_threshold": 6.5,
        "description": "Configurable demonstration threshold when manual water level is recorded.",
    },
    # Landslide
    {
        "disaster_type": "Landslide",
        "parameter_name": "rainfall_intensity_mm_hr",
        "parameter_label": "Rainfall Intensity",
        "unit": "mm/hour",
        "comparison_operator": ">=",
        "low_threshold": 10.0,
        "moderate_threshold": 25.0,
        "high_threshold": 45.0,
        "critical_threshold": 70.0,
        "description": "Configurable demonstration threshold for landslide rainfall trigger.",
    },
    {
        "disaster_type": "Landslide",
        "parameter_name": "soil_moisture_pct",
        "parameter_label": "Soil Moisture",
        "unit": "%",
        "comparison_operator": ">=",
        "low_threshold": 50.0,
        "moderate_threshold": 65.0,
        "high_threshold": 80.0,
        "critical_threshold": 90.0,
        "description": "Configurable demonstration threshold for topsoil saturation.",
    },
    {
        "disaster_type": "Landslide",
        "parameter_name": "ground_movement_mm",
        "parameter_label": "Ground Movement",
        "unit": "mm",
        "comparison_operator": ">=",
        "low_threshold": 2.0,
        "moderate_threshold": 5.0,
        "high_threshold": 15.0,
        "critical_threshold": 30.0,
        "description": "Configurable demonstration threshold when manual ground movement is recorded.",
    },
    # Cyclone
    {
        "disaster_type": "Cyclone",
        "parameter_name": "wind_speed_km_hr",
        "parameter_label": "Wind Speed",
        "unit": "km/hour",
        "comparison_operator": ">=",
        "low_threshold": 40.0,
        "moderate_threshold": 62.0,
        "high_threshold": 89.0,
        "critical_threshold": 118.0,
        "description": "Configurable demonstration threshold for sustained wind speed.",
    },
    {
        "disaster_type": "Cyclone",
        "parameter_name": "atmospheric_pressure_hpa",
        "parameter_label": "Atmospheric Pressure",
        "unit": "hPa",
        "comparison_operator": "<=",
        "low_threshold": 1004.0,
        "moderate_threshold": 996.0,
        "high_threshold": 984.0,
        "critical_threshold": 968.0,
        "description": "Configurable demonstration threshold for low atmospheric pressure (<=).",
    },
]


def ensure_default_thresholds(db: Session) -> List[AlertThreshold]:
    """Seed initial configurable demonstration thresholds if the table is empty."""
    existing_count = db.query(func.count(AlertThreshold.id)).scalar() or 0
    if existing_count == 0:
        for item in DEFAULT_THRESHOLDS:
            db.add(AlertThreshold(**item))
        db.commit()
    return (
        db.query(AlertThreshold)
        .order_by(AlertThreshold.disaster_type.asc(), AlertThreshold.id.asc())
        .all()
    )


def list_thresholds(db: Session) -> List[AlertThreshold]:
    """List all configurable alert thresholds (seeding defaults if empty)."""
    return ensure_default_thresholds(db)


def update_threshold(
    db: Session, threshold_id: int, data: AlertThresholdUpdate
) -> AlertThreshold:
    """Update configurable threshold levels with ordering validation."""
    ensure_default_thresholds(db)
    threshold = db.query(AlertThreshold).filter(AlertThreshold.id == threshold_id).first()
    if not threshold:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Alert threshold #{threshold_id} not found.",
        )

    low = data.low_threshold if data.low_threshold is not None else threshold.low_threshold
    mod = data.moderate_threshold if data.moderate_threshold is not None else threshold.moderate_threshold
    high = data.high_threshold if data.high_threshold is not None else threshold.high_threshold
    crit = data.critical_threshold if data.critical_threshold is not None else threshold.critical_threshold

    if threshold.comparison_operator == ">=":
        if not (low <= mod <= high <= crit):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="For '>=' rules, thresholds must satisfy: Low <= Moderate <= High <= Critical.",
            )
    else:
        if not (low >= mod >= high >= crit):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="For '<=' rules (pressure), thresholds must satisfy: Low >= Moderate >= High >= Critical.",
            )

    threshold.low_threshold = low
    threshold.moderate_threshold = mod
    threshold.high_threshold = high
    threshold.critical_threshold = crit
    if data.is_active is not None:
        threshold.is_active = data.is_active
    if data.description is not None:
        threshold.description = data.description.strip() or None

    db.commit()
    db.refresh(threshold)
    return threshold


def _evaluate_parameter(value: float, rule: AlertThreshold) -> Optional[str]:
    """Evaluate a single non-null numeric measurement against a threshold rule."""
    if value is None or isinstance(value, bool) or math.isnan(value) or math.isinf(value):
        return None

    if rule.comparison_operator == ">=":
        if value >= rule.critical_threshold:
            return "Critical"
        if value >= rule.high_threshold:
            return "High"
        if value >= rule.moderate_threshold:
            return "Moderate"
        if value >= rule.low_threshold:
            return "Low"
    elif rule.comparison_operator == "<=":
        if value <= rule.critical_threshold:
            return "Critical"
        if value <= rule.high_threshold:
            return "High"
        if value <= rule.moderate_threshold:
            return "Moderate"
        if value <= rule.low_threshold:
            return "Low"
    return None


def _get_threshold_value_for_severity(rule: AlertThreshold, severity: str) -> float:
    return {
        "Low": rule.low_threshold,
        "Moderate": rule.moderate_threshold,
        "High": rule.high_threshold,
        "Critical": rule.critical_threshold,
    }[severity]


def evaluate_measurements_and_generate_alerts(
    db: Session,
    scenario_id: str,
    village_id: Optional[int],
    location_name: str,
    measurements: Dict[str, Optional[float]],
    data_source: str,
    source_timestamp: Optional[datetime] = None,
    disaster_types: Optional[List[str]] = None,
) -> List[EmergencyAlert]:
    """Evaluate available measurements and create/update alerts without duplicating active events."""
    thresholds = ensure_default_thresholds(db)
    target_types = disaster_types or ["Flood", "Landslide", "Cyclone"]
    now_utc = datetime.now(timezone.utc)
    affected_alerts: List[EmergencyAlert] = []

    for d_type in target_types:
        rules = [t for t in thresholds if t.disaster_type == d_type and t.is_active]
        highest_sev: Optional[str] = None
        triggered_rules: List[str] = []
        used_measurements: Dict[str, Any] = {}

        for rule in rules:
            raw_val = measurements.get(rule.parameter_name)
            if raw_val is None or isinstance(raw_val, bool):
                continue
            try:
                val = float(raw_val)
            except (TypeError, ValueError):
                continue
            if math.isnan(val) or math.isinf(val):
                continue

            # Ignore impossible negative measurements (except pressure must be > 0)
            if rule.parameter_name == "atmospheric_pressure_hpa" and val <= 0:
                continue
            if val < 0:
                continue

            sev = _evaluate_parameter(val, rule)
            if sev:
                used_measurements[rule.parameter_label] = f"{val} {rule.unit}"
                thresh_val = _get_threshold_value_for_severity(rule, sev)
                triggered_rules.append(
                    f"{rule.parameter_label}: {val} {rule.unit} {rule.comparison_operator} {sev} threshold ({thresh_val} {rule.unit})"
                )
                if highest_sev is None or SEVERITY_RANK[sev] > SEVERITY_RANK[highest_sev]:
                    highest_sev = sev

        if not highest_sev:
            continue

        # Check for an existing Active alert for the same scenario + location + disaster_type
        active_query = db.query(EmergencyAlert).filter(
            EmergencyAlert.scenario_id == scenario_id,
            EmergencyAlert.disaster_type == d_type,
            EmergencyAlert.status == "Active",
        )
        if village_id is not None:
            active_query = active_query.filter(EmergencyAlert.village_id == village_id)
        else:
            active_query = active_query.filter(
                EmergencyAlert.village_id.is_(None),
                EmergencyAlert.location_name == location_name,
            )

        existing_active = active_query.first()
        if existing_active:
            severity_changed = existing_active.severity != highest_sev
            existing_active.severity = highest_sev
            existing_active.triggering_measurements = used_measurements
            existing_active.triggered_rules = triggered_rules
            existing_active.data_source = data_source
            existing_active.source_timestamp = source_timestamp
            existing_active.last_evaluated_at = now_utc
            if severity_changed:
                existing_active.is_read = False
            db.flush()
            affected_alerts.append(existing_active)
        else:
            new_alert = EmergencyAlert(
                scenario_id=scenario_id,
                village_id=village_id,
                location_name=location_name,
                disaster_type=d_type,
                severity=highest_sev,
                status="Active",
                is_read=False,
                is_acknowledged=False,
                data_source=data_source,
                triggering_measurements=used_measurements,
                triggered_rules=triggered_rules,
                source_timestamp=source_timestamp,
                last_evaluated_at=now_utc,
            )
            db.add(new_alert)
            db.flush()
            affected_alerts.append(new_alert)

    if affected_alerts:
        db.commit()
        for a in affected_alerts:
            db.refresh(a)

    return affected_alerts


def list_alerts(
    db: Session,
    scenario_id: str = "original",
    status_filter: Optional[str] = None,
    severity: Optional[str] = None,
    disaster_type: Optional[str] = None,
    unread_only: bool = False,
) -> List[EmergencyAlert]:
    """List alerts for the active scenario."""
    query = (
        db.query(EmergencyAlert)
        .options(joinedload(EmergencyAlert.village))
        .filter(EmergencyAlert.scenario_id == scenario_id)
    )
    if status_filter:
        query = query.filter(EmergencyAlert.status == status_filter.strip().capitalize())
    if severity:
        query = query.filter(EmergencyAlert.severity == severity.strip().capitalize())
    if disaster_type:
        query = query.filter(EmergencyAlert.disaster_type == disaster_type.strip().capitalize())
    if unread_only:
        query = query.filter(EmergencyAlert.is_read == False)

    return query.order_by(EmergencyAlert.created_at.desc(), EmergencyAlert.id.desc()).all()


def get_alert_summary(db: Session, scenario_id: str = "original") -> AlertSummaryResponse:
    """Compute unread, active, and acknowledged alert counts for a scenario."""
    unread_count = (
        db.query(func.count(EmergencyAlert.id))
        .filter(EmergencyAlert.scenario_id == scenario_id, EmergencyAlert.is_read == False)
        .scalar()
        or 0
    )
    active_count = (
        db.query(func.count(EmergencyAlert.id))
        .filter(EmergencyAlert.scenario_id == scenario_id, EmergencyAlert.status == "Active")
        .scalar()
        or 0
    )
    acknowledged_count = (
        db.query(func.count(EmergencyAlert.id))
        .filter(EmergencyAlert.scenario_id == scenario_id, EmergencyAlert.status == "Acknowledged")
        .scalar()
        or 0
    )
    critical_active_count = (
        db.query(func.count(EmergencyAlert.id))
        .filter(
            EmergencyAlert.scenario_id == scenario_id,
            EmergencyAlert.status == "Active",
            EmergencyAlert.severity == "Critical",
        )
        .scalar()
        or 0
    )
    return AlertSummaryResponse(
        scenario_id=scenario_id,
        unread_count=unread_count,
        active_count=active_count,
        acknowledged_count=acknowledged_count,
        critical_active_count=critical_active_count,
    )


def mark_alert_read(db: Session, alert_id: int) -> EmergencyAlert:
    """Mark a single alert as read."""
    alert = (
        db.query(EmergencyAlert)
        .options(joinedload(EmergencyAlert.village))
        .filter(EmergencyAlert.id == alert_id)
        .first()
    )
    if not alert:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Alert #{alert_id} not found.")
    alert.is_read = True
    db.commit()
    db.refresh(alert)
    return alert


def mark_all_alerts_read(db: Session, scenario_id: str = "original") -> int:
    """Mark all unread alerts in the active scenario as read."""
    updated = (
        db.query(EmergencyAlert)
        .filter(EmergencyAlert.scenario_id == scenario_id, EmergencyAlert.is_read == False)
        .update({"is_read": True}, synchronize_session=False)
    )
    db.commit()
    return updated


def acknowledge_alert(db: Session, alert_id: int) -> EmergencyAlert:
    """Acknowledge an alert (keeps it in alert history and marks it read)."""
    alert = (
        db.query(EmergencyAlert)
        .options(joinedload(EmergencyAlert.village))
        .filter(EmergencyAlert.id == alert_id)
        .first()
    )
    if not alert:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Alert #{alert_id} not found.")
    alert.status = "Acknowledged"
    alert.is_acknowledged = True
    alert.is_read = True
    alert.acknowledged_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(alert)
    return alert
