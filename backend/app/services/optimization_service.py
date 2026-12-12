"""High-level optimization service reading database state, invoking solver, and persisting results."""

import copy
import uuid
from datetime import datetime, timezone
from typing import List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import func
from fastapi import HTTPException, status

from app.models.warehouse import Warehouse
from app.models.village import AffectedVillage
from app.models.supply import ReliefSupply
from app.models.inventory import WarehouseInventory
from app.models.demand import VillageDemand
from app.models.transport_cost import TransportationCost
from app.models.alert import EmergencyAlert
from app.models.disaster_intelligence import DisasterEvent
from app.models.optimization import (
    OptimizationRun,
    OptimizationAllocation,
    OptimizationUnmetDemand,
)
from app.schemas.optimization import (
    OptimizationOverviewResponse,
    OptimizationSolveResponse,
    OptimizationRunSummary,
    ScenarioSimulateRequest,
    ScenarioComparisonResponse,
    AllocationDetail,
    DemandFulfilmentDetail,
    WarehouseStockUsageDetail,
    FairnessMetrics,
    VillageFairnessItem,
    UrgencyTierMetric,
    SimulationMetricsSnapshot,
    SimulationVillageComparison,
    SimulationWarehouseComparison,
    SimulationUnitBreakdown,
    SimulationComparisonData,
)
from app.services.solver_service import ReliefOptimizationSolver
from app.services.analytics_service import _is_valid_coordinate


def get_optimization_overview(db: Session, scenario_id: str = "original") -> OptimizationOverviewResponse:
    """Audit system readiness before solver execution for a scenario, excluding locations with invalid coordinates."""
    all_active_wh = (
        db.query(Warehouse)
        .filter(Warehouse.scenario_id == scenario_id, Warehouse.is_active == True)
        .all()
    )
    valid_whs = [w for w in all_active_wh if _is_valid_coordinate(w.latitude, w.longitude)]
    valid_wh_ids = {w.id for w in valid_whs}
    invalid_whs = [w for w in all_active_wh if not _is_valid_coordinate(w.latitude, w.longitude)]

    all_active_vil = (
        db.query(AffectedVillage)
        .filter(AffectedVillage.scenario_id == scenario_id, AffectedVillage.is_active == True)
        .all()
    )
    valid_vils = [v for v in all_active_vil if _is_valid_coordinate(v.latitude, v.longitude)]
    valid_vil_ids = {v.id for v in valid_vils}
    invalid_vils = [v for v in all_active_vil if not _is_valid_coordinate(v.latitude, v.longitude)]

    active_wh_count = len(valid_whs)
    active_vil_count = len(valid_vils)
    supply_count = (
        db.query(func.count(ReliefSupply.id))
        .filter(ReliefSupply.scenario_id == scenario_id)
        .scalar()
        or 0
    )

    total_inv = (
        db.query(func.coalesce(func.sum(WarehouseInventory.available_quantity), 0.0))
        .filter(WarehouseInventory.warehouse_id.in_(valid_wh_ids))
        .scalar()
        if valid_wh_ids
        else 0.0
    ) or 0.0

    total_dem = (
        db.query(func.coalesce(func.sum(VillageDemand.required_quantity), 0.0))
        .filter(VillageDemand.village_id.in_(valid_vil_ids))
        .scalar()
        if valid_vil_ids
        else 0.0
    ) or 0.0

    crit_count = (
        db.query(func.count(VillageDemand.id))
        .filter(VillageDemand.village_id.in_(valid_vil_ids), VillageDemand.urgency_level == "Critical")
        .scalar()
        if valid_vil_ids
        else 0
    ) or 0

    total_pairs = active_wh_count * active_vil_count
    configured_costs = (
        db.query(func.count(TransportationCost.id))
        .filter(
            TransportationCost.warehouse_id.in_(valid_wh_ids),
            TransportationCost.village_id.in_(valid_vil_ids),
        )
        .scalar()
        if valid_wh_ids and valid_vil_ids
        else 0
    ) or 0
    missing_costs = max(0, total_pairs - configured_costs)

    notes = []
    is_ready = True

    if invalid_vils:
        notes.append(
            f"{len(invalid_vils)} active village(s) ({', '.join(v.name for v in invalid_vils)}) "
            f"have coordinates outside the operational region and are excluded from allocation calculations."
        )
    if invalid_whs:
        notes.append(
            f"{len(invalid_whs)} active warehouse(s) ({', '.join(w.name for w in invalid_whs)}) "
            f"have coordinates outside the operational region and are excluded from allocation calculations."
        )

    if active_wh_count == 0:
        notes.append("No active warehouses with valid coordinates registered.")
        is_ready = False
    if active_vil_count == 0:
        notes.append("No active affected villages with valid coordinates registered.")
        is_ready = False
    if total_dem == 0 and active_vil_count > 0:
        notes.append("No recorded relief demands found for valid villages.")
        is_ready = False
    if total_inv == 0 and active_wh_count > 0:
        notes.append("Total available inventory is 0. Solver can run, but all demands will be unmet.")
    if missing_costs > 0 and total_pairs > 0:
        notes.append(f"{missing_costs} of {total_pairs} transportation cost routes are unconfigured.")
        is_ready = False

    if is_ready:
        notes.append("System is fully ready to generate an optimal relief allocation plan.")

    active_alerts = (
        db.query(EmergencyAlert)
        .filter(
            EmergencyAlert.scenario_id == scenario_id,
            EmergencyAlert.status == "Active",
            EmergencyAlert.village_id.in_(valid_vil_ids) if valid_vil_ids else False,
        )
        .all()
    ) if valid_vil_ids else []
    alert_villages_count = len({a.village_id for a in active_alerts if a.village_id is not None})
    if active_alerts:
        notes.append(
            f"{len(active_alerts)} active system-generated risk alert(s) across {alert_villages_count} village(s) "
            "will be factored into optimization priority."
        )

    return OptimizationOverviewResponse(
        total_available_inventory=round(total_inv, 2),
        total_recorded_demand=round(total_dem, 2),
        active_warehouses_count=active_wh_count,
        active_villages_count=active_vil_count,
        supply_types_count=supply_count,
        critical_demands_count=crit_count,
        total_pairs_count=total_pairs,
        configured_costs_count=configured_costs,
        missing_costs_count=missing_costs,
        is_ready_to_solve=is_ready,
        readiness_notes=notes,
        active_alerts_count=len(active_alerts),
        alert_affected_villages_count=alert_villages_count,
    )


