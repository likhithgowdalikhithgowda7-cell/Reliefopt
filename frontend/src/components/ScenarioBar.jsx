import React from 'react';
import {
  Database,
  Sparkles,
  Warehouse,
  MapPin,
  Layers,
  ClipboardList,
  Route,
  RefreshCw,
} from 'lucide-react';

export default function ScenarioBar({
  scenarios = [],
  activeScenarioId = 'original',
  onSelectScenario,
  switchingScenario = false,
  showCounts = true,
}) {
  const current = scenarios.find((s) => s.key === activeScenarioId) || {
    key: 'original',
    title: 'Original Project Data',
    is_demo: false,
    warehouses_count: 0,
    villages_count: 0,
    inventory_count: 0,
    demands_count: 0,
    transport_costs_count: 0,
    expected_routes_count: 0,
  };

  const isDemo = Boolean(current.is_demo);
  const isRealWorld = Boolean(current.is_real_world);

  return (
    <div
      className={`scenario-bar ${isDemo ? 'scenario-bar-demo' : 'scenario-bar-original'}`}
      role="region"
      aria-label="Active Dataset Scenario Selector"
    >
      <div className="scenario-bar-inner">
        <div className="scenario-bar-left">
          <div className={`scenario-badge ${isDemo ? 'badge-demo' : 'badge-original'}`}>
            {isDemo ? <Sparkles size={14} /> : <Database size={14} />}
            <span>
              {isRealWorld
                ? 'Verified Real-World Locations (Demo Stock/Demand)'
                : isDemo
                  ? 'Demonstration Scenario Data (Synthetic)'
                  : 'Original Project Data (Default)'}
            </span>
          </div>

          <div className="scenario-select-group">
            <label htmlFor="global-scenario-select" className="scenario-select-label">
              Active Dataset:
            </label>
            <select
              id="global-scenario-select"
              value={activeScenarioId}
              onChange={(e) => onSelectScenario?.(e.target.value)}
              disabled={switchingScenario}
              className="scenario-select-input"
              aria-label="Select Disaster Scenario"
            >
              {scenarios.length === 0 ? (
                <option value="original">Original Project Data</option>
              ) : (
                scenarios.map((s) => (
                  <option key={s.key} value={s.key}>
                    {s.is_real_world
                      ? `[Real-World] ${s.title}`
                      : s.is_demo
                        ? `[Demo] ${s.title}`
                        : s.title}
                  </option>
                ))
              )}
            </select>
            {switchingScenario && (
              <span className="scenario-switching-indicator">
                <RefreshCw size={14} className="spin" />
                <span>Switching...</span>
              </span>
            )}
          </div>
        </div>

        {showCounts && (
          <div className="scenario-bar-counts" aria-label="Scenario Entity Counts">
            <span className="scenario-count-pill" title="Warehouses in active scenario">
              <Warehouse size={13} />
              <strong>{current.warehouses_count ?? 0}</strong> Warehouses
            </span>
            <span className="scenario-count-pill" title="Affected villages in active scenario">
              <MapPin size={13} />
              <strong>{current.villages_count ?? 0}</strong> Villages
            </span>
            <span className="scenario-count-pill" title="Inventory records in active scenario">
              <Layers size={13} />
              <strong>{current.inventory_count ?? 0}</strong> Inventory
            </span>
            <span className="scenario-count-pill" title="Demand records in active scenario">
              <ClipboardList size={13} />
              <strong>{current.demands_count ?? 0}</strong> Demands
            </span>
            <span className="scenario-count-pill" title="Configured transportation routes in active scenario">
              <Route size={13} />
              <strong>{current.transport_costs_count ?? 0}</strong>
              {current.expected_routes_count > 0 ? `/${current.expected_routes_count}` : ''} Routes
            </span>
          </div>
        )}
      </div>
    </div>
  );
}
