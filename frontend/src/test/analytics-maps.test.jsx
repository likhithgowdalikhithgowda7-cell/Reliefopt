import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import AnalyticsMapsPage from '../pages/AnalyticsMapsPage';
import { analyticsApi } from '../services/api';

const capturedPlots = [];

vi.mock('react-plotly.js/factory', () => ({
  default: () => function MockPlot(props) {
    capturedPlots.push(props);
    return (
      <div
        data-testid="plotly-chart"
        data-traces={props.data?.length || 0}
        data-barmode={props.layout?.barmode || ''}
      />
    );
  },
}));

vi.mock('plotly.js-dist-min', () => ({ default: {} }));

vi.mock('react-leaflet', () => ({
  MapContainer: ({ children }) => <div data-testid="leaflet-map">{children}</div>,
  TileLayer: () => <div />,
  Marker: ({ children }) => <div>{children}</div>,
  Popup: ({ children }) => <div>{children}</div>,
  Polyline: ({ children }) => <div>{children}</div>,
  Tooltip: ({ children }) => <div>{children}</div>,
  useMap: () => ({ fitBounds: vi.fn(), invalidateSize: vi.fn() }),
}));

vi.mock('../services/api', () => ({
  analyticsApi: {
    getOverview: vi.fn(),
  },
}));

