import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import ScenarioBar from '../components/ScenarioBar';
import App from '../App';
import { optimizationApi, dashboardApi, alertsApi, checkBackendHealth } from '../services/api';

vi.mock('../services/api', async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    checkBackendHealth: vi.fn(),
    optimizationApi: {
      ...actual.optimizationApi,
      getScenarios: vi.fn(),
      seedScenario: vi.fn(),
    },
    dashboardApi: {
      ...actual.dashboardApi,
      getSummary: vi.fn(),
    },
    alertsApi: {
      ...actual.alertsApi,
      list: vi.fn(),
      getSummary: vi.fn(),
    },
  };
});

const mockScenarios = [
  {
    key: 'original',
    title: 'Original Project Data',
    is_demo: false,
    warehouses_count: 6,
    villages_count: 7,
    inventory_count: 16,
    demands_count: 17,
    transport_costs_count: 42,
    expected_routes_count: 42,
  },
  {
    key: 'odisha_cyclone',
    title: 'Odisha Coastal Cyclone Emergency',
    is_demo: true,
    warehouses_count: 2,
    villages_count: 3,
    inventory_count: 5,
    demands_count: 6,
    transport_costs_count: 6,
    expected_routes_count: 6,
  },
];

describe('ScenarioBar Component', () => {
  it('displays Original Project Data badge and counts by default', () => {
    render(
      <ScenarioBar
        scenarios={mockScenarios}
        activeScenarioId="original"
        onSelectScenario={vi.fn()}
      />
    );

    expect(screen.getByText('Original Project Data (Default)')).toBeInTheDocument();
    expect(screen.getByText('42')).toBeInTheDocument();
    expect(screen.getByLabelText('Select Disaster Scenario')).toHaveValue('original');
  });

  it('displays Demonstration Scenario Data badge when a demo scenario is active', () => {
    render(
      <ScenarioBar
        scenarios={mockScenarios}
        activeScenarioId="odisha_cyclone"
        onSelectScenario={vi.fn()}
      />
    );

    expect(screen.getByText('Demonstration Scenario Data (Synthetic)')).toBeInTheDocument();
    expect(screen.getByLabelText('Select Disaster Scenario')).toHaveValue('odisha_cyclone');
  });

  it('calls onSelectScenario when user switches scenario', () => {
    const onSelect = vi.fn();
    render(
      <ScenarioBar
        scenarios={mockScenarios}
        activeScenarioId="original"
        onSelectScenario={onSelect}
      />
    );

    fireEvent.change(screen.getByLabelText('Select Disaster Scenario'), {
      target: { value: 'odisha_cyclone' },
    });

    expect(onSelect).toHaveBeenCalledWith('odisha_cyclone');
  });

  it('hides the five dataset statistics when showCounts is false while keeping selector and badge visible', () => {
    render(
      <ScenarioBar
        scenarios={mockScenarios}
        activeScenarioId="original"
        onSelectScenario={vi.fn()}
        showCounts={false}
      />
    );

    expect(screen.getByText('Original Project Data (Default)')).toBeInTheDocument();
    expect(screen.getByLabelText('Select Disaster Scenario')).toHaveValue('original');
    expect(screen.queryByLabelText('Scenario Entity Counts')).not.toBeInTheDocument();
  });
});

describe('App ScenarioBar Integration', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.location.hash = '#dashboard';
    checkBackendHealth.mockResolvedValue({ success: true, data: { status: 'healthy' } });
    optimizationApi.getScenarios.mockResolvedValue({
      success: true,
      data: mockScenarios,
    });
    optimizationApi.seedScenario.mockResolvedValue({ success: true, data: {} });
    alertsApi.getSummary.mockResolvedValue({
      success: true,
      data: { unread_count: 0, active_count: 0, acknowledged_count: 0, critical_active_count: 0 },
    });
    alertsApi.list.mockResolvedValue({ success: true, data: [] });
    dashboardApi.getSummary.mockResolvedValue({
      success: true,
      data: {
        total_warehouses: 6,
        total_active_villages: 7,
        total_supply_types: 7,
        total_available_inventory: 7625,
        total_recorded_demand: 4820,
        critical_urgency_demands: 4,
        demand_by_urgency: { Low: 3, Medium: 4, High: 4, Critical: 4 },
        is_empty: false,
      },
    });
  });

  it('fetches scenarios via optimizationApi.getScenarios and displays real Original counts', async () => {
    render(<App />);

    await waitFor(() => {
      expect(optimizationApi.getScenarios).toHaveBeenCalled();
    });

    await waitFor(() => {
      expect(screen.getByText('42')).toBeInTheDocument();
      expect(screen.getByText('16')).toBeInTheDocument();
      expect(screen.getByText('17')).toBeInTheDocument();
    });
  });

  it('shows dataset counts on Dashboard, hides them on Home and Data Management pages, and keeps dataset selector visible', async () => {
    window.location.hash = '#landing';
    render(<App />);

    // Home page: selector visible, 5-statistic bar hidden
    await waitFor(() => {
      expect(screen.getByLabelText('Select Disaster Scenario')).toBeInTheDocument();
    });
    expect(screen.queryByLabelText('Scenario Entity Counts')).not.toBeInTheDocument();

    // Navigate to Dashboard: 5-statistic bar visible
    fireEvent.click(screen.getAllByRole('button', { name: /Dashboard/i })[0]);
    await waitFor(() => {
      expect(screen.getByLabelText('Scenario Entity Counts')).toBeInTheDocument();
    });

    // Navigate to Warehouses via Data Management dropdown: 5-statistic bar hidden, selector still visible
    fireEvent.click(screen.getByRole('button', { name: /Data Management/i }));
    fireEvent.click(screen.getByRole('menuitem', { name: 'Warehouses' }));
    await waitFor(() => {
      expect(screen.queryByLabelText('Scenario Entity Counts')).not.toBeInTheDocument();
    });
    expect(screen.getByLabelText('Select Disaster Scenario')).toBeInTheDocument();

    // Scenario switching still works
    fireEvent.change(screen.getByLabelText('Select Disaster Scenario'), {
      target: { value: 'odisha_cyclone' },
    });
    await waitFor(() => {
      expect(screen.getByLabelText('Select Disaster Scenario')).toHaveValue('odisha_cyclone');
    });
  });
});
