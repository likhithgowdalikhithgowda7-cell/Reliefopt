"""Integration tests verifying Emergency Alert priority integration with OR-Tools optimization."""

from fastapi.testclient import TestClient


def _setup_scarce_two_village_scenario(client: TestClient, scenario_id: str = "original"):
    """Create 1 warehouse with 100 units, 2 villages each demanding 100 units (High vs Low)."""
    wh = client.post(
        "/api/warehouses",
        headers={"X-Scenario-ID": scenario_id},
        json={
            "name": f"Depot-{scenario_id}",
            "address": "Central Hub",
            "latitude": 26.14,
            "longitude": 91.73,
            "is_active": True,
        },
    ).json()

    sup = client.post(
        "/api/supplies",
        headers={"X-Scenario-ID": scenario_id},
        json={"name": f"Water-{scenario_id}", "category": "Drinking Water", "unit": "Litres"},
    ).json()

    client.post(
        "/api/inventory",
        headers={"X-Scenario-ID": scenario_id},
        json={"warehouse_id": wh["id"], "supply_id": sup["id"], "available_quantity": 100.0},
    )

    vil_a = client.post(
        "/api/villages",
        headers={"X-Scenario-ID": scenario_id},
        json={
            "name": "Village A (High Demand)",
            "district": "DistA",
            "state": "Assam",
            "latitude": 26.20,
            "longitude": 91.80,
            "population": 2000,
            "is_active": True,
        },
    ).json()

    vil_b = client.post(
        "/api/villages",
        headers={"X-Scenario-ID": scenario_id},
        json={
            "name": "Village B (Low Demand)",
            "district": "DistB",
            "state": "Assam",
            "latitude": 26.30,
            "longitude": 91.90,
            "population": 2000,
            "is_active": True,
        },
    ).json()

    # Same transit cost so priority alone decides allocation
    for v_id in (vil_a["id"], vil_b["id"]):
        client.post(
            "/api/transportation-costs",
            headers={"X-Scenario-ID": scenario_id},
            json={"warehouse_id": wh["id"], "village_id": v_id, "cost_per_unit": 20.0, "distance_km": 10.0},
        )

    client.post(
        "/api/demands",
        headers={"X-Scenario-ID": scenario_id},
        json={
            "village_id": vil_a["id"],
            "supply_id": sup["id"],
            "required_quantity": 100.0,
            "urgency_level": "High",
        },
    )
    client.post(
        "/api/demands",
        headers={"X-Scenario-ID": scenario_id},
        json={
            "village_id": vil_b["id"],
            "supply_id": sup["id"],
            "required_quantity": 100.0,
            "urgency_level": "Low",
        },
    )
    return wh["id"], vil_a["id"], vil_b["id"]


def test_critical_alert_shifts_scarce_allocation_and_acknowledging_reverts_it(client: TestClient):
    """Verify Critical alert elevates Low demand village over High demand village, and acknowledging reverts it."""
    _, vil_a_id, vil_b_id = _setup_scarce_two_village_scenario(client)

    # 1. No-alert baseline: Village A (High) receives all 100 units, Village B (Low) gets 0
    base_plan = client.post("/api/optimization/solve").json()
    assert base_plan["active_alerts_used_count"] == 0
    assert base_plan["priority_adjusted_villages_count"] == 0
    by_vil_base = {d["village_id"]: d for d in base_plan["demand_fulfilment"]}
    assert by_vil_base[vil_a_id]["allocated_quantity"] == 100.0
    assert by_vil_base[vil_b_id]["allocated_quantity"] == 0.0

    # 2. Trigger Critical Flood alert for Village B (water_level_m = 7.0 >= 6.5)
    client.post(
        "/api/disaster-monitoring",
        json={
            "disaster_type": "Flood",
            "village_id": vil_b_id,
            "severity": "Critical",
            "people_affected": 500,
            "observed_at": "2026-11-30T21:00:00Z",
            "water_level_m": 7.0,
        },
    )

    # Overview reflects active alert
    overview = client.get("/api/optimization/overview").json()
    assert overview["active_alerts_count"] == 1
    assert overview["alert_affected_villages_count"] == 1

    # 3. Re-solve: Village B is elevated from Low -> Critical and receives all 100 units
    alert_plan = client.post("/api/optimization/solve").json()
    assert alert_plan["active_alerts_used_count"] == 1
    assert alert_plan["priority_adjusted_villages_count"] == 1
    by_vil_alert = {d["village_id"]: d for d in alert_plan["demand_fulfilment"]}
    assert by_vil_alert[vil_b_id]["urgency_level"] == "Low"
    assert by_vil_alert[vil_b_id]["active_alert_severity"] == "Critical"
    assert by_vil_alert[vil_b_id]["effective_priority"] == "Critical"
    assert by_vil_alert[vil_b_id]["priority_adjusted"] is True
    assert by_vil_alert[vil_b_id]["allocated_quantity"] == 100.0
    assert by_vil_alert[vil_a_id]["allocated_quantity"] == 0.0

    # 4. Acknowledge alert -> must NO LONGER elevate priority
    alert_id = client.get("/api/alerts").json()[0]["id"]
    client.post(f"/api/alerts/{alert_id}/acknowledge")

    reverted_plan = client.post("/api/optimization/solve").json()
    assert reverted_plan["active_alerts_used_count"] == 0
    assert reverted_plan["priority_adjusted_villages_count"] == 0
    by_vil_rev = {d["village_id"]: d for d in reverted_plan["demand_fulfilment"]}
    assert by_vil_rev[vil_a_id]["allocated_quantity"] == 100.0
    assert by_vil_rev[vil_b_id]["allocated_quantity"] == 0.0


