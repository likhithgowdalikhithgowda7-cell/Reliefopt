"""Comprehensive tests for Advanced What-If Simulation (Part C)."""

from datetime import datetime, timezone
from unittest.mock import patch

from app.models.warehouse import Warehouse
from app.models.village import AffectedVillage
from app.models.supply import ReliefSupply
from app.models.inventory import WarehouseInventory
from app.models.demand import VillageDemand
from app.models.transport_cost import TransportationCost
from app.schemas.optimization import (
    OptimizationSolveResponse,
    FairnessMetrics,
    UrgencyTierMetric,
)


def _seed_scenario_data(db_session, scenario_id="original"):
    """Seed a clean two-warehouse, two-village, two-supply dataset for simulation tests."""
    wh1 = Warehouse(
        scenario_id=scenario_id,
        name=f"Depot Alpha ({scenario_id})",
        address="District A, State A",
        latitude=12.97,
        longitude=77.59,
        is_active=True,
    )
    wh2 = Warehouse(
        scenario_id=scenario_id,
        name=f"Depot Beta ({scenario_id})",
        address="District B, State A",
        latitude=13.05,
        longitude=77.65,
        is_active=True,
    )
    v1 = AffectedVillage(
        scenario_id=scenario_id,
        name=f"Critical Village ({scenario_id})",
        district="District A",
        state="State A",
        latitude=12.99,
        longitude=77.61,
        population=1200,
        is_active=True,
    )
    v2 = AffectedVillage(
        scenario_id=scenario_id,
        name=f"Low Village ({scenario_id})",
        district="District B",
        state="State A",
        latitude=13.10,
        longitude=77.70,
        population=800,
        is_active=True,
    )
    s1 = ReliefSupply(scenario_id=scenario_id, name=f"Water_{scenario_id}", category="Water", unit="Litres")
    s2 = ReliefSupply(scenario_id=scenario_id, name=f"Food_{scenario_id}", category="Food", unit="Kits")
    db_session.add_all([wh1, wh2, v1, v2, s1, s2])
    db_session.flush()

    inv1 = WarehouseInventory(scenario_id=scenario_id, warehouse_id=wh1.id, supply_id=s1.id, available_quantity=100.0)
    inv2 = WarehouseInventory(scenario_id=scenario_id, warehouse_id=wh2.id, supply_id=s2.id, available_quantity=100.0)
    db_session.add_all([inv1, inv2])

    dem1 = VillageDemand(scenario_id=scenario_id, village_id=v1.id, supply_id=s1.id, required_quantity=60.0, urgency_level="Critical")
    dem2 = VillageDemand(scenario_id=scenario_id, village_id=v2.id, supply_id=s1.id, required_quantity=40.0, urgency_level="Low")
    dem3 = VillageDemand(scenario_id=scenario_id, village_id=v1.id, supply_id=s2.id, required_quantity=50.0, urgency_level="Medium")
    dem4 = VillageDemand(scenario_id=scenario_id, village_id=v2.id, supply_id=s2.id, required_quantity=50.0, urgency_level="High")
    db_session.add_all([dem1, dem2, dem3, dem4])

    costs = [
        TransportationCost(scenario_id=scenario_id, warehouse_id=wh1.id, village_id=v1.id, cost_per_unit=10.0),
        TransportationCost(scenario_id=scenario_id, warehouse_id=wh1.id, village_id=v2.id, cost_per_unit=20.0),
        TransportationCost(scenario_id=scenario_id, warehouse_id=wh2.id, village_id=v1.id, cost_per_unit=15.0),
        TransportationCost(scenario_id=scenario_id, warehouse_id=wh2.id, village_id=v2.id, cost_per_unit=12.0),
    ]
    db_session.add_all(costs)
    db_session.flush()

    return {"wh1": wh1, "wh2": wh2, "v1": v1, "v2": v2, "s1": s1, "s2": s2}