def _load_solver_inputs(db: Session, scenario_id: str = "original"):
    """Load and format active entities, inventories, demands, and costs for a scenario, excluding invalid locations."""
    valid_warehouses = [
        {"id": w.id, "name": w.name, "latitude": w.latitude, "longitude": w.longitude}
        for w in db.query(Warehouse)
        .filter(Warehouse.scenario_id == scenario_id, Warehouse.is_active == True)
        .all()
        if _is_valid_coordinate(w.latitude, w.longitude)
    ]
    valid_villages = [
        {"id": v.id, "name": v.name, "district": v.district, "population": v.population}
        for v in db.query(AffectedVillage)
        .filter(AffectedVillage.scenario_id == scenario_id, AffectedVillage.is_active == True)
        .all()
        if _is_valid_coordinate(v.latitude, v.longitude)
    ]
    valid_wh_ids = {w["id"] for w in valid_warehouses}
    valid_vil_ids = {v["id"] for v in valid_villages}

    supplies = [
        {"id": s.id, "name": s.name, "category": s.category, "unit": s.unit}
        for s in db.query(ReliefSupply).filter(ReliefSupply.scenario_id == scenario_id).all()
    ]

    inv_records = (
        db.query(WarehouseInventory)
        .filter(WarehouseInventory.scenario_id == scenario_id)
        .all()
    )
    inventories = {
        (inv.warehouse_id, inv.supply_id): float(inv.available_quantity)
        for inv in inv_records
        if inv.warehouse_id in valid_wh_ids
    }

    dem_records = (
        db.query(VillageDemand)
        .filter(VillageDemand.scenario_id == scenario_id)
        .all()
    )
    demands = [
        {
            "village_id": d.village_id,
            "supply_id": d.supply_id,
            "required_quantity": float(d.required_quantity),
            "urgency_level": d.urgency_level,
        }
        for d in dem_records
        if d.village_id in valid_vil_ids
    ]

    cost_records = (
        db.query(TransportationCost)
        .filter(TransportationCost.scenario_id == scenario_id)
        .all()
    )
    costs = {
        (c.warehouse_id, c.village_id): float(c.cost_per_unit)
        for c in cost_records
        if c.warehouse_id in valid_wh_ids and c.village_id in valid_vil_ids
    }

    return valid_warehouses, valid_villages, supplies, inventories, demands, costs


