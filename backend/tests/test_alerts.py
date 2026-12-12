"""Integration tests for Emergency Alerts, Thresholds, Deduplication, and Scenario Isolation."""

from fastapi.testclient import TestClient


def _create_village(client: TestClient, name: str, scenario_id: str = "original") -> int:
    resp = client.post(
        "/api/villages",
        headers={"X-Scenario-ID": scenario_id},
        json={
            "name": name,
            "district": "AlertDistrict",
            "state": "Assam",
            "latitude": 26.9612,
            "longitude": 94.1843,
            "population": 3000,
            "is_active": True,
        },
    )
    assert resp.status_code == 201
    return resp.json()["id"]


def test_flood_landslide_cyclone_alert_generation_and_severity(client: TestClient):
    """Verify Flood, Landslide, and Cyclone observations trigger alerts with accurate severity."""
    vil_id = _create_village(client, "Alert Village 1")

    # 1. Flood Critical via manual water_level_m >= 6.5
    r_flood = client.post(
        "/api/disaster-monitoring",
        json={
            "disaster_type": "Flood",
            "village_id": vil_id,
            "severity": "Critical",
            "people_affected": 500,
            "observed_at": "2026-11-30T10:00:00Z",
            "rainfall_intensity_mm_hr": 20.0,
            "water_level_m": 6.8,
        },
    )
    assert r_flood.status_code == 201

    # 2. Landslide High via soil_moisture_pct >= 80.0
    r_ls = client.post(
        "/api/disaster-monitoring",
        json={
            "disaster_type": "Landslide",
            "village_id": vil_id,
            "severity": "High",
            "people_affected": 150,
            "observed_at": "2026-11-30T10:05:00Z",
            "soil_moisture_pct": 84.0,
            "ground_movement_mm": 6.0,
        },
    )
    assert r_ls.status_code == 201

    # 3. Cyclone Moderate via wind_speed_km_hr >= 62.0 and atmospheric_pressure_hpa <= 996.0
    r_cyc = client.post(
        "/api/disaster-monitoring",
        json={
            "disaster_type": "Cyclone",
            "village_id": vil_id,
            "severity": "Moderate",
            "people_affected": 400,
            "observed_at": "2026-11-30T10:10:00Z",
            "wind_speed_km_hr": 70.0,
            "atmospheric_pressure_hpa": 992.0,
        },
    )
    assert r_cyc.status_code == 201

    alerts = client.get("/api/alerts").json()
    assert len(alerts) == 3
    by_type = {a["disaster_type"]: a for a in alerts}
    assert by_type["Flood"]["severity"] == "Critical"
    assert by_type["Landslide"]["severity"] == "High"
    assert by_type["Cyclone"]["severity"] == "Moderate"
    assert "Not an official IMD or government warning" in by_type["Flood"]["system_notice"]


def test_duplicate_alert_prevention_and_severity_escalation(client: TestClient):
    """Verify continuing event updates existing Active alert instead of duplicating."""
    vil_id = _create_village(client, "Escalation Village")

    # Initial Moderate Flood alert (rainfall 18 mm/hr)
    client.post(
        "/api/disaster-monitoring",
        json={
            "disaster_type": "Flood",
            "village_id": vil_id,
            "severity": "Moderate",
            "people_affected": 100,
            "observed_at": "2026-11-30T11:00:00Z",
            "rainfall_intensity_mm_hr": 18.0,
        },
    )
    alerts_1 = client.get("/api/alerts").json()
    assert len(alerts_1) == 1
    assert alerts_1[0]["severity"] == "Moderate"
    alert_id = alerts_1[0]["id"]

    # Mark read
    client.post(f"/api/alerts/{alert_id}/read")
    assert client.get("/api/alerts/summary").json()["unread_count"] == 0

    # Continuing event with escalated Critical rainfall (70 mm/hr) -> no duplicate, severity updated, unread again
    client.post(
        "/api/disaster-monitoring",
        json={
            "disaster_type": "Flood",
            "village_id": vil_id,
            "severity": "Critical",
            "people_affected": 300,
            "observed_at": "2026-11-30T11:30:00Z",
            "rainfall_intensity_mm_hr": 70.0,
        },
    )
    alerts_2 = client.get("/api/alerts").json()
    assert len(alerts_2) == 1
    assert alerts_2[0]["id"] == alert_id
    assert alerts_2[0]["severity"] == "Critical"
    assert alerts_2[0]["is_read"] is False


