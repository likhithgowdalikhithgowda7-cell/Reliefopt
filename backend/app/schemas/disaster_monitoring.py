"""Pydantic schemas for Disaster Monitoring Parameters."""

from datetime import datetime
from typing import Optional, Dict, Any, List
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ALLOWED_DISASTER_TYPES = ("Flood", "Landslide", "Cyclone")
ALLOWED_SEVERITY_LEVELS = ("Low", "Moderate", "High", "Critical")


class DisasterMonitoringBase(BaseModel):
    """Base schema for disaster monitoring parameters."""

    disaster_type: str = Field(..., description="Disaster type: Flood, Landslide, or Cyclone")
    village_id: Optional[int] = Field(None, gt=0, description="Associated affected village ID")
    location_name: Optional[str] = Field(
        None, max_length=150, description="Location or village name label"
    )
    severity: str = Field(..., description="Severity: Low, Moderate, High, or Critical")
    people_affected: int = Field(0, ge=0, description="Number of people affected (>= 0)")
    observed_at: datetime = Field(..., description="Date and time of observation")

    # Shared parameter across Flood, Landslide, Cyclone
    rainfall_intensity_mm_hr: Optional[float] = Field(
        None, ge=0.0, description="Rainfall intensity in mm/hour"
    )

    # Flood parameters
    water_level_m: Optional[float] = Field(None, ge=0.0, description="Water level in metres")
    water_level_change_m_hr: Optional[float] = Field(
        None, description="Water level change in metres/hour"
    )

    # Landslide parameters
    soil_moisture_pct: Optional[float] = Field(
        None, ge=0.0, le=100.0, description="Soil moisture percentage (0-100%)"
    )
    ground_movement_mm: Optional[float] = Field(
        None, ge=0.0, description="Ground movement in mm"
    )

    # Cyclone parameters
    wind_speed_km_hr: Optional[float] = Field(
        None, ge=0.0, description="Wind speed in km/hour"
    )
    atmospheric_pressure_hpa: Optional[float] = Field(
        None, gt=0.0, le=1100.0, description="Atmospheric pressure in hPa"
    )

    # Future external source compatibility
    data_source: str = Field(
        "manual", max_length=50, description="Origin of record (manual, open_meteo, imd, weather_api, satellite, gov)"
    )
    source_timestamp: Optional[datetime] = Field(
        None, description="Timestamp reported by the external data source"
    )
    retrieved_at: Optional[datetime] = Field(
        None, description="UTC timestamp when ReliefOpt retrieved the external data"
    )
    is_forecast: bool = Field(
        False, description="Distinguishes forecast values from actual/current observations"
    )
    external_source_id: Optional[str] = Field(None, max_length=120)
    raw_payload: Optional[Dict[str, Any]] = None
    notes: Optional[str] = Field(None, max_length=1000)

    @field_validator("disaster_type")
    @classmethod
    def validate_disaster_type(cls, value: str) -> str:
        cleaned = value.strip().capitalize()
        if cleaned not in ALLOWED_DISASTER_TYPES:
            raise ValueError(
                f"Disaster type '{value}' is invalid. Allowed: {', '.join(ALLOWED_DISASTER_TYPES)}"
            )
        return cleaned

    @field_validator("severity")
    @classmethod
    def validate_severity(cls, value: str) -> str:
        cleaned = value.strip().capitalize()
        if cleaned not in ALLOWED_SEVERITY_LEVELS:
            raise ValueError(
                f"Severity '{value}' is invalid. Allowed: {', '.join(ALLOWED_SEVERITY_LEVELS)}"
            )
        return cleaned

    @model_validator(mode="after")
    def validate_location_provided(self):
        has_location = self.village_id is not None or (
            self.location_name is not None and self.location_name.strip() != ""
        )
        if not has_location:
            raise ValueError("Either an affected village or a location name must be provided.")
        return self


class DisasterMonitoringCreate(DisasterMonitoringBase):
    """Schema for creating a disaster monitoring observation."""
    pass