def _load_active_village_alerts(db: Session, scenario_id: str, valid_vil_ids: set) -> dict:
    """Aggregate highest active system-generated alert severity per village (excluding Acknowledged/Resolved and unverified satellite detections)."""
    if not valid_vil_ids:
        return {}
    rank = {"Low": 1, "Moderate": 2, "High": 3, "Critical": 4}
    eligible_verifications = {
        "Official Government Warning",
        "Confirmed Disaster Impact Report",
        "Field-Verified Disaster Report",
    }

    active_alerts = (
        db.query(EmergencyAlert)
        .filter(
            EmergencyAlert.scenario_id == scenario_id,
            EmergencyAlert.status == "Active",
            EmergencyAlert.village_id.in_(valid_vil_ids),
        )
        .all()
    )
    linked_event_ids = [a.disaster_event_id for a in active_alerts if a.disaster_event_id is not None]
    linked_events_map = (
        {
            e.id: e
            for e in db.query(DisasterEvent).filter(DisasterEvent.id.in_(linked_event_ids)).all()
        }
        if linked_event_ids
        else {}
    )

    grouped: dict = {}
    seen_event_ids = set()
    for alert in active_alerts:
        vid = alert.village_id
        if vid is None:
            continue
        if alert.disaster_event_id is not None:
            linked_evt = linked_events_map.get(alert.disaster_event_id)
            if linked_evt and (
                linked_evt.verification_status not in eligible_verifications
                or linked_evt.event_status in ("Closed", "Cancelled")
            ):
                continue
            seen_event_ids.add(alert.disaster_event_id)

        label = (
            f"{alert.disaster_type} [{alert.data_source}]"
            if alert.disaster_event_id is not None
            else alert.disaster_type
        )
        if vid not in grouped:
            grouped[vid] = {
                "highest_severity": alert.severity,
                "alert_types": [label],
                "alert_count": 1,
            }
        else:
            grouped[vid]["alert_count"] += 1
            if label not in grouped[vid]["alert_types"]:
                grouped[vid]["alert_types"].append(label)
            if rank.get(alert.severity, 0) > rank.get(grouped[vid]["highest_severity"], 0):
                grouped[vid]["highest_severity"] = alert.severity

    # Also evaluate any eligible active DisasterEvent matched to a village even if not yet linked via alert
    eligible_events = (
        db.query(DisasterEvent)
        .filter(
            DisasterEvent.scenario_id == scenario_id,
            DisasterEvent.matched_village_id.in_(valid_vil_ids),
            DisasterEvent.event_status.in_(["Active", "Updated"]),
            DisasterEvent.verification_status.in_(list(eligible_verifications)),
        )
        .all()
    )
    for evt in eligible_events:
        if evt.id in seen_event_ids:
            continue
        vid = evt.matched_village_id
        sev = evt.severity if evt.severity in rank else "Moderate"
        label = f"{evt.disaster_type} [{evt.source_name}]"
        if vid not in grouped:
            grouped[vid] = {
                "highest_severity": sev,
                "alert_types": [label],
                "alert_count": 1,
            }
        else:
            grouped[vid]["alert_count"] += 1
            if label not in grouped[vid]["alert_types"]:
                grouped[vid]["alert_types"].append(label)
            if rank.get(sev, 0) > rank.get(grouped[vid]["highest_severity"], 0):
                grouped[vid]["highest_severity"] = sev

    return grouped


def solve_and_persist(
    db: Session,
    scenario_name: Optional[str] = None,
    is_scenario: bool = False,
    scenario_id: str = "original",
) -> OptimizationSolveResponse:
    """Run Google OR-Tools solver on current PostgreSQL state for a scenario and persist the run.
    
    IMPORTANT: Generates recommendations only. Does NOT modify warehouse_inventories.
    """
    warehouses, villages, supplies, inventories, demands, costs = _load_solver_inputs(
        db, scenario_id=scenario_id
    )
    village_alerts = _load_active_village_alerts(
        db, scenario_id=scenario_id, valid_vil_ids={v["id"] for v in villages}
    )

    solver = ReliefOptimizationSolver(
        warehouses=warehouses,
        villages=villages,
        supplies=supplies,
        inventories=inventories,
        demands=demands,
        costs=costs,
        scenario_name=scenario_name,
        is_scenario=is_scenario,
        village_alerts=village_alerts,
    )

    valid, err_msg = solver.validate_inputs()
    if not valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=err_msg,
        )

    # Generate unique run ID
    timestamp_str = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    rand_suffix = uuid.uuid4().hex[:6]
    prefix = "scen" if is_scenario else "run"
    run_id = f"{prefix}_{timestamp_str}_{rand_suffix}"

    result = solver.solve(run_id=run_id)

    # Persist run and allocations in PostgreSQL
    run_model = OptimizationRun(
        scenario_id=scenario_id,
        run_id=result.run_id,
        status=result.status,
        total_requested=result.total_requested,
        total_allocated=result.total_allocated,
        total_unmet=result.total_unmet,
        total_transport_cost=result.total_transport_cost,
        overall_fulfilment_pct=result.overall_fulfilment_pct,
        critical_fulfilment_pct=result.critical_fulfilment_pct,
        is_scenario=result.is_scenario,
        scenario_name=result.scenario_name,
        solver_name=result.solver_name,
        solver_status_message=result.solver_status_message,
        solver_time_ms=result.solver_time_ms,
        summary_metrics=result.model_dump(mode="json"),
        input_snapshot={
            "warehouses_count": len(warehouses),
            "villages_count": len(villages),
            "supplies_count": len(supplies),
            "total_inventory": sum(inventories.values()),
            "total_demand": sum(d["required_quantity"] for d in demands),
        },
    )
    db.add(run_model)
    db.flush()

    # Save detailed allocations
    for alloc in result.allocations:
        db.add(
            OptimizationAllocation(
                run_id=run_model.id,
                warehouse_id=alloc.warehouse_id,
                village_id=alloc.village_id,
                supply_id=alloc.supply_id,
                warehouse_name=alloc.warehouse_name,
                village_name=alloc.village_name,
                supply_name=alloc.supply_name,
                supply_category=alloc.supply_category,
                supply_unit=alloc.supply_unit,
                allocated_quantity=alloc.allocated_quantity,
                unit_transport_cost=alloc.unit_transport_cost,
                total_transport_cost=alloc.total_transport_cost,
            )
        )

    # Save detailed unmet demands
    for dem in result.demand_fulfilment:
        db.add(
            OptimizationUnmetDemand(
                run_id=run_model.id,
                village_id=dem.village_id,
                village_name=dem.village_name,
                supply_id=dem.supply_id,
                supply_name=dem.supply_name,
                required_quantity=dem.required_quantity,
                allocated_quantity=dem.allocated_quantity,
                unmet_quantity=dem.unmet_quantity,
                urgency_level=dem.urgency_level,
                fulfilment_pct=dem.fulfilment_pct,
            )
        )

    db.commit()
    db.refresh(run_model)

    result.id = run_model.id
    return result


