"""Google OR-Tools Mathematical Optimization Solver Service for ReliefOpt.

Formulates and solves the multi-commodity, urgency-prioritized, cost-minimizing
emergency supply distribution Mixed-Integer Linear Program (MILP).
"""

import time
from typing import Dict, List, Tuple, Any, Optional
from ortools.linear_solver import pywraplp

from app.schemas.optimization import (
    AllocationDetail,
    DemandFulfilmentDetail,
    WarehouseStockUsageDetail,
    FairnessMetrics,
    VillageFairnessItem,
    UrgencyTierMetric,
    VillagePriorityExplanation,
    OptimizationSolveResponse,
)

DEMAND_PRIORITY_RANK = {"Low": 1, "Medium": 2, "High": 3, "Critical": 4}
ALERT_PRIORITY_RANK = {"Low": 1, "Moderate": 2, "High": 3, "Critical": 4}
RANK_TO_PRIORITY = {1: "Low", 2: "Medium", 3: "High", 4: "Critical"}


class ReliefOptimizationSolver:
    """Operations Research solver orchestrating supply allocations using Google OR-Tools."""

    def __init__(
        self,
        warehouses: List[Dict[str, Any]],
        villages: List[Dict[str, Any]],
        supplies: List[Dict[str, Any]],
        inventories: Dict[Tuple[int, int], float],
        demands: List[Dict[str, Any]],
        costs: Dict[Tuple[int, int], float],
        scenario_name: Optional[str] = None,
        is_scenario: bool = False,
        village_alerts: Optional[Dict[int, Dict[str, Any]]] = None,
    ):
        self.warehouses = warehouses
        self.villages = villages
        self.supplies = supplies
        self.inventories = inventories  # (warehouse_id, supply_id) -> float
        self.demands = demands  # list of {village_id, supply_id, required_quantity, urgency_level}
        self.costs = costs  # (warehouse_id, village_id) -> cost_per_unit
        self.scenario_name = scenario_name
        self.is_scenario = is_scenario
        self.village_alerts = village_alerts or {}

        # Fast lookups
        self.warehouse_map = {w["id"]: w for w in warehouses}
        self.village_map = {v["id"]: v for v in villages}
        self.supply_map = {s["id"]: s for s in supplies}

    def _resolve_effective_priority(
        self, village_id: int, demand_urgency: str
    ) -> Tuple[str, Optional[str], bool, str]:
        """Compute final optimization priority by combining demand urgency with active risk alert severity."""
        alert_info = self.village_alerts.get(village_id)
        if not alert_info or not alert_info.get("highest_severity"):
            return (
                demand_urgency,
                None,
                False,
                "Unchanged (No active system-generated risk alerts)",
            )

        alert_sev = alert_info["highest_severity"]
        alert_types = alert_info.get("alert_types", [])
        types_label = ", ".join(alert_types) if alert_types else "Disaster"

        d_rank = DEMAND_PRIORITY_RANK.get(demand_urgency, 2)
        a_rank = ALERT_PRIORITY_RANK.get(alert_sev, 0)

        if a_rank > d_rank:
            final_prio = RANK_TO_PRIORITY.get(a_rank, demand_urgency)
            return (
                final_prio,
                alert_sev,
                True,
                f"Elevated from {demand_urgency} to {final_prio} due to Active {alert_sev} {types_label} risk alert",
            )

        return (
            demand_urgency,
            alert_sev,
            False,
            f"Maintained at {demand_urgency} (Active {alert_sev} {types_label} alert does not exceed demand urgency)",
        )

    def validate_inputs(self) -> Tuple[bool, Optional[str]]:
        """Validate input consistency and identify missing cost routes."""
        if not self.villages:
            return False, "No active affected villages found in the database."

        if not self.demands:
            return False, "No emergency demands recorded for active villages."

        # Check for missing transportation costs where both warehouse has inventory and village has demand
        active_demand_supplies = {d["supply_id"] for d in self.demands if d["required_quantity"] > 0}
        active_demand_villages = {d["village_id"] for d in self.demands if d["required_quantity"] > 0}

        warehouses_with_stock = {
            wh_id
            for (wh_id, sup_id), qty in self.inventories.items()
            if qty > 0 and sup_id in active_demand_supplies
        }

        missing_routes = []
        for wh_id in warehouses_with_stock:
            for vil_id in active_demand_villages:
                if (wh_id, vil_id) not in self.costs:
                    wh_name = self.warehouse_map.get(wh_id, {}).get("name", f"WH #{wh_id}")
                    vil_name = self.village_map.get(vil_id, {}).get("name", f"Village #{vil_id}")
                    missing_routes.append(f"{wh_name} -> {vil_name}")

        if missing_routes:
            return False, (
                f"Missing transportation cost entries for {len(missing_routes)} route(s): "
                f"{', '.join(missing_routes[:5])}{'...' if len(missing_routes) > 5 else ''}. "
                "Please configure unit costs for these routes before solving."
            )

        return True, None

    def solve(self, run_id: str) -> OptimizationSolveResponse:
        """Build and execute the OR-Tools optimization model."""
        start_time = time.perf_counter()

        # Handle zero available stock edge case gracefully
        total_available_stock = sum(self.inventories.values())
        if total_available_stock <= 0:
            return self._build_zero_allocation_response(
                run_id=run_id,
                status="NO_INVENTORY",
                message="Zero available inventory across all warehouses. 100% of demand unmet.",
                solver_time_ms=(time.perf_counter() - start_time) * 1000,
            )

        # Initialize Google OR-Tools MIP Solver
        solver = pywraplp.Solver.CreateSolver("CBC")
        if not solver:
            solver = pywraplp.Solver.CreateSolver("SCIP")
        if not solver:
            raise RuntimeError("Neither CBC nor SCIP MIP solver is available in Google OR-Tools.")

        # Determine integrality: if all inventories and demands are integers, use discrete IntVar
        is_integer_model = all(
            qty.is_integer() for qty in self.inventories.values()
        ) and all(
            float(d["required_quantity"]).is_integer() for d in self.demands
        )

        # -------------------------------------------------------------
        # Decision Variables:
        # x[w, v, s]: quantity of supply s shipped from warehouse w to village v
        # u[v, s]: unmet demand for supply s at village v
        # -------------------------------------------------------------
        x: Dict[Tuple[int, int, int], Any] = {}
        u: Dict[Tuple[int, int], Any] = {}

        # Precompute candidate routes to keep problem size tight
        # Only create variables for valid (w, v, s) where warehouse has stock and village has demand
        for demand in self.demands:
            vil_id = demand["village_id"]
            sup_id = demand["supply_id"]
            req_qty = float(demand["required_quantity"])

            if req_qty <= 0:
                continue

            # Unmet demand slack variable
            if is_integer_model:
                u[(vil_id, sup_id)] = solver.IntVar(
                    0, int(req_qty), f"unmet_{vil_id}_{sup_id}"
                )
            else:
                u[(vil_id, sup_id)] = solver.NumVar(
                    0.0, req_qty, f"unmet_{vil_id}_{sup_id}"
                )

            # Route shipment variables
            for wh in self.warehouses:
                wh_id = wh["id"]
                avail_stock = self.inventories.get((wh_id, sup_id), 0.0)
                if avail_stock > 0 and (wh_id, vil_id) in self.costs:
                    var_bound = min(avail_stock, req_qty)
                    if is_integer_model:
                        x[(wh_id, vil_id, sup_id)] = solver.IntVar(
                            0, int(var_bound), f"x_{wh_id}_{vil_id}_{sup_id}"
                        )
                    else:
                        x[(wh_id, vil_id, sup_id)] = solver.NumVar(
                            0.0, var_bound, f"x_{wh_id}_{vil_id}_{sup_id}"
                        )

        # -------------------------------------------------------------
        # Constraint A: Warehouse Inventory Upper Bounds
        # Sum_v x[w, v, s] <= AvailableInventory[w, s]
        # -------------------------------------------------------------
        for wh in self.warehouses:
            wh_id = wh["id"]
            for sup in self.supplies:
                sup_id = sup["id"]
                stock = self.inventories.get((wh_id, sup_id), 0.0)
                relevant_vars = [
                    x[(wh_id, vil_id, sup_id)]
                    for vil_id in self.village_map
                    if (wh_id, vil_id, sup_id) in x
                ]
                if relevant_vars:
                    solver.Add(solver.Sum(relevant_vars) <= stock)

        # -------------------------------------------------------------
        # Constraint B: Village Demand Conservation & Unmet Slack
        # Sum_w x[w, v, s] + u[v, s] == RequiredDemand[v, s]
        # -------------------------------------------------------------
        for demand in self.demands:
            vil_id = demand["village_id"]
            sup_id = demand["supply_id"]
            req_qty = float(demand["required_quantity"])

            if (vil_id, sup_id) in u:
                incoming_shipments = [
                    x[(wh_id, vil_id, sup_id)]
                    for wh_id in self.warehouse_map
                    if (wh_id, vil_id, sup_id) in x
                ]
                solver.Add(solver.Sum(incoming_shipments) + u[(vil_id, sup_id)] == req_qty)

        # -------------------------------------------------------------
        # Constraint C: Critical Supply Satisfaction Guarantee
        # If total inventory of supply s >= total critical demand of supply s,
        # enforce u[v, s] == 0 for all critical demands.
        # -------------------------------------------------------------
        for sup in self.supplies:
            sup_id = sup["id"]
            total_stock_for_sup = sum(
                self.inventories.get((wh["id"], sup_id), 0.0)
                for wh in self.warehouses
            )
            crit_demands_for_sup = [
                d for d in self.demands
                if d["supply_id"] == sup_id
                and self._resolve_effective_priority(d["village_id"], d.get("urgency_level", "Medium"))[0] == "Critical"
            ]
            total_crit_req = sum(float(d["required_quantity"]) for d in crit_demands_for_sup)
            if total_stock_for_sup >= total_crit_req and total_crit_req > 0:
                for d in crit_demands_for_sup:
                    vil_id = d["village_id"]
                    if (vil_id, sup_id) in u:
                        solver.Add(u[(vil_id, sup_id)] == 0)

        # -------------------------------------------------------------
        # Objective Function:
        # Hierarchical Penalty: Critical >> High >> Medium >> Low >> Transportation Cost
        # -------------------------------------------------------------
        max_cost = max(self.costs.values(), default=1.0)
        c_scale = max(1.0, max_cost)

        # Strictly calibrated penalty hierarchy
        penalty_map = {
            "Critical": 1_000_000.0 * c_scale,
            "High": 100_000.0 * c_scale,
            "Medium": 10_000.0 * c_scale,
            "Low": 1_000.0 * c_scale,
        }

        objective = solver.Objective()
        objective.SetMinimization()

        # Penalize unmet demand according to effective urgency (demand urgency + active risk alert)
        for demand in self.demands:
            vil_id = demand["village_id"]
            sup_id = demand["supply_id"]
            urgency = demand.get("urgency_level", "Medium")
            eff_urgency, _, _, _ = self._resolve_effective_priority(vil_id, urgency)
            penalty = penalty_map.get(eff_urgency, 10_000.0 * c_scale)

            if (vil_id, sup_id) in u:
                objective.SetCoefficient(u[(vil_id, sup_id)], penalty)

        # Add unit transportation costs for each shipment
        for (wh_id, vil_id, sup_id), var in x.items():
            unit_cost = self.costs.get((wh_id, vil_id), 0.0)
            objective.SetCoefficient(var, unit_cost)

        # Solve the model
        solver.SetTimeLimit(10_000)  # 10 seconds max time limit
        result_status = solver.Solve()

        solve_time_ms = (time.perf_counter() - start_time) * 1000

        status_str = "UNKNOWN"
        if result_status == pywraplp.Solver.OPTIMAL:
            status_str = "OPTIMAL"
        elif result_status == pywraplp.Solver.FEASIBLE:
            status_str = "FEASIBLE"
        elif result_status == pywraplp.Solver.INFEASIBLE:
            status_str = "INFEASIBLE"
        elif result_status == pywraplp.Solver.ABNORMAL:
            status_str = "ERROR"

        if status_str not in ("OPTIMAL", "FEASIBLE"):
            return self._build_infeasible_response(
                run_id=run_id,
                status=status_str,
                message=f"Solver stopped with status: {status_str}",
                solver_time_ms=solve_time_ms,
            )

        # Extract solution values
        allocations_list: List[AllocationDetail] = []
        total_transport_cost = 0.0
        total_allocated = 0.0

        for (wh_id, vil_id, sup_id), var in x.items():
            val = var.solution_value()
            if val > 1e-4:
                allocated_val = round(val, 2)
                unit_cost = self.costs.get((wh_id, vil_id), 0.0)
                line_cost = round(allocated_val * unit_cost, 2)

                wh_obj = self.warehouse_map.get(wh_id, {})
                vil_obj = self.village_map.get(vil_id, {})
                sup_obj = self.supply_map.get(sup_id, {})

                allocations_list.append(
                    AllocationDetail(
                        warehouse_id=wh_id,
                        warehouse_name=wh_obj.get("name", f"Warehouse #{wh_id}"),
                        village_id=vil_id,
                        village_name=vil_obj.get("name", f"Village #{vil_id}"),
                        supply_id=sup_id,
                        supply_name=sup_obj.get("name", f"Supply #{sup_id}"),
                        supply_category=sup_obj.get("category", "General"),
                        supply_unit=sup_obj.get("unit", "units"),
                        allocated_quantity=allocated_val,
                        unit_transport_cost=unit_cost,
                        total_transport_cost=line_cost,
                    )
                )
                total_allocated += allocated_val
                total_transport_cost += line_cost

        # Extract demand fulfilment analysis
        demand_fulfilment_list: List[DemandFulfilmentDetail] = []
        total_requested = 0.0
        total_unmet = 0.0

        for demand in self.demands:
            vil_id = demand["village_id"]
            sup_id = demand["supply_id"]
            req_qty = float(demand["required_quantity"])
            urgency = demand.get("urgency_level", "Medium")

            unmet_val = u[(vil_id, sup_id)].solution_value() if (vil_id, sup_id) in u else req_qty
            unmet_val = max(0.0, round(unmet_val, 2))
            alloc_val = max(0.0, round(req_qty - unmet_val, 2))

            total_requested += req_qty
            total_unmet += unmet_val

            fulfil_pct = round((alloc_val / req_qty * 100.0), 1) if req_qty > 0 else 100.0

            vil_obj = self.village_map.get(vil_id, {})
            sup_obj = self.supply_map.get(sup_id, {})
            eff_prio, alert_sev, was_adjusted, reason = self._resolve_effective_priority(vil_id, urgency)

            demand_fulfilment_list.append(
                DemandFulfilmentDetail(
                    village_id=vil_id,
                    village_name=vil_obj.get("name", f"Village #{vil_id}"),
                    village_district=vil_obj.get("district"),
                    supply_id=sup_id,
                    supply_name=sup_obj.get("name", f"Supply #{sup_id}"),
                    supply_unit=sup_obj.get("unit", "units"),
                    required_quantity=req_qty,
                    allocated_quantity=alloc_val,
                    unmet_quantity=unmet_val,
                    urgency_level=urgency,
                    fulfilment_pct=fulfil_pct,
                    active_alert_severity=alert_sev,
                    effective_priority=eff_prio,
                    priority_adjusted=was_adjusted,
                    priority_reason=reason,
                )
            )

        # Extract warehouse stock usage and remaining inventory
        stock_usage_list: List[WarehouseStockUsageDetail] = []
        for wh in self.warehouses:
            wh_id = wh["id"]
            for sup in self.supplies:
                sup_id = sup["id"]
                initial = self.inventories.get((wh_id, sup_id), 0.0)
                if initial <= 0:
                    continue

                allocated_from_wh = sum(
                    item.allocated_quantity
                    for item in allocations_list
                    if item.warehouse_id == wh_id and item.supply_id == sup_id
                )
                remaining = max(0.0, round(initial - allocated_from_wh, 2))
                utilization = round((allocated_from_wh / initial * 100.0), 1) if initial > 0 else 0.0

                stock_usage_list.append(
                    WarehouseStockUsageDetail(
                        warehouse_id=wh_id,
                        warehouse_name=wh.get("name", f"Warehouse #{wh_id}"),
                        supply_id=sup_id,
                        supply_name=sup.get("name", f"Supply #{sup_id}"),
                        supply_unit=sup.get("unit", "units"),
                        initial_available=initial,
                        allocated_quantity=round(allocated_from_wh, 2),
                        remaining_stock=remaining,
                        utilization_pct=utilization,
                    )
                )

        # Compute fairness and urgency indicators
        fairness = self._compute_fairness_metrics(demand_fulfilment_list)

        overall_fulfilment_pct = (
            round((total_allocated / total_requested * 100.0), 1)
            if total_requested > 0
            else 100.0
        )
        critical_metric = fairness.urgency_breakdown.get("Critical")
        critical_fulfilment_pct = critical_metric.fulfilment_pct if critical_metric else 100.0

        objective_formula = (
            "Minimize Z = Sum_{w,v,s} (c_{w,v} * x_{w,v,s}) + Sum_{v,s} (P(urgency_{v,s}) * u_{v,s})"
        )
        constraints_list = [
            "Constraint A (Inventory Capacity): Sum_v x_{w,v,s} <= Inventory_{w,s} for all warehouses w, supplies s",
            "Constraint B (Demand Conservation & Slack): Sum_w x_{w,v,s} + u_{v,s} == Demand_{v,s} for all villages v, supplies s",
            "Constraint C (Critical Supply Floor): u_{v,s} == 0 for all Critical demands whenever TotalStock_s >= TotalCriticalDemand_s",
            "Constraint D (Integrality & Bounds): x_{w,v,s} >= 0, u_{v,s} >= 0 (discrete integer domain for count items)",
        ]
        fairness_note = (
            "Mathematical Notice: Minimum-cost allocation does not automatically guarantee spatial or demographic fairness. "
            "Cost-minimization naturally favors villages with cheaper transit routes unless balanced by explicit fairness "
            "constraints or urgency penalties. Evaluate Gini coefficient and Hoover index post-solve."
        )

        # Build per-village priority explanation summary
        village_priority_summary: List[VillagePriorityExplanation] = []
        village_highest_demand: Dict[int, str] = {}
        for d in self.demands:
            v_id = d["village_id"]
            u_lvl = d.get("urgency_level", "Medium")
            if v_id not in village_highest_demand or DEMAND_PRIORITY_RANK.get(u_lvl, 0) > DEMAND_PRIORITY_RANK.get(village_highest_demand[v_id], 0):
                village_highest_demand[v_id] = u_lvl

        for v_id, highest_dem_u in village_highest_demand.items():
            v_obj = self.village_map.get(v_id, {})
            a_info = self.village_alerts.get(v_id)
            final_p, a_sev, is_adj, adj_reason = self._resolve_effective_priority(v_id, highest_dem_u)
            village_priority_summary.append(
                VillagePriorityExplanation(
                    village_id=v_id,
                    village_name=v_obj.get("name", f"Village #{v_id}"),
                    village_district=v_obj.get("district"),
                    highest_demand_urgency=highest_dem_u,
                    active_alert_severity=a_sev,
                    active_alert_types=a_info.get("alert_types", []) if a_info else [],
                    final_priority=final_p,
                    priority_adjusted=is_adj,
                    adjustment_reason=adj_reason,
                )
            )

        active_alerts_used_count = sum(
            info.get("alert_count", 0)
            for v_id, info in self.village_alerts.items()
            if v_id in village_highest_demand
        )
        adjusted_villages_count = sum(1 for item in village_priority_summary if item.priority_adjusted)

        return OptimizationSolveResponse(
            run_id=run_id,
            status=status_str,
            solver_name=f"Google OR-Tools ({solver.SolverVersion()})",
            solver_status_message=(
                "Optimal allocation plan calculated successfully."
                if status_str == "OPTIMAL"
                else "Feasible allocation plan calculated."
            ),
            solver_time_ms=round(solve_time_ms, 2),
            created_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            total_requested=round(total_requested, 2),
            total_allocated=round(total_allocated, 2),
            total_unmet=round(total_unmet, 2),
            total_transport_cost=round(total_transport_cost, 2),
            overall_fulfilment_pct=overall_fulfilment_pct,
            critical_fulfilment_pct=critical_fulfilment_pct,
            is_scenario=self.is_scenario,
            scenario_name=self.scenario_name,
            optimization_strategy="urgency_priority_cost_min",
            objective_formulation=objective_formula,
            constraints_formulation=constraints_list,
            fairness_disclaimer=fairness_note,
            allocations=allocations_list,
            demand_fulfilment=demand_fulfilment_list,
            stock_usage=stock_usage_list,
            fairness=fairness,
            active_alerts_used_count=active_alerts_used_count,
            priority_adjusted_villages_count=adjusted_villages_count,
            village_priority_summary=village_priority_summary,
        )

    def _compute_fairness_metrics(
        self, demand_items: List[DemandFulfilmentDetail]
    ) -> FairnessMetrics:
        """Calculate village-wise equity, average fulfilment, disparity gap and urgency breakdown."""
        village_totals: Dict[str, Dict[str, Any]] = {}
        urgency_totals: Dict[str, Dict[str, float]] = {
            level: {"demanded": 0.0, "allocated": 0.0, "unmet": 0.0}
            for level in ("Critical", "High", "Medium", "Low")
        }

        for item in demand_items:
            # Per village aggregation
            key = item.village_name
            if key not in village_totals:
                village_totals[key] = {
                    "village_id": item.village_id,
                    "village_name": item.village_name,
                    "demanded": 0.0,
                    "allocated": 0.0,
                }
            village_totals[key]["demanded"] += item.required_quantity
            village_totals[key]["allocated"] += item.allocated_quantity

            # Per urgency aggregation
            eff = item.effective_priority or item.urgency_level
            urg = eff if eff in urgency_totals else "Medium"
            urgency_totals[urg]["demanded"] += item.required_quantity
            urgency_totals[urg]["allocated"] += item.allocated_quantity
            urgency_totals[urg]["unmet"] += item.unmet_quantity

        village_fairness_items: List[VillageFairnessItem] = []
        fulfil_percentages = []

        for v_data in village_totals.values():
            dem = v_data["demanded"]
            alloc = v_data["allocated"]
            pct = round((alloc / dem * 100.0), 1) if dem > 0 else 100.0
            fulfil_percentages.append(pct)
            village_fairness_items.append(
                VillageFairnessItem(
                    village_id=v_data["village_id"],
                    village_name=v_data["village_name"],
                    total_demanded=round(dem, 2),
                    total_allocated=round(alloc, 2),
                    fulfilment_pct=pct,
                )
            )

        if fulfil_percentages:
            avg_pct = round(sum(fulfil_percentages) / len(fulfil_percentages), 1)
            min_pct = min(fulfil_percentages)
            max_pct = max(fulfil_percentages)
            disparity = round(max_pct - min_pct, 1)

            # Gini Coefficient calculation on village fulfillment percentages
            sorted_pcts = sorted(fulfil_percentages)
            n = len(sorted_pcts)
            if n > 1 and sum(sorted_pcts) > 0:
                mean_val = sum(sorted_pcts) / n
                diff_sum = sum(abs(a - b) for a in sorted_pcts for b in sorted_pcts)
                gini = round(diff_sum / (2.0 * n * n * mean_val), 3)
            else:
                gini = 0.0

            # Hoover (Robin Hood) Index: proportion of resources needing redistribution for equity
            if n > 0 and sum(sorted_pcts) > 0:
                total_p = sum(sorted_pcts)
                hoover = round(0.5 * sum(abs(p / total_p - 1.0 / n) for p in sorted_pcts) * 100.0, 1)
            else:
                hoover = 0.0
        else:
            avg_pct = min_pct = max_pct = disparity = 100.0
            gini = 0.0
            hoover = 0.0

        # Identify underserved locations with deficits or unmet critical demand
        underserved_villages = []
        for v_item in village_fairness_items:
            unmet_crits = [
                d for d in demand_items
                if d.village_id == v_item.village_id and d.urgency_level == "Critical" and d.unmet_quantity > 0
            ]
            if v_item.fulfilment_pct < 50.0:
                underserved_villages.append(
                    f"{v_item.village_name} ({v_item.fulfilment_pct}% fulfilled - severe supply deficit)"
                )
            elif unmet_crits:
                crit_names = ", ".join(d.supply_name for d in unmet_crits)
                underserved_villages.append(
                    f"{v_item.village_name} ({v_item.fulfilment_pct}% fulfilled - unmet critical: {crit_names})"
                )

        if gini <= 0.15:
            fairness_rating = "High Equity (Gini <= 0.15)"
        elif gini <= 0.35:
            fairness_rating = "Moderate Disparity (0.15 < Gini <= 0.35)"
        else:
            fairness_rating = "Severe Disparity (Gini > 0.35)"

        urgency_breakdown: Dict[str, UrgencyTierMetric] = {}
        for level, stats in urgency_totals.items():
            dem = stats["demanded"]
            alloc = stats["allocated"]
            unmet = stats["unmet"]
            pct = round((alloc / dem * 100.0), 1) if dem > 0 else 100.0
            urgency_breakdown[level] = UrgencyTierMetric(
                urgency_level=level,
                demanded=round(dem, 2),
                allocated=round(alloc, 2),
                unmet=round(unmet, 2),
                fulfilment_pct=pct,
            )

        explanation = (
            "Fairness is evaluated post-solve using the Gini coefficient and Max-Min fulfillment gap. "
            "A standard minimum-cost MILP prioritizes locations closest to warehouses; urgency penalty weights "
            "and equitable floors ensure distant communities with severe needs are not neglected."
        )

        return FairnessMetrics(
            village_fulfilments=village_fairness_items,
            average_fulfilment_pct=avg_pct,
            min_fulfilment_pct=min_pct,
            max_fulfilment_pct=max_pct,
            disparity_gap_pct=disparity,
            gini_coefficient=gini,
            hoover_index=hoover,
            underserved_villages_count=len(underserved_villages),
            underserved_villages=underserved_villages,
            fairness_score_rating=fairness_rating,
            methodology_explanation=explanation,
            urgency_breakdown=urgency_breakdown,
        )

    def _build_zero_allocation_response(
        self, run_id: str, status: str, message: str, solver_time_ms: float
    ) -> OptimizationSolveResponse:
        """Handle zero-inventory state without failing."""
        demand_fulfilment_list = [
            DemandFulfilmentDetail(
                village_id=d["village_id"],
                village_name=self.village_map.get(d["village_id"], {}).get("name", "Village"),
                village_district=self.village_map.get(d["village_id"], {}).get("district"),
                supply_id=d["supply_id"],
                supply_name=self.supply_map.get(d["supply_id"], {}).get("name", "Supply"),
                supply_unit=self.supply_map.get(d["supply_id"], {}).get("unit", "units"),
                required_quantity=float(d["required_quantity"]),
                allocated_quantity=0.0,
                unmet_quantity=float(d["required_quantity"]),
                urgency_level=d.get("urgency_level", "Medium"),
                fulfilment_pct=0.0,
            )
            for d in self.demands
        ]
        total_requested = sum(float(d["required_quantity"]) for d in self.demands)
        fairness = self._compute_fairness_metrics(demand_fulfilment_list)

        # Build per-village priority explanation summary
        village_priority_summary: List[VillagePriorityExplanation] = []
        village_highest_demand: Dict[int, str] = {}
        for d in self.demands:
            v_id = d["village_id"]
            u_lvl = d.get("urgency_level", "Medium")
            if v_id not in village_highest_demand or DEMAND_PRIORITY_RANK.get(u_lvl, 0) > DEMAND_PRIORITY_RANK.get(village_highest_demand[v_id], 0):
                village_highest_demand[v_id] = u_lvl

        for v_id, highest_dem_u in village_highest_demand.items():
            v_obj = self.village_map.get(v_id, {})
            a_info = self.village_alerts.get(v_id)
            final_p, a_sev, is_adj, adj_reason = self._resolve_effective_priority(v_id, highest_dem_u)
            village_priority_summary.append(
                VillagePriorityExplanation(
                    village_id=v_id,
                    village_name=v_obj.get("name", f"Village #{v_id}"),
                    village_district=v_obj.get("district"),
                    highest_demand_urgency=highest_dem_u,
                    active_alert_severity=a_sev,
                    active_alert_types=a_info.get("alert_types", []) if a_info else [],
                    final_priority=final_p,
                    priority_adjusted=is_adj,
                    adjustment_reason=adj_reason,
                )
            )

        active_alerts_used_count = sum(
            info.get("alert_count", 0)
            for v_id, info in self.village_alerts.items()
            if v_id in village_highest_demand
        )
        adjusted_villages_count = sum(1 for item in village_priority_summary if item.priority_adjusted)

        return OptimizationSolveResponse(
            run_id=run_id,
            status=status,
            solver_name="Google OR-Tools",
            solver_status_message=message,
            solver_time_ms=round(solver_time_ms, 2),
            created_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            total_requested=round(total_requested, 2),
            total_allocated=0.0,
            total_unmet=round(total_requested, 2),
            total_transport_cost=0.0,
            overall_fulfilment_pct=0.0,
            critical_fulfilment_pct=0.0,
            is_scenario=self.is_scenario,
            scenario_name=self.scenario_name,
            optimization_strategy="urgency_priority_cost_min",
            objective_formulation="Minimize Z = Sum_{w,v,s} (c_{w,v} * x_{w,v,s}) + Sum_{v,s} (P(urgency_{v,s}) * u_{v,s})",
            constraints_formulation=[
                "Constraint A (Inventory Capacity): Sum_v x_{w,v,s} <= Inventory_{w,s}",
                "Constraint B (Demand Conservation & Slack): Sum_w x_{w,v,s} + u_{v,s} == Demand_{v,s}",
                "Constraint C (Critical Supply Floor): u_{v,s} == 0 for all Critical demands when stock >= critical demand",
            ],
            fairness_disclaimer="Zero inventory available across warehouses. All demand unmet.",
            allocations=[],
            demand_fulfilment=demand_fulfilment_list,
            stock_usage=[],
            fairness=fairness,
            active_alerts_used_count=active_alerts_used_count,
            priority_adjusted_villages_count=adjusted_villages_count,
            village_priority_summary=village_priority_summary,
        )

    def _build_infeasible_response(
        self, run_id: str, status: str, message: str, solver_time_ms: float
    ) -> OptimizationSolveResponse:
        """Handle solver infeasibility or abnormal termination."""
        # Build per-village priority explanation summary
        village_priority_summary: List[VillagePriorityExplanation] = []
        village_highest_demand: Dict[int, str] = {}
        for d in self.demands:
            v_id = d["village_id"]
            u_lvl = d.get("urgency_level", "Medium")
            if v_id not in village_highest_demand or DEMAND_PRIORITY_RANK.get(u_lvl, 0) > DEMAND_PRIORITY_RANK.get(village_highest_demand[v_id], 0):
                village_highest_demand[v_id] = u_lvl

        for v_id, highest_dem_u in village_highest_demand.items():
            v_obj = self.village_map.get(v_id, {})
            a_info = self.village_alerts.get(v_id)
            final_p, a_sev, is_adj, adj_reason = self._resolve_effective_priority(v_id, highest_dem_u)
            village_priority_summary.append(
                VillagePriorityExplanation(
                    village_id=v_id,
                    village_name=v_obj.get("name", f"Village #{v_id}"),
                    village_district=v_obj.get("district"),
                    highest_demand_urgency=highest_dem_u,
                    active_alert_severity=a_sev,
                    active_alert_types=a_info.get("alert_types", []) if a_info else [],
                    final_priority=final_p,
                    priority_adjusted=is_adj,
                    adjustment_reason=adj_reason,
                )
            )

        active_alerts_used_count = sum(
            info.get("alert_count", 0)
            for v_id, info in self.village_alerts.items()
            if v_id in village_highest_demand
        )
        adjusted_villages_count = sum(1 for item in village_priority_summary if item.priority_adjusted)

        return OptimizationSolveResponse(
            run_id=run_id,
            status=status,
            solver_name="Google OR-Tools",
            solver_status_message=message,
            solver_time_ms=round(solver_time_ms, 2),
            created_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            total_requested=sum(float(d["required_quantity"]) for d in self.demands),
            total_allocated=0.0,
            total_unmet=sum(float(d["required_quantity"]) for d in self.demands),
            total_transport_cost=0.0,
            overall_fulfilment_pct=0.0,
            critical_fulfilment_pct=0.0,
            is_scenario=self.is_scenario,
            scenario_name=self.scenario_name,
            optimization_strategy="urgency_priority_cost_min",
            objective_formulation="Minimize Z = Sum_{w,v,s} (c_{w,v} * x_{w,v,s}) + Sum_{v,s} (P(urgency_{v,s}) * u_{v,s})",
            constraints_formulation=[],
            fairness_disclaimer="Solver terminated with infeasible or abnormal status.",
            allocations=[],
            demand_fulfilment=[],
            stock_usage=[],
            fairness=FairnessMetrics(
                village_fulfilments=[],
                average_fulfilment_pct=0.0,
                min_fulfilment_pct=0.0,
                max_fulfilment_pct=0.0,
                disparity_gap_pct=0.0,
                gini_coefficient=0.0,
                hoover_index=0.0,
                underserved_villages_count=len(self.villages),
                underserved_villages=[v.get("name", "Village") for v in self.villages],
                fairness_score_rating="Severe Disparity",
                urgency_breakdown={},
            ),
            active_alerts_used_count=active_alerts_used_count,
            priority_adjusted_villages_count=adjusted_villages_count,
            village_priority_summary=village_priority_summary,
        )