def test_simulation_no_changes_matches_baseline(client, db_session):
    _seed_scenario_data(db_session, "sim_base")
    resp = client.post(
        "/api/optimization/simulate?scenario_id=sim_base",
        json={
            "scenario_name": "Baseline Check",
            "demand_increase_pct": 0,
            "inventory_reduction_pct": 0,
            "transport_cost_increase_pct": 0,
            "urgency_escalation": "None",
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["status"] == "OPTIMAL"
    comp = data["simulation_comparison"]
    assert comp["baseline_summary"]["total_requested"] == comp["simulated_summary"]["total_requested"] == 200.0
    assert comp["baseline_summary"]["total_allocated"] == comp["simulated_summary"]["total_allocated"] == 200.0
    assert comp["baseline_summary"]["total_transport_cost"] == comp["simulated_summary"]["total_transport_cost"]
    assert len(comp["unit_breakdowns"]) == 2


def test_simulation_50pct_demand_increase(client, db_session):
    _seed_scenario_data(db_session, "sim_dem50")
    resp = client.post(
        "/api/optimization/simulate?scenario_id=sim_dem50",
        json={"scenario_name": "Demand +50%", "demand_increase_pct": 50},
    )
    assert resp.status_code == 201
    comp = resp.json()["simulation_comparison"]
    assert comp["baseline_summary"]["total_requested"] == 200.0
    assert comp["simulated_summary"]["total_requested"] == 300.0
    assert comp["simulated_summary"]["total_unmet"] == 100.0


def test_simulation_40pct_inventory_reduction(client, db_session):
    _seed_scenario_data(db_session, "sim_inv40")
    resp = client.post(
        "/api/optimization/simulate?scenario_id=sim_inv40",
        json={"scenario_name": "Stock -40%", "inventory_reduction_pct": 40},
    )
    assert resp.status_code == 201
    comp = resp.json()["simulation_comparison"]
    assert comp["baseline_summary"]["total_available_stock"] == 200.0
    assert comp["simulated_summary"]["total_available_stock"] == 120.0
    assert comp["simulated_summary"]["total_allocated"] == 120.0
    assert comp["simulated_summary"]["total_unmet"] == 80.0


def test_simulation_transport_cost_increase(client, db_session):
    _seed_scenario_data(db_session, "sim_cost20")
    resp = client.post(
        "/api/optimization/simulate?scenario_id=sim_cost20",
        json={"scenario_name": "Cost +20%", "transport_cost_increase_pct": 20},
    )
    assert resp.status_code == 201
    comp = resp.json()["simulation_comparison"]
    assert comp["simulated_summary"]["total_transport_cost"] == round(
        comp["baseline_summary"]["total_transport_cost"] * 1.20, 2
    )


def test_simulation_combined_and_urgency_escalation(client, db_session):
    _seed_scenario_data(db_session, "sim_combo")
    resp = client.post(
        "/api/optimization/simulate?scenario_id=sim_combo",
        json={
            "scenario_name": "Combined Crisis",
            "demand_increase_pct": 25,
            "inventory_reduction_pct": 20,
            "transport_cost_increase_pct": 10,
            "urgency_escalation": "High to Critical",
        },
    )
    assert resp.status_code == 201
    comp = resp.json()["simulation_comparison"]
    assert comp["simulated_summary"]["total_requested"] == 250.0
    assert comp["simulated_summary"]["total_available_stock"] == 160.0
    # Low Village had High food demand -> escalated to Critical
    low_v = [v for v in comp["village_comparisons"] if "Low Village" in v["village_name"]][0]
    assert low_v["simulated_urgency"] == "Critical"
    assert len(comp["warehouse_comparisons"]) == 2


def test_simulation_critical_demand_prioritization_and_unmet_and_fairness(client, db_session):
    _seed_scenario_data(db_session, "sim_prio")
    # 50% inventory reduction leaves 50 Litres of Water vs 60 Critical + 40 Low
    resp = client.post(
        "/api/optimization/simulate?scenario_id=sim_prio",
        json={"scenario_name": "Scarcity Priority", "inventory_reduction_pct": 50},
    )
    assert resp.status_code == 201
    data = resp.json()
    comp = data["simulation_comparison"]
    # Critical village must get Water before Low village
    water_demands = [d for d in data["demand_fulfilment"] if "Water" in d["supply_name"]]
    crit_water = [d for d in water_demands if d["urgency_level"] == "Critical"][0]
    low_water = [d for d in water_demands if d["urgency_level"] == "Low"][0]
    assert crit_water["allocated_quantity"] == 50.0
    assert low_water["allocated_quantity"] == 0.0
    # Unmet demand & fairness
    assert comp["simulated_summary"]["total_unmet"] == round(
        comp["simulated_summary"]["total_requested"] - comp["simulated_summary"]["total_allocated"], 2
    )
    assert 0.0 <= comp["simulated_summary"]["gini_coefficient"] <= 1.0
    assert comp["simulated_summary"]["disparity_gap_pct"] >= 0.0


def test_simulation_history_and_db_unchanged_and_isolation(client, db_session):
    _seed_scenario_data(db_session, "sim_hist_a")
    _seed_scenario_data(db_session, "sim_hist_b")

    resp = client.post(
        "/api/optimization/simulate?scenario_id=sim_hist_a",
        json={
            "scenario_name": "Saved What-If A",
            "demand_increase_pct": 50,
            "inventory_reduction_pct": 30,
            "transport_cost_increase_pct": 10,
            "urgency_escalation": "Medium to High",
        },
    )
    assert resp.status_code == 201
    run_id = resp.json()["run_id"]

    # 1. Verify real DB inventory and demand remain untouched
    invs = db_session.query(WarehouseInventory).filter(WarehouseInventory.scenario_id == "sim_hist_a").all()
    assert sum(i.available_quantity for i in invs) == 200.0
    dems = db_session.query(VillageDemand).filter(VillageDemand.scenario_id == "sim_hist_a").all()
    assert sum(d.required_quantity for d in dems) == 200.0

    # 2. Verify simulation history & inspect endpoint
    hist_a = client.get("/api/optimization/runs?scenario_id=sim_hist_a&is_scenario=true").json()
    assert len(hist_a) == 1
    assert hist_a[0]["scenario_name"] == "Saved What-If A"
    assert hist_a[0]["simulation_parameters"]["demand_increase_pct"] == 50.0

    inspect_resp = client.get(f"/api/optimization/runs/{run_id}").json()
    assert inspect_resp["simulation_comparison"]["simulated_summary"]["total_requested"] == 300.0

    # 3. Verify scenario isolation
    hist_b = client.get("/api/optimization/runs?scenario_id=sim_hist_b&is_scenario=true").json()
    assert len(hist_b) == 0


def test_simulation_zero_inventory_and_zero_demand(client, db_session):
    entities = _seed_scenario_data(db_session, "sim_zero")
    # Zero inventory via 100% reduction
    resp_zero_inv = client.post(
        "/api/optimization/simulate?scenario_id=sim_zero",
        json={"scenario_name": "Zero Stock", "inventory_reduction_pct": 100},
    )
    assert resp_zero_inv.status_code == 201
    data_zi = resp_zero_inv.json()
    assert data_zi["total_allocated"] == 0.0
    assert data_zi["overall_fulfilment_pct"] == 0.0

    # Zero demand via demand_overrides
    resp_zero_dem = client.post(
        "/api/optimization/simulate?scenario_id=sim_zero",
        json={
            "scenario_name": "Zero Demand",
            "demand_overrides": [
                {"village_id": entities["v1"].id, "supply_id": entities["s1"].id, "required_quantity": 0.0},
                {"village_id": entities["v2"].id, "supply_id": entities["s1"].id, "required_quantity": 0.0},
                {"village_id": entities["v1"].id, "supply_id": entities["s2"].id, "required_quantity": 0.0},
                {"village_id": entities["v2"].id, "supply_id": entities["s2"].id, "required_quantity": 0.0},
            ],
        },
    )
    assert resp_zero_dem.status_code == 201
    assert resp_zero_dem.json()["total_requested"] == 0.0
    assert resp_zero_dem.json()["total_allocated"] == 0.0


def test_simulation_infeasible_and_timeout_handling(client, db_session):
    entities = _seed_scenario_data(db_session, "sim_infeas")

    # Mock solver returning NO_SOLUTION (e.g. solver timeout) or INFEASIBLE — must NOT report OPTIMAL
    fake_timeout_response = OptimizationSolveResponse(
        run_id="scen_timeout_test",
        status="NO_SOLUTION",
        solver_name="Google OR-Tools CBC MILP",
        solver_status_message="Solver timed out before finding a feasible solution.",
        solver_time_ms=10000.0,
        created_at=datetime.now(timezone.utc),
        total_requested=200.0,
        total_allocated=0.0,
        total_unmet=200.0,
        total_transport_cost=0.0,
        overall_fulfilment_pct=0.0,
        critical_fulfilment_pct=0.0,
        is_scenario=True,
        scenario_name="Timeout Test",
        allocations=[],
        demand_fulfilment=[],
        stock_usage=[],
        fairness=FairnessMetrics(
            village_fulfilments=[],
            average_fulfilment_pct=0.0,
            min_fulfilment_pct=0.0,
            max_fulfilment_pct=0.0,
            disparity_gap_pct=0.0,
            urgency_breakdown={
                "Critical": UrgencyTierMetric(
                    urgency_level="Critical",
                    demanded=0,
                    allocated=0,
                    unmet=0,
                    fulfilment_pct=0,
                )
            },
        ),
    )

    with patch("app.services.optimization_service.ReliefOptimizationSolver.solve", return_value=fake_timeout_response):
        resp = client.post(
            "/api/optimization/simulate?scenario_id=sim_infeas",
            json={"scenario_name": "Timeout Test"},
        )
        assert resp.status_code == 201
        assert resp.json()["status"] == "NO_SOLUTION"
        assert resp.json()["status"] != "OPTIMAL"

    # Missing transport cost route -> 400 validation error
    db_session.query(TransportationCost).filter(
        TransportationCost.scenario_id == "sim_infeas",
        TransportationCost.warehouse_id == entities["wh1"].id,
    ).delete()
    db_session.flush()
    resp_missing_cost = client.post(
        "/api/optimization/simulate?scenario_id=sim_infeas",
        json={"scenario_name": "Missing Route"},
    )
    assert resp_missing_cost.status_code == 400