class DisasterMonitoringUpdate(BaseModel):
    """Schema for updating an existing disaster monitoring observation."""

    disaster_type: Optional[str] = None
    village_id: Optional[int] = Field(None, gt=0)
    location_name: Optional[str] = Field(None, max_length=150)
    severity: Optional[str] = None
    people_affected: Optional[int] = Field(None, ge=0)
    observed_at: Optional[datetime] = None

    rainfall_intensity_mm_hr: Optional[float] = Field(None, ge=0.0)
    water_level_m: Optional[float] = Field(None, ge=0.0)
    water_level_change_m_hr: Optional[float] = None
    soil_moisture_pct: Optional[float] = Field(None, ge=0.0, le=100.0)
    ground_movement_mm: Optional[float] = Field(None, ge=0.0)
    wind_speed_km_hr: Optional[float] = Field(None, ge=0.0)
    atmospheric_pressure_hpa: Optional[float] = Field(None, gt=0.0, le=1100.0)

    data_source: Optional[str] = Field(None, max_length=50)
    source_timestamp: Optional[datetime] = None
    retrieved_at: Optional[datetime] = None
    is_forecast: Optional[bool] = None
    external_source_id: Optional[str] = Field(None, max_length=120)
    raw_payload: Optional[Dict[str, Any]] = None
    notes: Optional[str] = Field(None, max_length=1000)

    @field_validator("disaster_type")
    @classmethod
    def validate_disaster_type(cls, value: Optional[str]) -> Optional[str]:
        if value is not None:
            cleaned = value.strip().capitalize()
            if cleaned not in ALLOWED_DISASTER_TYPES:
                raise ValueError(
                    f"Disaster type '{value}' is invalid. Allowed: {', '.join(ALLOWED_DISASTER_TYPES)}"
                )
            return cleaned
        return value

    @field_validator("severity")
    @classmethod
    def validate_severity(cls, value: Optional[str]) -> Optional[str]:
        if value is not None:
            cleaned = value.strip().capitalize()
            if cleaned not in ALLOWED_SEVERITY_LEVELS:
                raise ValueError(
                    f"Severity '{value}' is invalid. Allowed: {', '.join(ALLOWED_SEVERITY_LEVELS)}"
                )
            return cleaned
        return value


class DisasterMonitoringResponse(BaseModel):
    """Response schema for a disaster monitoring observation."""

    id: int
    scenario_id: str
    disaster_type: str
    village_id: Optional[int] = None
    location_name: Optional[str] = None
    village_name: Optional[str] = None
    village_district: Optional[str] = None
    severity: str
    people_affected: int
    observed_at: datetime

    rainfall_intensity_mm_hr: Optional[float] = None
    water_level_m: Optional[float] = None
    water_level_change_m_hr: Optional[float] = None
    soil_moisture_pct: Optional[float] = None
    ground_movement_mm: Optional[float] = None
    wind_speed_km_hr: Optional[float] = None
    atmospheric_pressure_hpa: Optional[float] = None

    data_source: str
    source_timestamp: Optional[datetime] = None
    retrieved_at: Optional[datetime] = None
    is_forecast: bool = False
    external_source_id: Optional[str] = None
    raw_payload: Optional[Dict[str, Any]] = None
    notes: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ExternalCurrentWeather(BaseModel):
    """Current weather snapshot from an external API (null if unavailable)."""

    temperature_c: Optional[float] = None
    precipitation_mm: Optional[float] = None
    rain_mm: Optional[float] = None
    wind_speed_km_hr: Optional[float] = None
    atmospheric_pressure_hpa: Optional[float] = None
    soil_moisture_m3_m3: Optional[float] = None
    soil_moisture_pct: Optional[float] = None


class ExternalForecastSlot(BaseModel):
    """Single hourly forecast entry (distinct from actual observations)."""

    time: str
    is_forecast: bool = True
    precipitation_mm: Optional[float] = None
    rain_mm: Optional[float] = None
    wind_speed_km_hr: Optional[float] = None
    atmospheric_pressure_hpa: Optional[float] = None
    soil_moisture_pct: Optional[float] = None


class OpenMeteoFeed(BaseModel):
    """Structured Open-Meteo response wrapper."""

    source_name: str = "Open-Meteo Weather API"
    status: str  # "ok" | "error"
    error: Optional[str] = None
    source_timestamp: Optional[str] = None
    timezone: Optional[str] = None
    current: Optional[ExternalCurrentWeather] = None
    forecast_hourly: List[ExternalForecastSlot] = Field(default_factory=list)


class LiveWeatherResponse(BaseModel):
    """Aggregated external weather source response for a village."""

    village_id: int
    village_name: str
    village_district: str
    latitude: float
    longitude: float
    scenario_id: str
    retrieved_at: datetime
    open_meteo: OpenMeteoFeed
    generated_alerts_count: int = 0
    disclaimer: str = (
        "External weather data reflects meteorological conditions only. "
        "River water levels, ground movement, and disaster confirmation require field verification."
    )