describe('Analytics & Maps Page (AnalyticsMapsPage.jsx)', () => {
  const mockOverview = {
    kpis: {
      total_demand: 1000,
      total_allocated: 900,
      demand_fulfilment_pct: 90,
      total_unmet: 100,
      critical_fulfilment_pct: 100,
      total_transport_cost: 45250.5,
      active_distribution_routes_count: 2,
    },
    warehouses: [
      { id: 1, name: 'Guwahati Central Relief Depot (Long Name Test)', latitude: 26.14, longitude: 91.73, is_active: true, total_stock: 1200 },
    ],
    villages: [
      { id: 1, name: 'Majuli River Island Flood Zone Alpha', latitude: 26.95, longitude: 94.16, district: 'Majuli', total_demand: 600, max_urgency: 'Critical', fulfilment_pct: 100 },
      { id: 2, name: 'Dhubri Char Area Zero Demand Village', latitude: 26.02, longitude: 89.98, district: 'Dhubri', total_demand: 0, max_urgency: 'Low', fulfilment_pct: 100 },
    ],
    distribution_routes: [
      {
        warehouse_id: 1,
        warehouse_name: 'Guwahati Central Relief Depot (Long Name Test)',
        warehouse_lat: 26.14,
        warehouse_lng: 91.73,
        village_id: 1,
        village_name: 'Majuli River Island Flood Zone Alpha',
        village_lat: 26.95,
        village_lng: 94.16,
        supply_name: 'Drinking Water',
        supply_unit: 'Litres',
        allocated_quantity: 600,
        total_transport_cost: 45250.5,
      },
    ],
    urgency_distribution: [
      { urgency_level: 'Critical', total_quantity: 600, village_count: 1 },
      { urgency_level: 'High', total_quantity: 400, village_count: 1 },
    ],
    warehouse_stock: [
      {
        warehouse_name: 'Guwahati Central Relief Depot (Long Name Test)',
        supplies: { 'Drinking Water': 700, 'Emergency Food': 500 },
      },
    ],
    village_allocations: [
      {
        village_name: 'Majuli River Island Flood Zone Alpha',
        requested_quantity: 600,
        allocated_quantity: 600,
        unmet_quantity: 0,
        fulfilment_pct: 100,
      },
      {
        village_name: 'Dhubri Char Area Zero Demand Village',
        requested_quantity: 0,
        allocated_quantity: 0,
        unmet_quantity: 0,
        fulfilment_pct: 100,
      },
    ],
    plan_cost_comparisons: [
      {
        run_id: '1',
        scenario_name: 'Assam Flood Emergency Long Scenario Name',
        total_cost: 45250.5,
        total_allocated: 900,
        unit_allocations: { Litres: 600, Kits: 300 },
        overall_fulfilment_pct: 90,
        created_at: '2026-12-01 10:00',
      },
    ],
    available_runs: [{ id: 1, name: 'run_01', extra: 'Assam Baseline' }],
    available_supplies: [
      { id: 1, name: 'Drinking Water', extra: 'Water (Litres)' },
      { id: 2, name: 'Emergency Food', extra: 'Food (Kits)' },
    ],
    available_urgencies: ['Critical', 'High', 'Medium', 'Low'],
    selected_run_id: 1,
    active_run_label: 'run_01',
    filters_applied: {},
  };

  beforeEach(() => {
    vi.clearAllMocks();
    capturedPlots.length = 0;
    const store = {};
    Object.defineProperty(window, 'localStorage', {
      value: {
        getItem: vi.fn((k) => store[k] || null),
        setItem: vi.fn((k, v) => { store[k] = String(v); }),
        removeItem: vi.fn((k) => { delete store[k]; }),
        clear: vi.fn(() => { Object.keys(store).forEach((k) => delete store[k]); }),
      },
      writable: true,
    });
  });

  it('renders all improved Plotly charts with horizontal bars, units, ₹ formatting, and zero-demand handling', async () => {
    analyticsApi.getOverview.mockResolvedValue({ success: true, data: mockOverview });

    render(<AnalyticsMapsPage activeScenario="assam_flood" />);

    await waitFor(() => expect(screen.getByText('Analytical Dashboard')).toBeInTheDocument());
    fireEvent.click(screen.getByText('Analytical Dashboard').closest('button'));

    await waitFor(() => {
      expect(screen.getByText(/Chart 1 — Demand vs. Allocated Supplies/i)).toBeInTheDocument();
      expect(screen.getByText(/Chart 2 — Urgency Tier Distribution/i)).toBeInTheDocument();
      expect(screen.getByText(/Chart 3 — Warehouse Inventory Distribution/i)).toBeInTheDocument();
      expect(screen.getByText(/Inventory Measured in Litres/i)).toBeInTheDocument();
      expect(screen.getByText(/Inventory Measured in Kits/i)).toBeInTheDocument();
      expect(screen.getByText(/Chart 4 — Village-Wise Supply Allocation/i)).toBeInTheDocument();
      expect(screen.getByText(/Chart 5A — Optimization Plan Transportation Cost \(₹\)/i)).toBeInTheDocument();
      expect(screen.getByText(/Chart 5B — Optimization Plan Allocated Quantities by Unit/i)).toBeInTheDocument();
      expect(screen.getByText(/Chart 6 — Village Fulfilment Rate Distribution/i)).toBeInTheDocument();
    });

    // 8 Plot components rendered (Charts 1, 2, 3a-Litres, 3b-Kits, 4, 5A, 5B, 6)
    expect(capturedPlots).toHaveLength(8);

    // Chart 1: vertical grouped column chart with automargin & full name in tooltip
    const chart1 = capturedPlots[0];
    expect(chart1.data[0].orientation).toBeUndefined();
    expect(chart1.layout.xaxis.automargin).toBe(true);
    expect(chart1.data[0].customdata[0][0]).toBe('Majuli River Island Flood Zone Alpha');

    // Chart 2: side legend shows exact percentages & quantities
    expect(screen.getByText('60.0%')).toBeInTheDocument();
    expect(screen.getByText('600 units')).toBeInTheDocument();

    // Chart 3: vertical stacked column charts separated per unit (Litres and Kits never stacked together), -35 deg tickangle
    const chart3Litres = capturedPlots[2];
    const chart3Kits = capturedPlots[3];
    expect(chart3Litres.data).toHaveLength(1);
    expect(chart3Litres.data[0].orientation).toBeUndefined();
    expect(chart3Litres.layout.xaxis.tickangle).toBe(-35);
    expect(chart3Litres.data[0].name).toContain('Litres');
    expect(chart3Kits.data).toHaveLength(1);
    expect(chart3Kits.data[0].name).toContain('Kits');

    // Chart 4: vertical column chart
    const chart4 = capturedPlots[4];
    expect(chart4.data[0].orientation).toBeUndefined();
    expect(chart4.layout.xaxis.automargin).toBe(true);

    // Chart 5A & 5B: vertical bars with concise Plan #1 labels, full plan name in tooltip, ₹ formatting, and separated unit traces
    const chart5a = capturedPlots[5];
    const chart5b = capturedPlots[6];
    expect(chart5a.data[0].orientation).toBeUndefined();
    expect(chart5a.data[0].x).toEqual(['Plan #1']);
    expect(chart5a.data[0].customdata[0][0]).toBe('Assam Flood Emergency Long Scenario Name');
    expect(chart5a.layout.xaxis.tickangle).toBe(0);
    expect(chart5a.layout.xaxis.automargin).toBe(true);
    expect(chart5a.layout.yaxis.tickprefix).toBe('₹');
    expect(chart5a.data[0].hovertemplate).toContain('₹%{y:,.2f}');
    expect(chart5b.data[0].orientation).toBeUndefined();
    expect(chart5b.data[0].x).toEqual(['Plan #1']);
    expect(chart5b.data.map((t) => t.name)).toEqual(['Litres', 'Kits']);

    // Chart 6: vertical column chart with zero-demand village labeled cleanly
    const chart6 = capturedPlots[7];
    expect(chart6.data[0].orientation).toBeUndefined();
    expect(chart6.data[0].text).toContain('Zero Demand');
  });

  it('handles empty datasets gracefully and re-fetches when scenario or filter changes', async () => {
    analyticsApi.getOverview.mockResolvedValue({
      success: true,
      data: {
        ...mockOverview,
        village_allocations: [],
        urgency_distribution: [],
        warehouse_stock: [],
        plan_cost_comparisons: [],
      },
    });

    render(<AnalyticsMapsPage />);

    await waitFor(() => expect(screen.getByText('Analytical Dashboard')).toBeInTheDocument());
    fireEvent.click(screen.getByText('Analytical Dashboard').closest('button'));

    await waitFor(() => {
      expect(screen.getAllByText(/No village demand records available/i).length).toBeGreaterThanOrEqual(2);
      expect(screen.getByText(/No urgency records available/i)).toBeInTheDocument();
      expect(screen.getByText(/No warehouse inventory records available/i)).toBeInTheDocument();
      expect(screen.getAllByText(/No historical optimization runs available/i).length).toBe(2);
    });

    // Changing urgency filter triggers fresh API fetch with updated filter
    const selects = screen.getAllByRole('combobox');
    fireEvent.change(selects[3], { target: { value: 'Critical' } });
    await waitFor(() => {
      expect(analyticsApi.getOverview).toHaveBeenCalledTimes(2);
    });
  });
});
