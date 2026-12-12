"""Pydantic schemas for Emergency Alerts and Configurable Thresholds."""

from datetime import datetime
from typing import Optional, Dict, Any, List
from pydantic import BaseModel, ConfigDict, Field, model_validator


class AlertThresholdResponse(BaseModel):
    """Configurable threshold rule response."""

    id: int
    disaster_type: str
    parameter_name: str
    parameter_label: str
    unit: str
    comparison_operator: str
    low_threshold: float
    moderate_threshold: float
    high_threshold: float
    critical_threshold: float
    is_active: bool
    description: Optional[str] = None
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AlertThresholdUpdate(BaseModel):
    """Schema for updating configurable alert thresholds."""

    low_threshold: Optional[float] = None
    moderate_threshold: Optional[float] = None
    high_threshold: Optional[float] = None
    critical_threshold: Optional[float] = None
    is_active: Optional[bool] = None
    description: Optional[str] = Field(None, max_length=500)


class EmergencyAlertResponse(BaseModel):
    """Response schema for a system-generated emergency risk alert."""

    id: int
    scenario_id: str
    village_id: Optional[int] = None
    village_name: Optional[str] = None
    village_district: Optional[str] = None
    location_name: str
    disaster_type: str
    severity: str
    status: str
    is_read: bool
    is_acknowledged: bool
    acknowledged_at: Optional[datetime] = None
    data_source: str
    triggering_measurements: Dict[str, Any] = Field(default_factory=dict)
    triggered_rules: List[str] = Field(default_factory=list)
    source_timestamp: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    last_evaluated_at: datetime
    system_notice: str = (
        "System-Generated Risk Alert (Configurable Demonstration Threshold). "
        "Not an official IMD or government warning."
    )

    model_config = ConfigDict(from_attributes=True)


class AlertSummaryResponse(BaseModel):
    """Summary counts for the in-app notification badge and Emergency Alerts page."""

    scenario_id: str
    unread_count: int
    active_count: int
    acknowledged_count: int
    critical_active_count: int
