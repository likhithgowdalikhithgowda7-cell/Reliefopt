"""Integration tests verifying strict multi-disaster scenario isolation."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


SCENARIO_KEYS = [
    "assam_flood",
    "odisha_cyclone",
    "kerala_landslide",
    "uttarakhand_flash_flood",
    "gujarat_cyclone",
]


def test_scenario_isolation_across_all_five_scenarios(client: TestClient, db_session: Session):
    """Verify all 5 scenarios + original remain completely isolated across CRUD, costs, maps, and solver."""
    # 1. Create an original project warehouse and village
    orig_wh = client.post(
        "/api/warehouses",
        headers={"X-Scenario-ID": "original"},
        json={
            "name": "Original Test Depot",
            "address": "Original Address",
            "latitude": 12.9716,
            "longitude": 77.5946,
            "is_active": True,
        },
    )
    assert orig_wh.status_code == 201

    orig_vil = client.post(
        "/api/villages",
        headers={"X-Scenario-ID": "original"},
        json={
            "name": "Original Test Village",
            "district": "Bengaluru",
            "state": "Karnataka",
            "latitude": 12.9082,
            "longitude": 77.4871,
            "population": 1000,
            "is_active": True,
        },
    )
    assert orig_vil.status_code == 201

    # 2. Seed all 5 disaster scenarios
    seeded = {}
    for key in SCENARIO_KEYS:
        resp = client.post(f"/api/optimization/seed-scenario?scenario_key={key}&run_solver=true")
        assert resp.status_code == 201
        data = resp.json()
        seeded[key] = data
        assert data["warehouses_count"] >= 2
        assert data["villages_count"] >= 3
        assert data["transport_costs_count"] == data["expected_routes_count"]
        assert data["optimization_run_id"] is not None

        # Re-seeding / re-activating must NOT duplicate records
        resp_again = client.post(f"/api/optimization/seed-scenario?scenario_key={key}&run_solver=true")
        assert resp_again.status_code == 201
        data_again = resp_again.json()
        assert data_again["already_seeded"] is True
        assert data_again["warehouses_count"] == data["warehouses_count"]
        assert data_again["villages_count"] == data["villages_count"]
        assert data_again["transport_costs_count"] == data["transport_costs_count"]

    # 3. Verify Original Project Data was never polluted by any of the 5 scenarios
    orig_whs = client.get("/api/warehouses", headers={"X-Scenario-ID": "original"}).json()
    orig_vils = client.get("/api/villages", headers={"X-Scenario-ID": "original"}).json()
    orig_runs = client.get("/api/optimization/runs", headers={"X-Scenario-ID": "original"}).json()
    assert len(orig_whs) == 1
    assert orig_whs[0]["name"] == "Original Test Depot"
    assert len(orig_vils) == 1
    assert orig_vils[0]["name"] == "Original Test Village"
    assert len(orig_runs) == 0

    # 4. Verify each scenario's warehouses, villages, cost matrix, runs, and map data are strictly isolated
    for key in SCENARIO_KEYS:
        whs = client.get("/api/warehouses", headers={"X-Scenario-ID": key}).json()
        vils = client.get("/api/villages", headers={"X-Scenario-ID": key}).json()
        matrix = client.get("/api/transportation-costs/matrix", headers={"X-Scenario-ID": key}).json()
        runs = client.get("/api/optimization/runs", headers={"X-Scenario-ID": key}).json()
        analytics = client.get("/api/analytics/overview", headers={"X-Scenario-ID": key}).json()

        assert len(whs) == seeded[key]["warehouses_count"]
        assert len(vils) == seeded[key]["villages_count"]
        assert matrix["configured_pairs"] == seeded[key]["expected_routes_count"]
        assert matrix["missing_pairs"] == 0
        assert len(runs) == 1

        wh_names = {w["name"] for w in whs}
        map_wh_names = {w["name"] for w in analytics["warehouses_geo"]}
        assert map_wh_names == wh_names

        vil_names = {v["name"] for v in vils}
        map_vil_names = {v["name"] for v in analytics["villages_geo"]}
        assert map_vil_names == vil_names

        # Verify all map routes originate and terminate strictly within this scenario's entities
        for route in analytics["distribution_routes"]:
            assert route["warehouse_name"] in wh_names
            assert route["village_name"] in vil_names