URGENCY_SORT_ORDER = {"Critical": 4, "High": 3, "Medium": 2, "Low": 1}


def _highest_urgency(urgencies: List[str]) -> str:
    if not urgencies:
        return "Medium"
    return max(urgencies, key=lambda u: URGENCY_SORT_ORDER.get(u, 0))


def _snapshot_from_result(
    res: OptimizationSolveResponse, total_available_stock: float
) -> SimulationMetricsSnapshot:
    return SimulationMetricsSnapshot(
        total_requested=round(res.total_requested, 2),
        total_available_stock=round(total_available_stock, 2),
        total_allocated=round(res.total_allocated, 2),
        total_unmet=round(res.total_unmet, 2),
        overall_fulfilment_pct=round(res.overall_fulfilment_pct, 2),
        critical_fulfilment_pct=round(res.critical_fulfilment_pct, 2),
        total_transport_cost=round(res.total_transport_cost, 2),
        average_fulfilment_pct=round(res.fairness.average_fulfilment_pct, 2),
        gini_coefficient=round(res.fairness.gini_coefficient, 4),
        disparity_gap_pct=round(res.fairness.disparity_gap_pct, 2),
    )


def _build_simulation_comparison(
    warehouses: List[dict],
    villages: List[dict],
    supplies: List[dict],
    orig_inventories: dict,
    sim_inventories: dict,
    orig_demands: List[dict],
    sim_demands: List[dict],
    baseline_result: OptimizationSolveResponse,
    sim_result: OptimizationSolveResponse,
    simulation_parameters: dict,
) -> SimulationComparisonData:
    """Build baseline vs simulated comparison without mutating database state."""
    wh_map = {w["id"]: w for w in warehouses}
    vil_map = {v["id"]: v for v in villages}
    sup_map = {s["id"]: s for s in supplies}

    orig_total_stock = sum(float(v) for v in orig_inventories.values())
    sim_total_stock = sum(float(v) for v in sim_inventories.values())

    # Village-level comparison
    base_by_vil: dict = {}
    for d in baseline_result.demand_fulfilment:
        entry = base_by_vil.setdefault(
            d.village_id,
            {"demand": 0.0, "allocated": 0.0, "urgencies": []},
        )
        entry["demand"] += float(d.required_quantity)
        entry["allocated"] += float(d.allocated_quantity)
        entry["urgencies"].append(d.urgency_level)

    sim_by_vil: dict = {}
    for d in sim_result.demand_fulfilment:
        entry = sim_by_vil.setdefault(
            d.village_id,
            {
                "name": d.village_name,
                "demand": 0.0,
                "allocated": 0.0,
                "unmet": 0.0,
                "urgencies": [],
                "has_unmet_critical": False,
            },
        )
        entry["demand"] += float(d.required_quantity)
        entry["allocated"] += float(d.allocated_quantity)
        entry["unmet"] += float(d.unmet_quantity)
        entry["urgencies"].append(d.urgency_level)
        if d.urgency_level == "Critical" and float(d.unmet_quantity) > 1e-6:
            entry["has_unmet_critical"] = True

    village_comparisons: List[SimulationVillageComparison] = []
    all_vil_ids = sorted(set(base_by_vil.keys()) | set(sim_by_vil.keys()))
    for vid in all_vil_ids:
        b = base_by_vil.get(vid, {"demand": 0.0, "allocated": 0.0, "urgencies": []})
        s = sim_by_vil.get(
            vid,
            {
                "name": vil_map.get(vid, {}).get("name", f"Village {vid}"),
                "demand": 0.0,
                "allocated": 0.0,
                "unmet": 0.0,
                "urgencies": [],
                "has_unmet_critical": False,
            },
        )
        sim_dem_val = round(s["demand"], 2)
        sim_alloc_val = round(s["allocated"], 2)
        ful_pct = round((sim_alloc_val / sim_dem_val * 100.0) if sim_dem_val > 0 else 100.0, 2)
        village_comparisons.append(
            SimulationVillageComparison(
                village_id=vid,
                village_name=vil_map.get(vid, {}).get("name", s["name"]),
                village_district=vil_map.get(vid, {}).get("district"),
                original_demand=round(b["demand"], 2),
                simulated_demand=sim_dem_val,
                original_allocated=round(b["allocated"], 2),
                simulated_allocated=sim_alloc_val,
                unmet_demand=round(s["unmet"], 2),
                fulfilment_pct=ful_pct,
                original_urgency=_highest_urgency(b["urgencies"]),
                simulated_urgency=_highest_urgency(s["urgencies"]),
                has_unmet_critical=bool(s["has_unmet_critical"]),
            )
        )

    # Warehouse-level comparison
    stock_usage_map = {(su.warehouse_id, su.supply_id): su for su in sim_result.stock_usage}
    all_wh_sup_keys = sorted(
        set(orig_inventories.keys()) | set(sim_inventories.keys()) | set(stock_usage_map.keys())
    )
    warehouse_comparisons: List[SimulationWarehouseComparison] = []
    for wh_id, sup_id in all_wh_sup_keys:
        orig_qty = float(orig_inventories.get((wh_id, sup_id), 0.0))
        sim_qty = float(sim_inventories.get((wh_id, sup_id), 0.0))
        su = stock_usage_map.get((wh_id, sup_id))
        dispatched = float(su.allocated_quantity) if su else 0.0
        remaining = float(su.remaining_stock) if su else max(0.0, sim_qty - dispatched)
        wh_info = wh_map.get(wh_id, {})
        sup_info = sup_map.get(sup_id, {})
        warehouse_comparisons.append(
            SimulationWarehouseComparison(
                warehouse_id=wh_id,
                warehouse_name=wh_info.get("name", su.warehouse_name if su else f"Warehouse {wh_id}"),
                supply_id=sup_id,
                supply_name=sup_info.get("name", su.supply_name if su else f"Supply {sup_id}"),
                supply_unit=sup_info.get("unit", su.supply_unit if su else "Units"),
                original_stock=round(orig_qty, 2),
                simulated_stock=round(sim_qty, 2),
                simulated_dispatched=round(dispatched, 2),
                remaining_simulated_stock=round(remaining, 2),
            )
        )

    # Per-unit breakdown so unlike units (Litres, Kits, Packs) are not combined misleadingly
    unit_map: dict = {}
    def _ensure_unit(u: str) -> dict:
        return unit_map.setdefault(
            u,
            {
                "original_demand": 0.0,
                "simulated_demand": 0.0,
                "original_stock": 0.0,
                "simulated_stock": 0.0,
                "simulated_allocated": 0.0,
                "simulated_unmet": 0.0,
            },
        )

    for d in orig_demands:
        u = sup_map.get(d["supply_id"], {}).get("unit", "Units")
        _ensure_unit(u)["original_demand"] += float(d["required_quantity"])
    for d in sim_demands:
        u = sup_map.get(d["supply_id"], {}).get("unit", "Units")
        _ensure_unit(u)["simulated_demand"] += float(d["required_quantity"])
    for (_, sup_id), qty in orig_inventories.items():
        u = sup_map.get(sup_id, {}).get("unit", "Units")
        _ensure_unit(u)["original_stock"] += float(qty)
    for (_, sup_id), qty in sim_inventories.items():
        u = sup_map.get(sup_id, {}).get("unit", "Units")
        _ensure_unit(u)["simulated_stock"] += float(qty)
    for d in sim_result.demand_fulfilment:
        u = sup_map.get(d.supply_id, {}).get("unit", "Units")
        entry = _ensure_unit(u)
        entry["simulated_allocated"] += float(d.allocated_quantity)
        entry["simulated_unmet"] += float(d.unmet_quantity)

    unit_breakdowns = [
        SimulationUnitBreakdown(
            supply_unit=u,
            original_demand=round(vals["original_demand"], 2),
            simulated_demand=round(vals["simulated_demand"], 2),
            original_stock=round(vals["original_stock"], 2),
            simulated_stock=round(vals["simulated_stock"], 2),
            simulated_allocated=round(vals["simulated_allocated"], 2),
            simulated_unmet=round(vals["simulated_unmet"], 2),
        )
        for u, vals in sorted(unit_map.items())
    ]

    return SimulationComparisonData(
        simulation_parameters=simulation_parameters,
        baseline_summary=_snapshot_from_result(baseline_result, orig_total_stock),
        simulated_summary=_snapshot_from_result(sim_result, sim_total_stock),
        village_comparisons=village_comparisons,
        warehouse_comparisons=warehouse_comparisons,
        unit_breakdowns=unit_breakdowns,
    )