def test_missing_measurements_do_not_generate_alerts(client: TestClient):
    """Verify observations with null or below-threshold measurements generate zero alerts."""
    vil_id = _create_village(client, "Calm Village")

    client.post(
        "/api/disaster-monitoring",
        json={
            "disaster_type": "Flood",
            "village_id": vil_id,
            "severity": "Low",
            "people_affected": 0,
            "observed_at": "2026-11-30T12:00:00Z",
            "rainfall_intensity_mm_hr": None,
            "water_level_m": None,
        },
    )
    assert client.get("/api/alerts").json() == []


def test_live_weather_triggers_alert_and_respects_scenario_isolation(client: TestClient, monkeypatch):
    """Verify Open-Meteo live weather triggers alert in active scenario only."""
    from app.services import external_weather_service

    vil_orig = _create_village(client, "Orig Storm Village", scenario_id="original")

    class StormResponse:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {
                "timezone": "Asia/Kolkata",
                "current": {
                    "time": "2026-11-30T21:00",
                    "temperature_2m": 25.0,
                    "precipitation": 40.0,
                    "rain": 40.0,
                    "wind_speed_10m": 95.0,
                    "surface_pressure": 980.0,
                    "soil_moisture_0_to_1cm": 0.85,
                },
                "hourly": {"time": []},
            }

    class StormClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, *args, **kwargs):
            return StormResponse()

    monkeypatch.setattr(external_weather_service.httpx, "Client", StormClient)

    resp = client.get(
        f"/api/disaster-monitoring/live-weather?village_id={vil_orig}",
        headers={"X-Scenario-ID": "original"},
    )
    assert resp.status_code == 200
    assert resp.json()["generated_alerts_count"] == 3

    # Original has 3 alerts; odisha_cyclone has 0
    assert len(client.get("/api/alerts", headers={"X-Scenario-ID": "original"}).json()) == 3
    assert len(client.get("/api/alerts", headers={"X-Scenario-ID": "odisha_cyclone"}).json()) == 0


def test_read_acknowledge_and_threshold_configuration(client: TestClient):
    """Verify read, acknowledge (retained in history), and threshold update endpoints."""
    vil_id = _create_village(client, "Ack Village")
    client.post(
        "/api/disaster-monitoring",
        json={
            "disaster_type": "Cyclone",
            "village_id": vil_id,
            "severity": "High",
            "people_affected": 250,
            "observed_at": "2026-11-30T13:00:00Z",
            "wind_speed_km_hr": 95.0,
        },
    )

    alert = client.get("/api/alerts").json()[0]
    ack_resp = client.post(f"/api/alerts/{alert['id']}/acknowledge")
    assert ack_resp.status_code == 200
    assert ack_resp.json()["status"] == "Acknowledged"
    assert ack_resp.json()["is_acknowledged"] is True
    assert ack_resp.json()["is_read"] is True

    # Retained in history
    history = client.get("/api/alerts").json()
    assert len(history) == 1
    assert history[0]["status"] == "Acknowledged"

    # Update threshold
    thresholds = client.get("/api/alerts/thresholds").json()
    assert len(thresholds) >= 8
    first_id = thresholds[0]["id"]
    upd = client.put(
        f"/api/alerts/thresholds/{first_id}",
        json={"low_threshold": 6.0, "moderate_threshold": 16.0, "high_threshold": 36.0, "critical_threshold": 66.0},
    )
    assert upd.status_code == 200
    assert upd.json()["low_threshold"] == 6.0