def test_multiple_alerts_use_highest_severity_and_moderate_maps_to_medium(client: TestClient):
    """Verify multiple alerts on one village pick the highest severity and Moderate maps to Medium."""
    _, _, vil_b_id = _setup_scarce_two_village_scenario(client)

    # Moderate Landslide (soil_moisture_pct=70) + High Cyclone (wind_speed_km_hr=95)
    client.post(
        "/api/disaster-monitoring",
        json={
            "disaster_type": "Landslide",
            "village_id": vil_b_id,
            "severity": "Moderate",
            "people_affected": 100,
            "observed_at": "2026-11-30T21:00:00Z",
            "soil_moisture_pct": 70.0,
        },
    )
    client.post(
        "/api/disaster-monitoring",
        json={
            "disaster_type": "Cyclone",
            "village_id": vil_b_id,
            "severity": "High",
            "people_affected": 300,
            "observed_at": "2026-11-30T21:05:00Z",
            "wind_speed_km_hr": 95.0,
        },
    )

    plan = client.post("/api/optimization/solve").json()
    assert plan["active_alerts_used_count"] == 2
    summary = {s["village_id"]: s for s in plan["village_priority_summary"]}
    assert summary[vil_b_id]["active_alert_severity"] == "High"
    assert summary[vil_b_id]["final_priority"] == "High"
    assert summary[vil_b_id]["priority_adjusted"] is True
    assert set(summary[vil_b_id]["active_alert_types"]) == {"Landslide", "Cyclone"}


def test_alert_optimization_scenario_isolation(client: TestClient):
    """Verify active alerts in one scenario do not affect optimization in another scenario."""
    _, _, vil_b_orig = _setup_scarce_two_village_scenario(client, scenario_id="original")
    _, _, vil_b_odi = _setup_scarce_two_village_scenario(client, scenario_id="odisha_cyclone")

    # Critical alert ONLY in odisha_cyclone
    client.post(
        "/api/disaster-monitoring",
        headers={"X-Scenario-ID": "odisha_cyclone"},
        json={
            "disaster_type": "Flood",
            "village_id": vil_b_odi,
            "severity": "Critical",
            "people_affected": 400,
            "observed_at": "2026-11-30T21:10:00Z",
            "water_level_m": 7.5,
        },
    )

    orig_plan = client.post("/api/optimization/solve", headers={"X-Scenario-ID": "original"}).json()
    odi_plan = client.post("/api/optimization/solve", headers={"X-Scenario-ID": "odisha_cyclone"}).json()

    assert orig_plan["active_alerts_used_count"] == 0
    assert odi_plan["active_alerts_used_count"] == 1
    assert {d["village_id"]: d for d in orig_plan["demand_fulfilment"]}[vil_b_orig]["allocated_quantity"] == 0.0
    assert {d["village_id"]: d for d in odi_plan["demand_fulfilment"]}[vil_b_odi]["allocated_quantity"] == 100.0