def simulate_scenario(
    db: Session, request: ScenarioSimulateRequest, scenario_id: str = "original"
) -> OptimizationSolveResponse:
    """Run a What-If scenario with temporary overrides without mutating database records."""
    warehouses, villages, supplies, inventories, demands, costs = _load_solver_inputs(
        db, scenario_id=scenario_id
    )
    village_alerts = _load_active_village_alerts(
        db, scenario_id=scenario_id, valid_vil_ids={v["id"] for v in villages}
    )

    # Keep untouched deep copies for baseline vs simulated comparison
    orig_inventories = copy.deepcopy(inventories)
    orig_demands = copy.deepcopy(demands)
    orig_costs = copy.deepcopy(costs)

    baseline_solver = ReliefOptimizationSolver(
        warehouses=warehouses,
        villages=villages,
        supplies=supplies,
        inventories=orig_inventories,
        demands=orig_demands,
        costs=orig_costs,
        scenario_name="Baseline",
        is_scenario=False,
        village_alerts=village_alerts,
    )
    valid_base, err_base = baseline_solver.validate_inputs()
    if not valid_base:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=err_base,
        )
    baseline_result = baseline_solver.solve(run_id="baseline_preview")

    # Apply percentage multipliers and urgency escalation on temporary copies
    demand_increase_pct = float(request.demand_increase_pct or 0.0)
    inventory_reduction_pct = float(request.inventory_reduction_pct or 0.0)
    transport_cost_increase_pct = float(request.transport_cost_increase_pct or 0.0)
    urgency_escalation = request.urgency_escalation or "None"

    demand_mult = 1.0 + (demand_increase_pct / 100.0)
    inv_mult = max(0.0, 1.0 - (inventory_reduction_pct / 100.0))
    cost_mult = 1.0 + (transport_cost_increase_pct / 100.0)

    if inventory_reduction_pct > 0.0:
        for key in list(inventories.keys()):
            inventories[key] = round(float(inventories[key]) * inv_mult, 2)

    for d in demands:
        if demand_increase_pct > 0.0:
            d["required_quantity"] = round(float(d["required_quantity"]) * demand_mult, 2)
        if urgency_escalation == "Medium to High" and d.get("urgency_level") == "Medium":
            d["urgency_level"] = "High"
        elif urgency_escalation == "High to Critical" and d.get("urgency_level") == "High":
            d["urgency_level"] = "Critical"

    if transport_cost_increase_pct > 0.0:
        for key in list(costs.keys()):
            costs[key] = round(float(costs[key]) * cost_mult, 2)

    # Apply explicit inventory overrides
    if request.inventory_overrides:
        for ovr in request.inventory_overrides:
            inventories[(ovr.warehouse_id, ovr.supply_id)] = float(ovr.available_quantity)

    # Apply explicit demand overrides
    if request.demand_overrides:
        demand_map = {(d["village_id"], d["supply_id"]): d for d in demands}
        for ovr in request.demand_overrides:
            key = (ovr.village_id, ovr.supply_id)
            if key in demand_map:
                demand_map[key]["required_quantity"] = float(ovr.required_quantity)
                if ovr.urgency_level:
                    demand_map[key]["urgency_level"] = ovr.urgency_level
            else:
                demands.append(
                    {
                        "village_id": ovr.village_id,
                        "supply_id": ovr.supply_id,
                        "required_quantity": float(ovr.required_quantity),
                        "urgency_level": ovr.urgency_level or "Medium",
                    }
                )

    # Apply explicit cost overrides
    if request.cost_overrides:
        for ovr in request.cost_overrides:
            costs[(ovr.warehouse_id, ovr.village_id)] = float(ovr.cost_per_unit)

    solver = ReliefOptimizationSolver(
        warehouses=warehouses,
        villages=villages,
        supplies=supplies,
        inventories=inventories,
        demands=demands,
        costs=costs,
        scenario_name=request.scenario_name or "What-If Simulation",
        is_scenario=True,
        village_alerts=village_alerts,
    )

    valid, err_msg = solver.validate_inputs()
    if not valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=err_msg,
        )

    timestamp_str = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    run_id = f"scen_{timestamp_str}_{uuid.uuid4().hex[:6]}"

    result = solver.solve(run_id=run_id)

    simulation_parameters = {
        "demand_increase_pct": demand_increase_pct,
        "inventory_reduction_pct": inventory_reduction_pct,
        "transport_cost_increase_pct": transport_cost_increase_pct,
        "urgency_escalation": urgency_escalation,
    }
    result.simulation_comparison = _build_simulation_comparison(
        warehouses=warehouses,
        villages=villages,
        supplies=supplies,
        orig_inventories=orig_inventories,
        sim_inventories=inventories,
        orig_demands=orig_demands,
        sim_demands=demands,
        baseline_result=baseline_result,
        sim_result=result,
        simulation_parameters=simulation_parameters,
    )

    # Persist scenario run as historical snapshot
    run_model = OptimizationRun(
        scenario_id=scenario_id,
        run_id=result.run_id,
        status=result.status,
        total_requested=result.total_requested,
        total_allocated=result.total_allocated,
        total_unmet=result.total_unmet,
        total_transport_cost=result.total_transport_cost,
        overall_fulfilment_pct=result.overall_fulfilment_pct,
        critical_fulfilment_pct=result.critical_fulfilment_pct,
        is_scenario=True,
        scenario_name=result.scenario_name,
        solver_name=result.solver_name,
        solver_status_message=result.solver_status_message,
        solver_time_ms=result.solver_time_ms,
        summary_metrics=result.model_dump(mode="json"),
        input_snapshot={
            "is_scenario": True,
            "scenario_name": result.scenario_name,
            "simulation_parameters": simulation_parameters,
            "overrides_applied": {
                "inventory": len(request.inventory_overrides or []),
                "demand": len(request.demand_overrides or []),
                "costs": len(request.cost_overrides or []),
            },
        },
    )
    db.add(run_model)
    db.flush()

    for alloc in result.allocations:
        db.add(
            OptimizationAllocation(
                run_id=run_model.id,
                warehouse_id=alloc.warehouse_id,
                village_id=alloc.village_id,
                supply_id=alloc.supply_id,
                warehouse_name=alloc.warehouse_name,
                village_name=alloc.village_name,
                supply_name=alloc.supply_name,
                supply_category=alloc.supply_category,
                supply_unit=alloc.supply_unit,
                allocated_quantity=alloc.allocated_quantity,
                unit_transport_cost=alloc.unit_transport_cost,
                total_transport_cost=alloc.total_transport_cost,
            )
        )

    for dem in result.demand_fulfilment:
        db.add(
            OptimizationUnmetDemand(
                run_id=run_model.id,
                village_id=dem.village_id,
                village_name=dem.village_name,
                supply_id=dem.supply_id,
                supply_name=dem.supply_name,
                required_quantity=dem.required_quantity,
                allocated_quantity=dem.allocated_quantity,
                unmet_quantity=dem.unmet_quantity,
                urgency_level=dem.urgency_level,
                fulfilment_pct=dem.fulfilment_pct,
            )
        )

    db.commit()
    db.refresh(run_model)

    result.id = run_model.id
    return result


