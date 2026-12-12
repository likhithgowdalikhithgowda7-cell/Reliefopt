import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import DisasterMonitoringPage from '../pages/DisasterMonitoringPage';
import { disasterMonitoringApi, villagesApi } from '../services/api';

vi.mock('../services/api', async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    disasterMonitoringApi: {
      list: vi.fn(),
      create: vi.fn(),
      update: vi.fn(),
      delete: vi.fn(),
      getLiveWeather: vi.fn(),
    },
    villagesApi: {
      list: vi.fn(),
    },
  };
});

const mockVillages = [
  { id: 7, name: 'Ahatguri Relief Camp', district: 'Majuli', latitude: 26.9612, longitude: 94.1843, is_active: true },
];

const mockRecords = [
  {
    id: 1,
    scenario_id: 'original',
    disaster_type: 'Flood',
    village_id: 7,
    village_name: 'Ahatguri Relief Camp',
    village_district: 'Majuli',
    location_name: 'Ahatguri Relief Camp (Majuli)',
    severity: 'Critical',
    people_affected: 1450,
    observed_at: '2026-11-30T10:30:00Z',
    rainfall_intensity_mm_hr: 58.0,
    water_level_m: 4.5,
    water_level_change_m_hr: 0.3,
    data_source: 'manual',
  },
];

describe('DisasterMonitoringPage Component', () => {
  const mockNotify = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
    disasterMonitoringApi.list.mockResolvedValue({ success: true, data: mockRecords });
    villagesApi.list.mockResolvedValue({ success: true, data: mockVillages });
  });

  it('renders monitoring observations table with units and severity badges', async () => {
    render(<DisasterMonitoringPage showNotification={mockNotify} />);

    await waitFor(() => {
      expect(screen.getByText('Disaster Monitoring Parameters')).toBeInTheDocument();
      expect(screen.getByText('Ahatguri Relief Camp (Majuli)')).toBeInTheDocument();
      expect(screen.getByText('Rainfall: 58 mm/hr')).toBeInTheDocument();
      expect(screen.getByText('Water Level: 4.5 m')).toBeInTheDocument();
      expect(screen.getByText('Change: +0.3 m/hr')).toBeInTheDocument();
    });
  });

  it('dynamically switches parameter fields for Flood, Landslide, and Cyclone', async () => {
    render(<DisasterMonitoringPage showNotification={mockNotify} />);

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Add Observation/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Add Observation/i }));

    // Default: Flood
    expect(screen.getByLabelText(/Water Level \(metres\)/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Water Level Change \(metres\/hour\)/i)).toBeInTheDocument();

    // Switch to Landslide
    fireEvent.change(screen.getByLabelText(/Disaster Type \*/i), {
      target: { value: 'Landslide' },
    });
    expect(screen.getByLabelText(/Soil Moisture \(%\)/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Ground Movement \(mm\)/i)).toBeInTheDocument();
    expect(screen.queryByLabelText(/Water Level \(metres\)/i)).not.toBeInTheDocument();

    // Switch to Cyclone
    fireEvent.change(screen.getByLabelText(/Disaster Type \*/i), {
      target: { value: 'Cyclone' },
    });
    expect(screen.getByLabelText(/Wind Speed \(km\/hour\)/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Atmospheric Pressure \(hPa\)/i)).toBeInTheDocument();
    expect(screen.queryByLabelText(/Soil Moisture \(%\)/i)).not.toBeInTheDocument();
  });

  it('validates against negative measurements and submits valid Cyclone observation', async () => {
    disasterMonitoringApi.create.mockResolvedValue({ success: true, data: { id: 2 } });

    render(<DisasterMonitoringPage showNotification={mockNotify} />);
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Add Observation/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Add Observation/i }));
    fireEvent.change(screen.getByLabelText(/Disaster Type \*/i), {
      target: { value: 'Cyclone' },
    });

    // Try negative wind speed
    fireEvent.change(screen.getByLabelText(/Wind Speed \(km\/hour\)/i), {
      target: { value: '-20' },
    });
    fireEvent.submit(screen.getByRole('button', { name: /Record Observation/i }).closest('form'));

    expect(mockNotify).toHaveBeenCalledWith('error', 'Wind speed cannot be negative.');
    expect(disasterMonitoringApi.create).not.toHaveBeenCalled();

    // Fix wind speed and submit
    fireEvent.change(screen.getByLabelText(/Wind Speed \(km\/hour\)/i), {
      target: { value: '140' },
    });
    fireEvent.change(screen.getByLabelText(/Atmospheric Pressure \(hPa\)/i), {
      target: { value: '965' },
    });
    fireEvent.submit(screen.getByRole('button', { name: /Record Observation/i }).closest('form'));

    await waitFor(() => {
      expect(disasterMonitoringApi.create).toHaveBeenCalledWith(
        expect.objectContaining({
          disaster_type: 'Cyclone',
          wind_speed_km_hr: 140,
          atmospheric_pressure_hpa: 965,
          data_source: 'manual',
        })
      );
    });
  });

  it('fetches live weather, displays Not Available for missing fields, and allows user-confirmed save', async () => {
    disasterMonitoringApi.getLiveWeather.mockResolvedValue({
      success: true,
      data: {
        village_id: 7,
        village_name: 'Ahatguri Relief Camp',
        village_district: 'Majuli',
        latitude: 26.9612,
        longitude: 94.1843,
        scenario_id: 'original',
        retrieved_at: '2026-11-30T15:00:00Z',
        disclaimer: 'External weather data reflects meteorological conditions only.',
        open_meteo: {
          source_name: 'Open-Meteo Weather API',
          status: 'ok',
          source_timestamp: '2026-11-30T14:45',
          current: {
            temperature_c: 19.2,
            precipitation_mm: 1.5,
            wind_speed_km_hr: 8.4,
            atmospheric_pressure_hpa: 1010.2,
            soil_moisture_pct: null,
          },
          forecast_hourly: [
            { time: '2026-11-30T16:00', is_forecast: true, precipitation_mm: 2.0, wind_speed_km_hr: 9.0 },
          ],
        },
      },
    });

    render(<DisasterMonitoringPage showNotification={mockNotify} />);
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Fetch Live Weather/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Fetch Live Weather/i }));

    await waitFor(() => {
      expect(screen.getByText('Open-Meteo Weather API')).toBeInTheDocument();
      expect(screen.getByText('1.5 mm')).toBeInTheDocument();
      expect(screen.getByText('8.4 km/hour')).toBeInTheDocument();
      expect(screen.getByText('Not Available')).toBeInTheDocument();
    });

    // User clicks Save as Monitoring Observation (does not auto-save until user confirms)
    expect(disasterMonitoringApi.create).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: /Save as Monitoring Observation/i }));
    expect(screen.getByText('Add Disaster Monitoring Observation')).toBeInTheDocument();
  });

  it('displays clear error banner when live weather request fails', async () => {
    disasterMonitoringApi.getLiveWeather.mockResolvedValue({
      success: false,
      error: 'Request timed out after 15 seconds.',
    });

    render(<DisasterMonitoringPage showNotification={mockNotify} />);
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Fetch Live Weather/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Fetch Live Weather/i }));

    await waitFor(() => {
      expect(screen.getByText(/Request timed out after 15 seconds\./i)).toBeInTheDocument();
    });
  });
});
