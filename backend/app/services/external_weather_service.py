"""External live weather information integration service.

Integrates:
1. Open-Meteo API (public, coordinate-based current weather & hourly forecast)

Strictly avoids inventing measurements, deriving river water levels from rainfall,
or mixing forecast data with actual observations.
"""

from datetime import datetime, timezone
from typing import Optional, Dict, Any, List
import httpx
from sqlalchemy.orm import Session
from fastapi import HTTPException, status

from app.core.config import settings
from app.models.village import AffectedVillage
from app.schemas.disaster_monitoring import (
    ExternalCurrentWeather,
    ExternalForecastSlot,
    OpenMeteoFeed,
    LiveWeatherResponse,
)


def _safe_float(val: Any) -> Optional[float]:
    """Convert numeric value to float safely, returning None if missing or invalid."""
    if val is None or isinstance(val, bool):
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _fetch_open_meteo(latitude: float, longitude: float) -> OpenMeteoFeed:
    """Request current weather and short-term hourly forecast from Open-Meteo."""
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "current": (
            "temperature_2m,precipitation,rain,wind_speed_10m,"
            "surface_pressure,soil_moisture_0_to_1cm"
        ),
        "hourly": (
            "precipitation,rain,wind_speed_10m,"
            "surface_pressure,soil_moisture_0_to_1cm"
        ),
        "forecast_days": 1,
        "timezone": "auto",
    }

    try:
        with httpx.Client(timeout=settings.EXTERNAL_API_TIMEOUT_SECONDS) as client:
            resp = client.get(settings.OPEN_METEO_API_URL, params=params)
            resp.raise_for_status()
            payload = resp.json()
    except httpx.TimeoutException:
        return OpenMeteoFeed(
            status="error",
            error=f"Open-Meteo request timed out after {settings.EXTERNAL_API_TIMEOUT_SECONDS}s.",
        )
    except httpx.HTTPStatusError as exc:
        return OpenMeteoFeed(
            status="error",
            error=f"Open-Meteo returned HTTP {exc.response.status_code}.",
        )
    except (httpx.RequestError, ValueError) as exc:
        return OpenMeteoFeed(
            status="error",
            error=f"Open-Meteo request failed: {str(exc)}",
        )

    if not isinstance(payload, dict) or not isinstance(payload.get("current"), dict):
        return OpenMeteoFeed(
            status="error",
            error="Open-Meteo returned an invalid or incomplete response payload.",
        )

    cur = payload["current"]
    soil_m3 = _safe_float(cur.get("soil_moisture_0_to_1cm"))
    soil_pct = round(soil_m3 * 100.0, 1) if soil_m3 is not None and soil_m3 >= 0 else None

    current_weather = ExternalCurrentWeather(
        temperature_c=_safe_float(cur.get("temperature_2m")),
        precipitation_mm=_safe_float(cur.get("precipitation")),
        rain_mm=_safe_float(cur.get("rain")),
        wind_speed_km_hr=_safe_float(cur.get("wind_speed_10m")),
        atmospheric_pressure_hpa=_safe_float(cur.get("surface_pressure")),
        soil_moisture_m3_m3=soil_m3,
        soil_moisture_pct=soil_pct,
    )

    # Extract up to 6 upcoming hourly forecast slots, strictly tagged is_forecast=True
    forecast_slots: List[ExternalForecastSlot] = []
    hourly = payload.get("hourly")
    current_time_str = str(cur.get("time") or "")
    if isinstance(hourly, dict) and isinstance(hourly.get("time"), list):
        times = hourly.get("time", [])
        precips = hourly.get("precipitation", [])
        rains = hourly.get("rain", [])
        winds = hourly.get("wind_speed_10m", [])
        pressures = hourly.get("surface_pressure", [])
        soils = hourly.get("soil_moisture_0_to_1cm", [])

        for idx, t_str in enumerate(times):
            if current_time_str and str(t_str) <= current_time_str:
                continue
            sm_h = _safe_float(soils[idx]) if idx < len(soils) else None
            forecast_slots.append(
                ExternalForecastSlot(
                    time=str(t_str),
                    is_forecast=True,
                    precipitation_mm=_safe_float(precips[idx]) if idx < len(precips) else None,
                    rain_mm=_safe_float(rains[idx]) if idx < len(rains) else None,
                    wind_speed_km_hr=_safe_float(winds[idx]) if idx < len(winds) else None,
                    atmospheric_pressure_hpa=_safe_float(pressures[idx]) if idx < len(pressures) else None,
                    soil_moisture_pct=round(sm_h * 100.0, 1) if sm_h is not None and sm_h >= 0 else None,
                )
            )
            if len(forecast_slots) >= 6:
                break

    return OpenMeteoFeed(
        status="ok",
        source_timestamp=cur.get("time"),
        timezone=payload.get("timezone"),
        current=current_weather,
        forecast_hourly=forecast_slots,
    )


def fetch_live_weather_for_village(
    db: Session,
    village_id: int,
    scenario_id: str = "original",
) -> LiveWeatherResponse:
    """Fetch live external weather & disaster status for a scenario's affected village."""
    village = (
        db.query(AffectedVillage)
        .filter(AffectedVillage.id == village_id)
        .first()
    )
    if not village:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Affected village with ID {village_id} not found.",
        )

    if village.scenario_id != scenario_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Selected village does not belong to the active scenario.",
        )

    if (
        village.latitude is None
        or village.longitude is None
        or not (-90.0 <= float(village.latitude) <= 90.0)
        or not (-180.0 <= float(village.longitude) <= 180.0)
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Village '{village.name}' is missing valid GPS coordinates.",
        )

    lat = float(village.latitude)
    lon = float(village.longitude)
    retrieved_at = datetime.now(timezone.utc)

    open_meteo_feed = _fetch_open_meteo(lat, lon)

    generated_alerts_count = 0
    if open_meteo_feed.status == "ok" and open_meteo_feed.current is not None:
        from app.services.alert_service import evaluate_measurements_and_generate_alerts

        cur = open_meteo_feed.current
        parsed_src_ts = None
        if open_meteo_feed.source_timestamp:
            try:
                parsed_src_ts = datetime.fromisoformat(open_meteo_feed.source_timestamp)
            except ValueError:
                parsed_src_ts = None

        alerts = evaluate_measurements_and_generate_alerts(
            db,
            scenario_id=scenario_id,
            village_id=village.id,
            location_name=f"{village.name} ({village.district})",
            measurements={
                "precipitation_mm": cur.precipitation_mm,
                "rainfall_intensity_mm_hr": cur.rain_mm,
                "wind_speed_km_hr": cur.wind_speed_km_hr,
                "atmospheric_pressure_hpa": cur.atmospheric_pressure_hpa,
                "soil_moisture_pct": cur.soil_moisture_pct,
            },
            data_source="open_meteo",
            source_timestamp=parsed_src_ts,
        )
        generated_alerts_count = len(alerts)

    return LiveWeatherResponse(
        village_id=village.id,
        village_name=village.name,
        village_district=village.district,
        latitude=lat,
        longitude=lon,
        scenario_id=scenario_id,
        retrieved_at=retrieved_at,
        open_meteo=open_meteo_feed,
        generated_alerts_count=generated_alerts_count,
    )