def list_optimization_runs(
    db: Session,
    limit: int = 50,
    is_scenario: Optional[bool] = None,
    scenario_id: str = "original",
) -> List[OptimizationRunSummary]:
    """List historical optimization runs and scenarios for the active scenario."""
    query = db.query(OptimizationRun).filter(OptimizationRun.scenario_id == scenario_id)
    if is_scenario is not None:
        query = query.filter(OptimizationRun.is_scenario == is_scenario)

    records = query.order_by(OptimizationRun.id.desc()).limit(limit).all()
    return [
        OptimizationRunSummary(
            id=r.id,
            run_id=r.run_id,
            status=r.status,
            created_at=r.created_at,
            total_requested=r.total_requested,
            total_allocated=r.total_allocated,
            total_unmet=r.total_unmet,
            total_transport_cost=r.total_transport_cost,
            overall_fulfilment_pct=r.overall_fulfilment_pct,
            critical_fulfilment_pct=r.critical_fulfilment_pct,
            is_scenario=r.is_scenario,
            scenario_name=r.scenario_name,
            solver_time_ms=r.solver_time_ms,
            simulation_parameters=(
                r.input_snapshot.get("simulation_parameters")
                if isinstance(r.input_snapshot, dict)
                else None
            ),
        )
        for r in records
    ]


