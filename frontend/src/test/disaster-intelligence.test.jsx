import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import DisasterIntelligencePage from '../pages/DisasterIntelligencePage';
import { disasterIntelligenceApi } from '../services/api';

vi.mock('../services/api', () => ({
  disasterIntelligenceApi: {
    getSummary: vi.fn(),
    listEvents: vi.fn(),
    getEvent: vi.fn(),
    syncAll: vi.fn(),
    submitAssessment: vi.fn(),
    updateStatus: vi.fn(),
  },
}));

describe('India Disaster Intelligence Page (DisasterIntelligencePage.jsx)', () => {
  const mockNotify = vi.fn();
  const mockAlertsUpdated = vi.fn();

  const mockSummary = {
    total_events: 2,
    active_official_warnings: 1,
    newly_detected_events: 1,
    confirmed_impact_reports: 0,
    connected_sources_count: 2,
    total_sources_count: 2,
    last_successful_sync: '2026-12-11T10:00:00Z',
    polling_interval_seconds: 900,
    sources: [
      {
        source_name: 'NDMA SACHET',
        endpoint_url: 'https://sachet.ndma.gov.in/cap_public_website/rss/rss_india.xml',
        requires_credentials: false,
        credentials_configured: true,
        status: 'connected',
        error_message: null,
        events_fetched_count: 25,
        new_events_count: 1,
      },
      {
        source_name: 'NASA EONET',
        endpoint_url: 'https://eonet.gsfc.nasa.gov/api/v3/events',
        requires_credentials: false,
        credentials_configured: true,
        status: 'connected',
        error_message: null,
        events_fetched_count: 1,
        new_events_count: 1,
      },
    ],
  };

  const mockEvents = [
    {
      id: 1,
      scenario_id: 'original',
      event_uid: 'evt_ndma1',
      external_source_id: 'ndma-101',
      source_name: 'NDMA SACHET',
      source_reference_url: 'https://sachet.ndma.gov.in/alert/101',
      disaster_type: 'Flood',
      event_title: 'Severe Flood Warning in Majuli',
      description: 'Water level above danger mark.',
      state: 'Assam',
      district: 'Majuli',
      locality: 'Majuli',
      latitude: 26.95,
      longitude: 94.16,
      severity: 'Critical',
      event_status: 'Active',
      verification_status: 'Official Government Warning',
      geographic_confidence: 'Exact Coordinates',
      matched_village_id: 1,
      matched_village_name: 'Majuli',
      location_match_note: 'Matched by location name',
      reported_at: '2026-12-11T08:00:00Z',
      retrieved_at: '2026-12-11T10:00:00Z',
      last_updated_at: '2026-12-11T10:00:00Z',
      assessments: [],
      has_verified_assessment: false,
    },
  ];

  beforeEach(() => {
    vi.clearAllMocks();
    disasterIntelligenceApi.getSummary.mockResolvedValue({ success: true, data: mockSummary });
    disasterIntelligenceApi.listEvents.mockResolvedValue({ success: true, data: mockEvents });
  });

  it('renders summary cards, source statuses, event table, and unverified assessment state', async () => {
    render(<DisasterIntelligencePage showNotification={mockNotify} onAlertsUpdated={mockAlertsUpdated} />);

    await waitFor(() => {
      expect(screen.getByText('India Disaster Intelligence')).toBeInTheDocument();
      expect(screen.getByText('Severe Flood Warning in Majuli')).toBeInTheDocument();
      expect(screen.getByText('2 / 2')).toBeInTheDocument();
      expect(screen.queryByText('Credentials Required')).not.toBeInTheDocument();
    });

    // Click event row to open details & Assistance Assessment
    fireEvent.click(screen.getByText('Severe Flood Warning in Majuli'));
    await waitFor(() => {
      expect(screen.getByText(/Assistance requirements have not yet been verified\./i)).toBeInTheDocument();
    });

    // Submit field assessment
    disasterIntelligenceApi.submitAssessment.mockResolvedValue({
      success: true,
      data: {
        ...mockEvents[0],
        has_verified_assessment: true,
        assessments: [
          {
            id: 10,
            scenario_id: 'original',
            disaster_event_id: 1,
            assessment_type: 'Field-Reported',
            drinking_water_needed: true,
            drinking_water_notes: 'Handpumps flooded',
            food_supplies_needed: false,
            medical_kits_needed: false,
            shelter_materials_needed: false,
            rescue_evacuation_needed: false,
            other_assistance_needed: false,
            assessor_name: 'DDMA Officer',
            source_reference: 'SitRep 1',
            assessed_at: '2026-12-11T11:00:00Z',
          },
        ],
      },
    });

    fireEvent.change(screen.getByPlaceholderText(/Assessor Name \*/i), { target: { value: 'DDMA Officer' } });
    fireEvent.click(screen.getByRole('button', { name: /Save Verified Assessment/i }));

    await waitFor(() => {
      expect(disasterIntelligenceApi.submitAssessment).toHaveBeenCalledTimes(1);
      expect(screen.getByText(/DDMA Officer/i)).toBeInTheDocument();
    });
  });

  it('triggers manual Refresh All Sources sync', async () => {
    disasterIntelligenceApi.syncAll.mockResolvedValue({
      success: true,
      data: { new_events_created: 1, events_updated: 0, alerts_created: 1 },
    });

    render(<DisasterIntelligencePage showNotification={mockNotify} onAlertsUpdated={mockAlertsUpdated} />);
    await waitFor(() => expect(screen.getByRole('button', { name: /Refresh All Sources/i })).toBeInTheDocument());

    fireEvent.click(screen.getByRole('button', { name: /Refresh All Sources/i }));
    await waitFor(() => {
      expect(disasterIntelligenceApi.syncAll).toHaveBeenCalledTimes(1);
      expect(mockAlertsUpdated).toHaveBeenCalledTimes(1);
    });
  });
});
