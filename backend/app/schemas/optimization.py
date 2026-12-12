"""Pydantic schemas for Optimization Engine validation, execution and results."""

from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, ConfigDict, Field


class OptimizationOverviewResponse(BaseModel):
    """System readiness audit before running optimization."""

    total_available_inventory: float
    total_recorded_demand: float
    active_warehouses_count: int
    active_villages_count: int
    supply_types_count: int
    critical_demands_count: int
    total_pairs_count: int
    configured_costs_count: int
    missing_costs_count: int
    is_ready_to_solve: bool
    readiness_notes: List[str]
    active_alerts_count: int = 0
    alert_affected_villages_count: int = 0


class AllocationDetail(BaseModel):
    """Recommended dispatch from warehouse to village."""

    warehouse_id: Optional[int]
    warehouse_name: str
    village_id: Optional[int]
    village_name: str
    supply_id: Optional[int]
    supply_name: str
    supply_category: str
    supply_unit: str
    allocated_quantity: float
    unit_transport_cost: float
    total_transport_cost: float


class DemandFulfilmentDetail(BaseModel):
    """Demand satisfaction analysis per village and relief item."""

    village_id: Optional[int]
    village_name: str
    village_district: Optional[str] = None
    supply_id: Optional[int]
    supply_name: str
    supply_unit: str
    required_quantity: float
    allocated_quantity: float
    unmet_quantity: float
    urgency_level: str
    fulfilment_pct: float
    active_alert_severity: Optional[str] = None
    effective_priority: Optional[str] = None
    priority_adjusted: bool = False
    priority_reason: Optional[str] = None


class VillagePriorityExplanation(BaseModel):
    """Per-village comparison of demand urgency, active risk alert, and final priority."""

    village_id: int
    village_name: str
    village_district: Optional[str] = None
    highest_demand_urgency: str
    active_alert_severity: Optional[str] = None
    active_alert_types: List[str] = Field(default_factory=list)
    final_priority: str
    priority_adjusted: bool = False
    adjustment_reason: str


class WarehouseStockUsageDetail(BaseModel):
    """Warehouse inventory utilization and remaining stock analysis."""

    warehouse_id: Optional[int]
    warehouse_name: str
    supply_id: Optional[int]
    supply_name: str
    supply_unit: str
    initial_available: float
    allocated_quantity: float
    remaining_stock: float
    utilization_pct: float


class VillageFairnessItem(BaseModel):
    """Per-village aggregate demand satisfaction for fairness review."""

    village_id: Optional[int]
    village_name: str
    total_demanded: float
    total_allocated: float
    fulfilment_pct: float


class UrgencyTierMetric(BaseModel):
    """Fulfilment metrics within an urgency tier."""

    urgency_level: str
    demanded: float
    allocated: float
    unmet: float
    fulfilment_pct: float


class FairnessMetrics(BaseModel):
    """Distribution equity and urgency fulfilment indicators."""

    village_fulfilments: List[VillageFairnessItem]
    average_fulfilment_pct: float
    min_fulfilment_pct: float
    max_fulfilment_pct: float
    disparity_gap_pct: float
    gini_coefficient: float = 0.0
    hoover_index: float = 0.0
    underserved_villages_count: int = 0
    underserved_villages: List[str] = Field(default_factory=list)
    fairness_score_rating: str = "High Equity"
    methodology_explanation: str = (
        "Fairness is evaluated post-solve using the Gini coefficient and Max-Min fulfillment gap. "
        "Cost-minimizing MILP prioritizes lower transportation costs, which can inadvertently create "
        "spatial disparities if not balanced by urgency penalties."
    )
    urgency_breakdown: Dict[str, UrgencyTierMetric]


class SimulationMetricsSnapshot(BaseModel):
    """Aggregate metrics snapshot for baseline vs simulated comparison."""

    total_requested: float
    total_available_stock: float
    total_allocated: float
    total_unmet: float
    overall_fulfilment_pct: float
    critical_fulfilment_pct: float
    total_transport_cost: float
    average_fulfilment_pct: float
    gini_coefficient: float
    disparity_gap_pct: float


class SimulationVillageComparison(BaseModel):
    """Village-level baseline vs simulated comparison."""

    village_id: Optional[int]
    village_name: str
    village_district: Optional[str] = None
    original_demand: float
    simulated_demand: float
    original_allocated: float
    simulated_allocated: float
    unmet_demand: float
    fulfilment_pct: float
    original_urgency: str
    simulated_urgency: str
    has_unmet_critical: bool = False


class SimulationWarehouseComparison(BaseModel):
    """Warehouse-level baseline vs simulated stock & dispatch comparison."""

    warehouse_id: Optional[int]
    warehouse_name: str
    supply_id: Optional[int]
    supply_name: str
    supply_unit: str
    original_stock: float
    simulated_stock: float
    simulated_dispatched: float
    remaining_simulated_stock: float