def get_optimization_run(db: Session, run_id_or_id: str) -> OptimizationSolveResponse:
    """Fetch complete historical optimization result."""
    if run_id_or_id.isdigit():
        run = db.query(OptimizationRun).filter(OptimizationRun.id == int(run_id_or_id)).first()
    else:
        run = db.query(OptimizationRun).filter(OptimizationRun.run_id == run_id_or_id).first()

    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Optimization run '{run_id_or_id}' not found",
        )

    # Reconstruct from summary metrics if available, or fetch relational rows
    if run.summary_metrics:
        data = dict(run.summary_metrics)
        data["id"] = run.id
        return OptimizationSolveResponse(**data)

    # Fallback to rebuilding from relational rows
    alloc_rows = db.query(OptimizationAllocation).filter(OptimizationAllocation.run_id == run.id).all()
    dem_rows = db.query(OptimizationUnmetDemand).filter(OptimizationUnmetDemand.run_id == run.id).all()

    allocations = [
        AllocationDetail(
            warehouse_id=a.warehouse_id,
            warehouse_name=a.warehouse_name,
            village_id=a.village_id,
            village_name=a.village_name,
            supply_id=a.supply_id,
            supply_name=a.supply_name,
            supply_category=a.supply_category,
            supply_unit=a.supply_unit,
            allocated_quantity=a.allocated_quantity,
            unit_transport_cost=a.unit_transport_cost,
            total_transport_cost=a.total_transport_cost,
        )
        for a in alloc_rows
    ]

    demand_fulfilment = [
        DemandFulfilmentDetail(
            village_id=d.village_id,
            village_name=d.village_name,
            supply_id=d.supply_id,
            supply_name=d.supply_name,
            supply_unit="units",
            required_quantity=d.required_quantity,
            allocated_quantity=d.allocated_quantity,
            unmet_quantity=d.unmet_quantity,
            urgency_level=d.urgency_level,
            fulfilment_pct=d.fulfilment_pct,
        )
        for d in dem_rows
    ]

    return OptimizationSolveResponse(
        id=run.id,
        run_id=run.run_id,
        status=run.status,
        solver_name=run.solver_name,
        solver_status_message=run.solver_status_message or "Historical Plan",
        solver_time_ms=run.solver_time_ms,
        created_at=run.created_at,
        total_requested=run.total_requested,
        total_allocated=run.total_allocated,
        total_unmet=run.total_unmet,
        total_transport_cost=run.total_transport_cost,
        overall_fulfilment_pct=run.overall_fulfilment_pct,
        critical_fulfilment_pct=run.critical_fulfilment_pct,
        is_scenario=run.is_scenario,
        scenario_name=run.scenario_name,
        allocations=allocations,
        demand_fulfilment=demand_fulfilment,
        stock_usage=[],
        fairness=FairnessMetrics(
            village_fulfilments=[],
            average_fulfilment_pct=run.overall_fulfilment_pct,
            min_fulfilment_pct=0.0,
            max_fulfilment_pct=100.0,
            disparity_gap_pct=0.0,
            urgency_breakdown={},
        ),
    )


