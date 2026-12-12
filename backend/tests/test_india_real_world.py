"""Integration tests for India Real-World Disaster Dataset (india_real_world)."""

from fastapi.testclient import TestClient


def test_india_real_world_seed_isolation_map_and_optimization(client: TestClient):
    """Verify india_real_world has 6 FCI warehouses, 7 historical villages, 42 routes, and optimizes cleanly."""
    # 1. Seed india_real_world
    resp = client.post("/api/optimization/seed-scenario?scenario_key=india_real_world&run_solver=true")
    assert resp.status_code == 201
    data = resp.json()
    assert data["scenario_key"] == "india_real_world"
    assert data["is_real_world"] is True
    assert data["warehouses_count"] == 6
    assert data["villages_count"] == 7
    assert data["transport_costs_count"] == 42
    assert data["expected_routes_count"] == 42
    assert data["optimization_run_id"] is not None

    # 2. Verify idempotency (no duplicates on re-activation)
    resp2 = client.post("/api/optimization/seed-scenario?scenario_key=india_real_world&run_solver=true")
    assert resp2.status_code == 201
    assert resp2.json()["already_seeded"] is True
    assert resp2.json()["warehouses_count"] == 6
    assert resp2.json()["villages_count"] == 7
    assert resp2.json()["transport_costs_count"] == 42

    # 3. Verify provenance metadata on warehouses and villages
    whs = client.get("/api/warehouses", headers={"X-Scenario-ID": "india_real_world"}).json()
    assert len(whs) == 6
    for w in whs:
        assert w["operating_organization"]
        assert w["source_reference"]
        assert w["verification_status"] == "Verified"
        assert w["data_classification"] == "Verified Real-World Location"

    vils = client.get("/api/villages", headers={"X-Scenario-ID": "india_real_world"}).json()
    assert len(vils) == 7
    for v in vils:
        assert v["historical_disaster_type"]
        assert v["disaster_period"]
        assert v["source_reference"]
        assert v["verification_status"] == "Verified"
        assert v["data_classification"] == "Historically Documented Village"

    # 4. Verify Original Project Data remains completely isolated
    orig_whs = client.get("/api/warehouses", headers={"X-Scenario-ID": "original"}).json()
    assert len(orig_whs) == 0

    # 5. Verify Analytics & Maps returns 6 warehouses, 7 villages, and active distribution routes
    analytics = client.get("/api/analytics/overview", headers={"X-Scenario-ID": "india_real_world"}).json()
    assert len(analytics["warehouses_geo"]) == 6
    assert len(analytics["villages_geo"]) == 7
    assert len(analytics["distribution_routes"]) > 0
    for w in analytics["warehouses_geo"]:
        assert w["has_valid_coordinates"] is True
    for v in analytics["villages_geo"]:
        assert v["has_valid_coordinates"] is True

    # 6. Verify OR-Tools solve works directly under X-Scenario-ID: india_real_world
    solve_resp = client.post("/api/optimization/solve", headers={"X-Scenario-ID": "india_real_world"})
    assert solve_resp.status_code == 201
    plan = solve_resp.json()
    assert plan["status"] in ("OPTIMAL", "FEASIBLE")
    assert plan["total_allocated"] > 0
    assert plan["critical_fulfilment_pct"] == 100.0