class SimulationUnitBreakdown(BaseModel):
    """Per-unit totals so unlike units (Litres, Kits, Packs) are not combined misleadingly."""

    supply_unit: str
    original_demand: float
    simulated_demand: float
    original_stock: float
    simulated_stock: float
    simulated_allocated: float
    simulated_unmet: float


class SimulationComparisonData(BaseModel):
    """Complete Original vs Simulated comparison payload."""

    simulation_parameters: Dict[str, Any] = Field(default_factory=dict)
    baseline_summary: SimulationMetricsSnapshot
    simulated_summary: SimulationMetricsSnapshot
    village_comparisons: List[SimulationVillageComparison] = Field(default_factory=list)
    warehouse_comparisons: List[SimulationWarehouseComparison] = Field(default_factory=list)
    unit_breakdowns: List[SimulationUnitBreakdown] = Field(default_factory=list)


class OptimizationSolveResponse(BaseModel):
    """Full optimization result plan returned by OR-Tools solver."""

    id: Optional[int] = None
    run_id: str
    status: str  # OPTIMAL, FEASIBLE, INFEASIBLE, NO_SOLUTION, ERROR
    solver_name: str
    solver_status_message: str
    solver_time_ms: float
    created_at: datetime

    total_requested: float
    total_allocated: float
    total_unmet: float
    total_transport_cost: float
    overall_fulfilment_pct: float
    critical_fulfilment_pct: float

    is_scenario: bool = False
    scenario_name: Optional[str] = None
    optimization_strategy: str = "urgency_priority_cost_min"
    objective_formulation: Optional[str] = None
    constraints_formulation: Optional[List[str]] = None
    fairness_disclaimer: Optional[str] = None

    allocations: List[AllocationDetail]
    demand_fulfilment: List[DemandFulfilmentDetail]
    stock_usage: List[WarehouseStockUsageDetail]
    fairness: FairnessMetrics
    active_alerts_used_count: int = 0
    priority_adjusted_villages_count: int = 0
    village_priority_summary: List[VillagePriorityExplanation] = Field(default_factory=list)
    simulation_comparison: Optional[SimulationComparisonData] = None

    model_config = ConfigDict(from_attributes=True)


class OptimizationRunSummary(BaseModel):
    """Compact summary of a historical optimization run."""

    id: int
    run_id: str
    status: str
    created_at: datetime
    total_requested: float
    total_allocated: float
    total_unmet: float
    total_transport_cost: float
    overall_fulfilment_pct: float
    critical_fulfilment_pct: float
    is_scenario: bool
    scenario_name: Optional[str]
    solver_time_ms: float
    simulation_parameters: Optional[Dict[str, Any]] = None

    model_config = ConfigDict(from_attributes=True)


class InventoryOverride(BaseModel):
    """Temporary inventory override for scenario simulation."""

    warehouse_id: int
    supply_id: int
    available_quantity: float = Field(..., ge=0.0)


class DemandOverride(BaseModel):
    """Temporary demand override for scenario simulation."""

    village_id: int
    supply_id: int
    required_quantity: float = Field(..., ge=0.0)
    urgency_level: Optional[str] = None


class CostOverride(BaseModel):
    """Temporary transportation cost override for scenario simulation."""

    warehouse_id: int
    village_id: int
    cost_per_unit: float = Field(..., ge=0.0)


class ScenarioSimulateRequest(BaseModel):
    """What-if scenario parameters that do NOT mutate real inventory."""

    scenario_name: Optional[str] = "What-If Simulation"
    demand_increase_pct: float = Field(0.0, ge=0.0, le=500.0)
    inventory_reduction_pct: float = Field(0.0, ge=0.0, le=100.0)
    transport_cost_increase_pct: float = Field(0.0, ge=0.0, le=500.0)
    urgency_escalation: str = Field("None", description="None, Medium to High, or High to Critical")
    inventory_overrides: Optional[List[InventoryOverride]] = None
    demand_overrides: Optional[List[DemandOverride]] = None
    cost_overrides: Optional[List[CostOverride]] = None


class ScenarioComparisonResponse(BaseModel):
    """Side-by-side comparison between baseline and scenario runs."""

    baseline_run: OptimizationRunSummary
    comparison_run: OptimizationRunSummary
    delta_allocated: float
    delta_unmet: float
    delta_transport_cost: float
    delta_overall_fulfilment_pct: float
    delta_critical_fulfilment_pct: float
    delta_disparity_gap_pct: float = 0.0
    delta_gini_coefficient: float = 0.0
    delta_underserved_count: int = 0
    baseline_fairness_rating: str = "N/A"
    comparison_fairness_rating: str = "N/A"
    fairness_comparison_summary: str = ""
    narrative_summary: str
