"""Integration tests for Disaster Monitoring Parameters API and scenario isolation."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


def _create_village(client: TestClient, name: str, scenario_id: str = "original") -> int:
    resp = client.post(
        "/api/villages",
        headers={"X-Scenario-ID": scenario_id},
        json={
            "name": name,
            "district": "TestDistrict",
            "state": "Assam",
            "latitude": 26.5,
            "longitude": 92.5,
            "population": 2500,
            "is_active": True,
        },
    )
    assert resp.status_code == 201
    return resp.json()["id"]


def test_create_and_list_flood_landslide_cyclone_records(client: TestClient, db_session: Session):
    """Verify CRUD for Flood, Landslide, and Cyclone monitoring observations."""
    vil_id = _create_village(client, "Monitoring Village A")

    # 1. Flood record
    flood_resp = client.post(
        "/api/disaster-monitoring",
        json={
            "disaster_type": "Flood",
            "village_id": vil_id,
            "severity": "Critical",
            "people_affected": 1200,
            "observed_at": "2026-11-30T10:30:00Z",
            "rainfall_intensity_mm_hr": 54.2,
            "water_level_m": 4.85,
            "water_level_change_m_hr": 0.42,
        },
    )
    assert flood_resp.status_code == 201
    flood_data = flood_resp.json()
    assert flood_data["disaster_type"] == "Flood"
    assert flood_data["village_id"] == vil_id
    assert flood_data["rainfall_intensity_mm_hr"] == 54.2
    assert flood_data["water_level_m"] == 4.85
    assert flood_data["water_level_change_m_hr"] == 0.42
    assert flood_data["data_source"] == "manual"

    # 2. Landslide record with missing optional ground_movement_mm
    landslide_resp = client.post(
        "/api/disaster-monitoring",
        json={
            "disaster_type": "Landslide",
            "village_id": vil_id,
            "severity": "High",
            "people_affected": 350,
            "observed_at": "2026-11-30T11:00:00Z",
            "rainfall_intensity_mm_hr": 72.0,
            "soil_moisture_pct": 88.5,
            "ground_movement_mm": None,
        },
    )
    assert landslide_resp.status_code == 201
    ls_data = landslide_resp.json()
    assert ls_data["soil_moisture_pct"] == 88.5
    assert ls_data["ground_movement_mm"] is None

    # 3. Cyclone record
    cyclone_resp = client.post(
        "/api/disaster-monitoring",
        json={
            "disaster_type": "Cyclone",
            "location_name": "Coastal Sector 4",
            "severity": "Moderate",
            "people_affected": 800,
            "observed_at": "2026-11-30T12:00:00Z",
            "wind_speed_km_hr": 135.0,
            "atmospheric_pressure_hpa": 972.5,
            "rainfall_intensity_mm_hr": 40.0,
        },
    )
    assert cyclone_resp.status_code == 201
    cyc_data = cyclone_resp.json()
    assert cyc_data["wind_speed_km_hr"] == 135.0
    assert cyc_data["atmospheric_pressure_hpa"] == 972.5

    # 4. List & Filter
    all_resp = client.get("/api/disaster-monitoring")
    assert all_resp.status_code == 200
    assert len(all_resp.json()) == 3

    flood_only = client.get("/api/disaster-monitoring?disaster_type=Flood")
    assert flood_only.status_code == 200
    assert len(flood_only.json()) == 1

    # 5. Update & Delete
    upd_resp = client.put(
        f"/api/disaster-monitoring/{flood_data['id']}",
        json={"severity": "High", "water_level_m": 4.10},
    )
    assert upd_resp.status_code == 200
    assert upd_resp.json()["severity"] == "High"
    assert upd_resp.json()["water_level_m"] == 4.10

    del_resp = client.delete(f"/api/disaster-monitoring/{cyclone_resp.json()['id']}")
    assert del_resp.status_code == 204
    assert len(client.get("/api/disaster-monitoring").json()) == 2


def test_monitoring_validation_rejects_invalid_and_negative_values(client: TestClient):
    """Ensure negative measurements, out-of-range percentages, and invalid types are rejected."""
    base = {
        "disaster_type": "Flood",
        "location_name": "Gauge 1",
        "severity": "High",
        "people_affected": 100,
        "observed_at": "2026-11-30T10:00:00Z",
    }

    # Negative rainfall
    r1 = client.post("/api/disaster-monitoring", json={**base, "rainfall_intensity_mm_hr": -5.0})
    assert r1.status_code == 422

    # Negative water level
    r2 = client.post("/api/disaster-monitoring", json={**base, "water_level_m": -1.2})
    assert r2.status_code == 422

    # Negative people affected
    r3 = client.post("/api/disaster-monitoring", json={**base, "people_affected": -10})
    assert r3.status_code == 422

    # Soil moisture > 100%
    r4 = client.post(
        "/api/disaster-monitoring",
        json={**base, "disaster_type": "Landslide", "soil_moisture_pct": 120.0},
    )
    assert r4.status_code == 422

    # Atmospheric pressure <= 0
    r5 = client.post(
        "/api/disaster-monitoring",
        json={**base, "disaster_type": "Cyclone", "atmospheric_pressure_hpa": 0.0},
    )
    assert r5.status_code == 422

    # Unsupported disaster type
    r6 = client.post("/api/disaster-monitoring", json={**base, "disaster_type": "Earthquake"})
    assert r6.status_code == 422


def test_monitoring_scenario_isolation(client: TestClient):
    """Verify monitoring records stay strictly isolated per scenario_id."""
    r_orig = client.post(
        "/api/disaster-monitoring",
        headers={"X-Scenario-ID": "original"},
        json={
            "disaster_type": "Flood",
            "location_name": "Original Gauge",
            "severity": "High",
            "people_affected": 200,
            "observed_at": "2026-11-30T09:00:00Z",
        },
    )
    assert r_orig.status_code == 201

    r_odi = client.post(
        "/api/disaster-monitoring",
        headers={"X-Scenario-ID": "odisha_cyclone"},
        json={
            "disaster_type": "Cyclone",
            "location_name": "Puri Gauge",
            "severity": "Critical",
            "people_affected": 900,
            "observed_at": "2026-11-30T09:30:00Z",
            "wind_speed_km_hr": 160.0,
        },
    )
    assert r_odi.status_code == 201

    orig_list = client.get("/api/disaster-monitoring", headers={"X-Scenario-ID": "original"}).json()
    odi_list = client.get("/api/disaster-monitoring", headers={"X-Scenario-ID": "odisha_cyclone"}).json()

    assert len(orig_list) == 1
    assert orig_list[0]["location_name"] == "Original Gauge"

    assert len(odi_list) == 1
    assert odi_list[0]["location_name"] == "Puri Gauge"


def test_live_weather_open_meteo_success(client: TestClient, monkeypatch):
    """Verify live weather endpoint parses Open-Meteo current + forecast without IMD dependency."""
    from app.services import external_weather_service

    vil_id = _create_village(client, "Majuli Live Gauge")

    class DummyResponse:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {
                "timezone": "Asia/Kolkata",
                "current": {
                    "time": "2026-11-30T20:00",
                    "temperature_2m": 18.5,
                    "precipitation": 2.4,
                    "rain": 2.4,
                    "wind_speed_10m": 14.2,
                    "surface_pressure": 1008.4,
                    "soil_moisture_0_to_1cm": 0.36,
                },
                "hourly": {
                    "time": ["2026-11-30T20:00", "2026-11-30T21:00", "2026-11-30T22:00"],
                    "precipitation": [2.4, 3.1, 1.0],
                    "rain": [2.4, 3.1, 1.0],
                    "wind_speed_10m": [14.2, 16.0, 12.5],
                    "surface_pressure": [1008.4, 1007.9, 1008.1],
                    "soil_moisture_0_to_1cm": [0.36, 0.37, 0.37],
                },
            }

    class DummyHttpxClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, *args, **kwargs):
            return DummyResponse()

    monkeypatch.setattr(external_weather_service.httpx, "Client", DummyHttpxClient)

    resp = client.get(f"/api/disaster-monitoring/live-weather?village_id={vil_id}")
    assert resp.status_code == 200
    data = resp.json()

    assert data["village_id"] == vil_id
    assert data["open_meteo"]["status"] == "ok"
    assert data["open_meteo"]["current"]["precipitation_mm"] == 2.4
    assert data["open_meteo"]["current"]["wind_speed_km_hr"] == 14.2
    assert data["open_meteo"]["current"]["atmospheric_pressure_hpa"] == 1008.4
    assert data["open_meteo"]["current"]["soil_moisture_pct"] == 36.0
    assert len(data["open_meteo"]["forecast_hourly"]) == 2
    assert data["open_meteo"]["forecast_hourly"][0]["is_forecast"] is True
    assert "imd" not in data


def test_live_weather_timeout_and_invalid_payload_handled_gracefully(client: TestClient, monkeypatch):
    """Ensure Open-Meteo timeouts and invalid responses do not crash the API."""
    import httpx
    from app.services import external_weather_service

    vil_id = _create_village(client, "Timeout Test Village")

    class TimeoutClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, *args, **kwargs):
            raise httpx.TimeoutException("Timed out")

    monkeypatch.setattr(external_weather_service.httpx, "Client", TimeoutClient)
    resp = client.get(f"/api/disaster-monitoring/live-weather?village_id={vil_id}")
    assert resp.status_code == 200
    assert resp.json()["open_meteo"]["status"] == "error"
    assert "timed out" in resp.json()["open_meteo"]["error"].lower()

    class BadJsonResponse:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {"unexpected": True}

    class BadJsonClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, *args, **kwargs):
            return BadJsonResponse()

    monkeypatch.setattr(external_weather_service.httpx, "Client", BadJsonClient)
    resp2 = client.get(f"/api/disaster-monitoring/live-weather?village_id={vil_id}")
    assert resp2.status_code == 200
    assert resp2.json()["open_meteo"]["status"] == "error"


def test_live_weather_scenario_isolation_and_missing_village(client: TestClient):
    """Ensure live-weather rejects villages from other scenarios or non-existent IDs."""
    odi_vil_id = _create_village(client, "Odisha Gauge", scenario_id="odisha_cyclone")

    resp = client.get(
        f"/api/disaster-monitoring/live-weather?village_id={odi_vil_id}",
        headers={"X-Scenario-ID": "original"},
    )
    assert resp.status_code == 400
    assert "active scenario" in resp.json()["detail"].lower()

    resp_404 = client.get("/api/disaster-monitoring/live-weather?village_id=999999")
    assert resp_404.status_code == 404


def test_save_external_observation_with_source_metadata(client: TestClient):
    """Verify saving a confirmed external observation preserves source_timestamp and retrieved_at."""
    vil_id = _create_village(client, "External Confirm Village")
    resp = client.post(
        "/api/disaster-monitoring",
        json={
            "disaster_type": "Flood",
            "village_id": vil_id,
            "severity": "Moderate",
            "people_affected": 0,
            "observed_at": "2026-11-30T20:00:00Z",
            "rainfall_intensity_mm_hr": 12.5,
            "data_source": "open_meteo",
            "source_timestamp": "2026-11-30T20:00:00Z",
            "retrieved_at": "2026-11-30T20:02:00Z",
            "is_forecast": False,
        },
    )
    assert resp.status_code == 201
    saved = resp.json()
    assert saved["data_source"] == "open_meteo"
    assert saved["source_timestamp"] is not None
    assert saved["retrieved_at"] is not None
    assert saved["is_forecast"] is False
