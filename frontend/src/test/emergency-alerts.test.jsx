import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import EmergencyAlertsPage from '../pages/EmergencyAlertsPage';
import { alertsApi } from '../services/api';

vi.mock('../services/api', async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    alertsApi: {
      list: vi.fn(),
      getSummary: vi.fn(),
      markRead: vi.fn(),
      markAllRead: vi.fn(),
      acknowledge: vi.fn(),
      getThresholds: vi.fn(),
      updateThreshold: vi.fn(),
    },
  };
});

const mockAlerts = [
  {
    id: 1,
    scenario_id: 'original',
    disaster_type: 'Flood',
    village_name: 'Ahatguri Relief Camp',
    village_district: 'Majuli',
    location_name: 'Ahatguri Relief Camp (Majuli)',
    severity: 'High',
    status: 'Active',
    is_read: false,
    is_acknowledged: false,
    data_source: 'open_meteo',
    triggered_rules: ['Rainfall Intensity: 40.0 mm/hour >= High threshold (35.0 mm/hour)'],
    created_at: '2026-11-30T15:00:00Z',
  },
];

const mockThresholds = [
  {
    id: 1,
    disaster_type: 'Flood',
    parameter_name: 'rainfall_intensity_mm_hr',
    parameter_label: 'Rainfall Intensity',
    unit: 'mm/hour',
    comparison_operator: '>=',
    low_threshold: 5,
    moderate_threshold: 15,
    high_threshold: 35,
    critical_threshold: 65,
    is_active: true,
  },
];

describe('EmergencyAlertsPage Component', () => {
  const mockNotify = vi.fn();
  const mockOnUpdated = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
    alertsApi.list.mockResolvedValue({ success: true, data: mockAlerts });
    alertsApi.getSummary.mockResolvedValue({
      success: true,
      data: { unread_count: 1, active_count: 1, acknowledged_count: 0, critical_active_count: 0 },
    });
    alertsApi.getThresholds.mockResolvedValue({ success: true, data: mockThresholds });
    alertsApi.markRead.mockResolvedValue({ success: true, data: { ...mockAlerts[0], is_read: true } });
    alertsApi.acknowledge.mockResolvedValue({
      success: true,
      data: { ...mockAlerts[0], status: 'Acknowledged', is_acknowledged: true, is_read: true },
    });
  });

  it('renders active alerts, system disclaimer, and triggering rules', async () => {
    render(<EmergencyAlertsPage showNotification={mockNotify} onAlertsUpdated={mockOnUpdated} />);

    await waitFor(() => {
      expect(screen.getByText(/Alert Information:/i)).toBeInTheDocument();
      expect(screen.getByText(/Ahatguri Relief Camp \(Majuli\)/i)).toBeInTheDocument();
      expect(screen.getByText(/Rainfall Intensity: 40\.0 mm\/hour >= High threshold/i)).toBeInTheDocument();
      expect(screen.getByText('Unread')).toBeInTheDocument();
    });
  });

  it('allows marking an alert as read and acknowledging it', async () => {
    render(<EmergencyAlertsPage showNotification={mockNotify} onAlertsUpdated={mockOnUpdated} />);

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Mark Read/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Mark Read/i }));
    await waitFor(() => {
      expect(alertsApi.markRead).toHaveBeenCalledWith(1);
    });

    fireEvent.click(screen.getByRole('button', { name: /Acknowledge/i }));
    await waitFor(() => {
      expect(alertsApi.acknowledge).toHaveBeenCalledWith(1);
    });
  });

  it('displays configurable thresholds tab', async () => {
    render(<EmergencyAlertsPage showNotification={mockNotify} onAlertsUpdated={mockOnUpdated} />);

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Configurable Thresholds/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Configurable Thresholds/i }));
    expect(screen.getByText('Rainfall Intensity')).toBeInTheDocument();
    expect(screen.getByText('65')).toBeInTheDocument();
  });
});