def delete_optimization_run(db: Session, run_id_or_id: str) -> None:
    """Delete an optimization run record."""
    if run_id_or_id.isdigit():
        run = db.query(OptimizationRun).filter(OptimizationRun.id == int(run_id_or_id)).first()
    else:
        run = db.query(OptimizationRun).filter(OptimizationRun.run_id == run_id_or_id).first()

    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Optimization run '{run_id_or_id}' not found",
        )

    db.delete(run)
    db.commit()


def compare_runs(
    db: Session, run_a_id: int, run_b_id: int
) -> ScenarioComparisonResponse:
    """Compare two optimization runs or scenarios side-by-side."""
    run_a = db.query(OptimizationRun).filter(OptimizationRun.id == run_a_id).first()
    run_b = db.query(OptimizationRun).filter(OptimizationRun.id == run_b_id).first()

    if not run_a or not run_b:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="One or both optimization runs for comparison were not found.",
        )

    summary_a = OptimizationRunSummary(
        id=run_a.id,
        run_id=run_a.run_id,
        status=run_a.status,
        created_at=run_a.created_at,
        total_requested=run_a.total_requested,
        total_allocated=run_a.total_allocated,
        total_unmet=run_a.total_unmet,
        total_transport_cost=run_a.total_transport_cost,
        overall_fulfilment_pct=run_a.overall_fulfilment_pct,
        critical_fulfilment_pct=run_a.critical_fulfilment_pct,
        is_scenario=run_a.is_scenario,
        scenario_name=run_a.scenario_name,
        solver_time_ms=run_a.solver_time_ms,
    )

    summary_b = OptimizationRunSummary(
        id=run_b.id,
        run_id=run_b.run_id,
        status=run_b.status,
        created_at=run_b.created_at,
        total_requested=run_b.total_requested,
        total_allocated=run_b.total_allocated,
        total_unmet=run_b.total_unmet,
        total_transport_cost=run_b.total_transport_cost,
        overall_fulfilment_pct=run_b.overall_fulfilment_pct,
        critical_fulfilment_pct=run_b.critical_fulfilment_pct,
        is_scenario=run_b.is_scenario,
        scenario_name=run_b.scenario_name,
        solver_time_ms=run_b.solver_time_ms,
    )

    delta_alloc = round(run_b.total_allocated - run_a.total_allocated, 2)
    delta_unmet = round(run_b.total_unmet - run_a.total_unmet, 2)
    delta_cost = round(run_b.total_transport_cost - run_a.total_transport_cost, 2)
    delta_overall = round(run_b.overall_fulfilment_pct - run_a.overall_fulfilment_pct, 1)
    delta_crit = round(run_b.critical_fulfilment_pct - run_a.critical_fulfilment_pct, 1)

    fairness_a = (run_a.summary_metrics or {}).get("fairness", {})
    fairness_b = (run_b.summary_metrics or {}).get("fairness", {})

    gini_a = float(fairness_a.get("gini_coefficient", 0.0))
    gini_b = float(fairness_b.get("gini_coefficient", 0.0))
    gap_a = float(fairness_a.get("disparity_gap_pct", 0.0))
    gap_b = float(fairness_b.get("disparity_gap_pct", 0.0))
    underserved_a = int(fairness_a.get("underserved_villages_count", 0))
    underserved_b = int(fairness_b.get("underserved_villages_count", 0))

    delta_gini = round(gini_b - gini_a, 3)
    delta_gap = round(gap_b - gap_a, 1)
    delta_underserved = underserved_b - underserved_a
    rating_a = fairness_a.get("fairness_score_rating", "N/A")
    rating_b = fairness_b.get("fairness_score_rating", "N/A")

    fairness_summary = (
        f"Gini coefficient shifted by {delta_gini:+} (from {gini_a:.3f} to {gini_b:.3f}); "
        f"max-min disparity gap changed by {delta_gap:+}%; "
        f"underserved locations count shifted by {delta_underserved:+}. "
        f"Equity rating: '{rating_a}' -> '{rating_b}'."
    )

    narrative = (
        f"Comparing '{run_b.scenario_name or run_b.run_id}' against baseline '{run_a.scenario_name or run_a.run_id}': "
        f"Allocated supplies changed by {delta_alloc:+} units, unmet demand changed by {delta_unmet:+} units, "
        f"and total transportation cost changed by ₹{delta_cost:+}. "
        f"Overall demand fulfilment changed by {delta_overall:+} percentage points. {fairness_summary}"
    )

    return ScenarioComparisonResponse(
        baseline_run=summary_a,
        comparison_run=summary_b,
        delta_allocated=delta_alloc,
        delta_unmet=delta_unmet,
        delta_transport_cost=delta_cost,
        delta_overall_fulfilment_pct=delta_overall,
        delta_critical_fulfilment_pct=delta_crit,
        delta_disparity_gap_pct=delta_gap,
        delta_gini_coefficient=delta_gini,
        delta_underserved_count=delta_underserved,
        baseline_fairness_rating=rating_a,
        comparison_fairness_rating=rating_b,
        fairness_comparison_summary=fairness_summary,
        narrative_summary=narrative,
    )
