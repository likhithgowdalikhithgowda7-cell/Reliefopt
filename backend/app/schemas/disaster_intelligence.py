"""Pydantic schemas for India-wide Disaster Intelligence & Assistance Assessment."""

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class DisasterAssistanceAssessmentCreate(BaseModel):
    """Payload to submit an official or field-reported assistance requirement assessment."""

    assessment_type: str = Field(
        "Field-Reported",
        description="Officially Reported or Field-Reported",
    )
    drinking_water_needed: bool = False
    drinking_water_notes: Optional[str] = None
    food_supplies_needed: bool = False
    food_supplies_notes: Optional[str] = None
    medical_kits_needed: bool = False
    medical_kits_notes: Optional[str] = None
    shelter_materials_needed: bool = False
    shelter_materials_notes: Optional[str] = None
    rescue_evacuation_needed: bool = False
    rescue_evacuation_notes: Optional[str] = None
    other_assistance_needed: bool = False
    other_assistance_notes: Optional[str] = None
    assessor_name: str = Field(..., min_length=2, max_length=120)
    source_reference: Optional[str] = Field(None, max_length=255)


class DisasterAssistanceAssessmentResponse(BaseModel):
    """Serialized assistance requirement assessment."""

    id: int
    scenario_id: str
    disaster_event_id: int
    assessment_type: str
    drinking_water_needed: bool
    drinking_water_notes: Optional[str]
    food_supplies_needed: bool
    food_supplies_notes: Optional[str]
    medical_kits_needed: bool
    medical_kits_notes: Optional[str]
    shelter_materials_needed: bool
    shelter_materials_notes: Optional[str]
    rescue_evacuation_needed: bool
    rescue_evacuation_notes: Optional[str]
    other_assistance_needed: bool
    other_assistance_notes: Optional[str]
    assessor_name: Optional[str]
    source_reference: Optional[str]
    assessed_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DisasterEventResponse(BaseModel):
    """Centralized disaster intelligence event response."""

    id: int
    scenario_id: str
    event_uid: str
    external_source_id: str
    source_name: str
    source_reference_url: Optional[str]
    disaster_type: str
    event_title: str
    description: Optional[str]
    state: Optional[str]
    district: Optional[str]
    locality: Optional[str]
    latitude: Optional[float]
    longitude: Optional[float]
    severity: Optional[str]
    event_status: str
    verification_status: str
    geographic_confidence: str
    matched_village_id: Optional[int]
    matched_village_name: Optional[str] = None
    location_match_note: Optional[str]
    reported_at: Optional[datetime]
    retrieved_at: datetime
    last_updated_at: datetime
    assessments: List[DisasterAssistanceAssessmentResponse] = Field(default_factory=list)
    has_verified_assessment: bool = False

    model_config = ConfigDict(from_attributes=True)


class DisasterEventStatusUpdate(BaseModel):
    """Update event status or verification classification."""

    event_status: Optional[str] = None  # Active, Updated, Closed, Cancelled
    verification_status: Optional[str] = None


class SourceSyncStatusResponse(BaseModel):
    """External disaster source health and sync status."""

    source_name: str
    endpoint_url: str
    requires_credentials: bool
    credentials_configured: bool
    status: str  # connected, unavailable, unconfigured, error, pending
    last_attempt_at: Optional[datetime]
    last_success_at: Optional[datetime]
    events_fetched_count: int
    new_events_count: int
    error_message: Optional[str]

    model_config = ConfigDict(from_attributes=True)


class DisasterIntelligenceSummaryResponse(BaseModel):
    """Summary KPIs and source statuses for India Disaster Intelligence page."""

    total_events: int
    active_official_warnings: int
    newly_detected_events: int
    confirmed_impact_reports: int
    connected_sources_count: int
    total_sources_count: int
    last_successful_sync: Optional[datetime]
    polling_interval_seconds: int
    sources: List[SourceSyncStatusResponse] = Field(default_factory=list)


class SyncAllResponse(BaseModel):
    """Result returned by manual or scheduled synchronization."""

    synced_at: datetime
    scenario_id: str
    total_fetched: int
    new_events_created: int
    events_updated: int
    events_closed: int
    alerts_created: int
    alerts_updated: int
    alerts_resolved: int
    sources: List[SourceSyncStatusResponse] = Field(default_factory=list)
