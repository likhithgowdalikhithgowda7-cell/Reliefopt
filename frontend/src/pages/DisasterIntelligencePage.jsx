import React, { useState, useEffect, useCallback, useMemo } from 'react';
import {
  Globe,
  RefreshCw,
  AlertTriangle,
  CheckCircle2,
  Satellite,
  ShieldAlert,
  ExternalLink,
  MapPin,
  ClipboardCheck,
  X,
} from 'lucide-react';
import { disasterIntelligenceApi } from '../services/api';

const VERIFICATION_BADGE = {
  'Official Government Warning': { bg: '#fee2e2', color: '#991b1b' },
  'Confirmed Disaster Impact Report': { bg: '#ffedd5', color: '#9a3412' },
  'Field-Verified Disaster Report': { bg: '#dcfce7', color: '#166534' },
  'Satellite or Event Detection': { bg: '#e0f2fe', color: '#075985' },
};

const SOURCE_STATUS_BADGE = {
  connected: { bg: '#dcfce7', color: '#166534', label: 'Connected' },
  unconfigured: { bg: '#fef3c7', color: '#92400e', label: 'Credentials Required' },
  unavailable: { bg: '#fee2e2', color: '#991b1b', label: 'Unavailable' },
  error: { bg: '#fee2e2', color: '#991b1b', label: 'Error' },
  pending: { bg: '#e2e8f0', color: '#334155', label: 'Not Synced Yet' },
};

export default function DisasterIntelligencePage({ showNotification, onAlertsUpdated }) {
  const [summary, setSummary] = useState(null);
  const [events, setEvents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [selectedEvent, setSelectedEvent] = useState(null);

  const [filters, setFilters] = useState({
    state: '',
    disaster_type: '',
    severity: '',
    source_name: '',
    event_status: '',
  });

  const [assessmentForm, setAssessmentForm] = useState({
    assessment_type: 'Field-Reported',
    drinking_water_needed: false,
    drinking_water_notes: '',
    food_supplies_needed: false,
    food_supplies_notes: '',
    medical_kits_needed: false,
    medical_kits_notes: '',
    shelter_materials_needed: false,
    shelter_materials_notes: '',
    rescue_evacuation_needed: false,
    rescue_evacuation_notes: '',
    other_assistance_needed: false,
    other_assistance_notes: '',
    assessor_name: '',
    source_reference: '',
  });
  const [submittingAssessment, setSubmittingAssessment] = useState(false);

  const fetchData = useCallback(async () => {
    setLoading(true);
    const [sumRes, evtRes] = await Promise.all([
      disasterIntelligenceApi.getSummary(),
      disasterIntelligenceApi.listEvents(filters),
    ]);
    if (sumRes.success && sumRes.data) {
      setSummary(sumRes.data);
    }
    if (evtRes.success && Array.isArray(evtRes.data)) {
      setEvents(evtRes.data);
      if (selectedEvent) {
        const refreshed = evtRes.data.find((e) => e.id === selectedEvent.id);
        if (refreshed) setSelectedEvent(refreshed);
      }
    }
    setLoading(false);
  }, [filters]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  const handleSyncAll = async () => {
    setSyncing(true);
    const res = await disasterIntelligenceApi.syncAll();
    if (res.success && res.data) {
      showNotification?.(
        'success',
        `Synced sources: ${res.data.new_events_created} new, ${res.data.events_updated} updated, ${res.data.alerts_created} alert(s) generated.`
      );
      await fetchData();
      onAlertsUpdated?.();
    } else {
      showNotification?.('error', res.error || 'Failed to synchronize external disaster sources.');
    }
    setSyncing(false);
  };

  const handleSubmitAssessment = async (e) => {
    e.preventDefault();
    if (!selectedEvent) return;
    setSubmittingAssessment(true);
    const res = await disasterIntelligenceApi.submitAssessment(selectedEvent.id, assessmentForm);
    if (res.success && res.data) {
      setSelectedEvent(res.data);
      setEvents((prev) => prev.map((ev) => (ev.id === res.data.id ? res.data : ev)));
      showNotification?.('success', 'Verified assistance assessment saved.');
      setAssessmentForm((prev) => ({
        ...prev,
        drinking_water_notes: '',
        food_supplies_notes: '',
        medical_kits_notes: '',
        shelter_materials_notes: '',
        rescue_evacuation_notes: '',
        other_assistance_notes: '',
        source_reference: '',
      }));
    } else {
      showNotification?.('error', res.error || 'Failed to save assessment.');
    }
    setSubmittingAssessment(false);
  };

  const uniqueStates = useMemo(
    () => Array.from(new Set(events.map((e) => e.state).filter(Boolean))).sort(),
    [events]
  );

  return (
    <div className="page-container container">
      {/* Header */}
      <div className="page-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '16px' }}>
        <div style={{ minWidth: 0, flex: '1 1 320px' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '12px', marginBottom: '6px' }}>
            <span
              aria-hidden="true"
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                justifyContent: 'center',
                width: '38px',
                height: '38px',
                borderRadius: '10px',
                background: '#e0f2fe',
                color: '#0369a1',
                flexShrink: 0,
              }}
            >
              <Globe size={20} />
            </span>
            <h1 className="page-title" style={{ margin: 0 }}>India Disaster Intelligence</h1>
          </div>
          <p className="page-subtitle" style={{ margin: 0 }}>
            Automated monitoring of official NDMA SACHET warnings and NASA EONET natural-event detections.
          </p>
        </div>

        <div className="page-actions" style={{ display: 'flex', alignItems: 'center', gap: '12px', flexWrap: 'wrap' }}>
          <div style={{ fontSize: '0.82rem', color: 'var(--navy-600)' }}>
            <strong>Last Updated:</strong>{' '}
            {summary?.last_successful_sync
              ? new Date(summary.last_successful_sync).toLocaleString()
              : 'No successful sync yet'}
          </div>
          <button
            type="button"
            onClick={handleSyncAll}
            disabled={syncing}
            className="btn btn-primary btn-sm"
            style={{ gap: '6px' }}
          >
            <RefreshCw size={15} className={syncing ? 'spin-icon' : ''} />
            <span>{syncing ? 'Syncing Sources...' : 'Refresh All Sources'}</span>
          </button>
        </div>
      </div>

      {/* Summary Cards */}
      <div
        className="metrics-grid"
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(175px, 1fr))',
          gap: '14px',
          marginBottom: '20px',
          alignItems: 'stretch',
        }}
      >
        <div className="metric-card" style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between' }}>
          <span className="metric-label">Total Reported Events</span>
          <span className="metric-value">{summary?.total_events ?? 0}</span>
          <span className="metric-subtext">Active scenario scope</span>
        </div>
        <div className="metric-card" style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between' }}>
          <span className="metric-label">Active Official Warnings</span>
          <span className="metric-value" style={{ color: '#dc2626' }}>{summary?.active_official_warnings ?? 0}</span>
          <span className="metric-subtext">NDMA SACHET</span>
        </div>
        <div className="metric-card" style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between' }}>
          <span className="metric-label">Newly Detected Events</span>
          <span className="metric-value" style={{ color: '#0284c7' }}>{summary?.newly_detected_events ?? 0}</span>
          <span className="metric-subtext">Satellite / EONET detections</span>
        </div>
        <div className="metric-card" style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between' }}>
          <span className="metric-label">Confirmed Impact Reports</span>
          <span className="metric-value" style={{ color: '#16a34a' }}>{summary?.confirmed_impact_reports ?? 0}</span>
          <span className="metric-subtext">Official / Field-verified</span>
        </div>
        <div className="metric-card" style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between' }}>
          <span className="metric-label">Connected Sources</span>
          <span className="metric-value">
            {summary?.connected_sources_count ?? 0} / {summary?.total_sources_count ?? 2}
          </span>
          <span className="metric-subtext">Polling every {Math.round((summary?.polling_interval_seconds ?? 900) / 60)} min</span>
        </div>
        <div className="metric-card" style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between' }}>
          <span className="metric-label">Last Synchronization</span>
          <span className="metric-value" style={{ fontSize: '0.98rem' }}>
            {summary?.last_successful_sync
              ? new Date(summary.last_successful_sync).toLocaleTimeString()
              : 'Pending'}
          </span>
          <span className="metric-subtext">Automatic background feed</span>
        </div>
      </div>

      {/* Source Connection Status Panel */}
      <div className="card" style={{ padding: '18px', marginBottom: '20px' }}>
        <h3 style={{ margin: '0 0 12px', fontSize: '1rem', fontWeight: 700, color: 'var(--navy-900)' }}>
          External Source Connection Status
        </h3>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(250px, 1fr))', gap: '12px', alignItems: 'stretch' }}>
          {(summary?.sources || []).map((src) => {
            const badge = SOURCE_STATUS_BADGE[src.status] || SOURCE_STATUS_BADGE.pending;
            return (
              <div
                key={src.source_name}
                style={{
                  border: '1px solid #e2e8f0',
                  borderRadius: '8px',
                  padding: '12px 14px',
                  background: '#f8fafc',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: '6px',
                  minWidth: 0,
                }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px' }}>
                  <strong style={{ fontSize: '0.92rem', color: 'var(--navy-900)' }}>{src.source_name}</strong>
                  <span className="badge" style={{ background: badge.bg, color: badge.color, fontSize: '0.73rem', flexShrink: 0 }}>
                    {badge.label}
                  </span>
                </div>
                <div style={{ fontSize: '0.76rem', color: 'var(--navy-600)', overflowWrap: 'anywhere' }}>
                  {src.endpoint_url}
                </div>
                {src.error_message && (
                  <div style={{ marginTop: 'auto', fontSize: '0.78rem', color: '#b45309', background: '#fffbeb', padding: '7px 8px', borderRadius: '6px', overflowWrap: 'anywhere' }}>
                    {src.error_message}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* Filter Bar */}
      <div className="card" style={{ padding: '14px 16px', marginBottom: '20px' }}>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))', gap: '12px' }}>
          <select
            aria-label="Filter by State"
            className="form-select"
            value={filters.state}
            onChange={(e) => setFilters({ ...filters, state: e.target.value })}
          >
            <option value="">All States</option>
            {uniqueStates.map((st) => (
              <option key={st} value={st}>{st}</option>
            ))}
          </select>

          <select
            aria-label="Filter by Disaster Type"
            className="form-select"
            value={filters.disaster_type}
            onChange={(e) => setFilters({ ...filters, disaster_type: e.target.value })}
          >
            <option value="">All Disaster Types</option>
            <option value="Flood">Flood</option>
            <option value="Flash Flood">Flash Flood</option>
            <option value="Cyclone">Cyclone</option>
            <option value="Landslide">Landslide</option>
            <option value="Heavy Rainfall">Heavy Rainfall</option>
            <option value="Earthquake">Earthquake</option>
            <option value="Heatwave">Heatwave</option>
            <option value="Other">Other</option>
          </select>

          <select
            aria-label="Filter by Severity"
            className="form-select"
            value={filters.severity}
            onChange={(e) => setFilters({ ...filters, severity: e.target.value })}
          >
            <option value="">All Severities</option>
            <option value="Critical">Critical</option>
            <option value="High">High</option>
            <option value="Moderate">Moderate</option>
            <option value="Low">Low</option>
          </select>

          <select
            aria-label="Filter by Source"
            className="form-select"
            value={filters.source_name}
            onChange={(e) => setFilters({ ...filters, source_name: e.target.value })}
          >
            <option value="">All Sources</option>
            <option value="NDMA SACHET">NDMA SACHET</option>
            <option value="NASA EONET">NASA EONET</option>
          </select>

          <select
            aria-label="Filter by Status"
            className="form-select"
            value={filters.event_status}
            onChange={(e) => setFilters({ ...filters, event_status: e.target.value })}
          >
            <option value="">All Statuses</option>
            <option value="Active">Active</option>
            <option value="Updated">Updated</option>
            <option value="Closed">Closed</option>
            <option value="Cancelled">Cancelled</option>
          </select>
        </div>
      </div>

      {/* Main Content: Table + Selected Event Detail */}
      <div style={{ display: 'grid', gridTemplateColumns: selectedEvent ? 'minmax(0, 1.35fr) minmax(0, 1fr)' : 'minmax(0, 1fr)', gap: '20px', alignItems: 'start' }}>
        <div className="card" style={{ overflow: 'hidden', minWidth: 0 }}>
          <div className="table-responsive-wrapper">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Disaster Type</th>
                  <th>Event & Location</th>
                  <th>State / District</th>
                  <th>Severity</th>
                  <th>Source</th>
                  <th>Reported Date</th>
                  <th>Verification</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {loading ? (
                  <tr>
                    <td colSpan={8} style={{ textAlign: 'center', padding: '24px' }}>Loading disaster intelligence events...</td>
                  </tr>
                ) : events.length === 0 ? (
                  <tr>
                    <td colSpan={8} style={{ textAlign: 'center', padding: '24px', color: 'var(--navy-500)' }}>
                      No disaster events recorded for the active scenario and filters. Click "Refresh All Sources" to poll configured feeds.
                    </td>
                  </tr>
                ) : (
                  events.map((ev) => {
                    const verStyle = VERIFICATION_BADGE[ev.verification_status] || { bg: '#e2e8f0', color: '#334155' };
                    return (
                      <tr
                        key={ev.id}
                        onClick={() => setSelectedEvent(ev)}
                        style={{
                          cursor: 'pointer',
                          background: selectedEvent?.id === ev.id ? '#eff6ff' : undefined,
                        }}
                      >
                        <td><strong>{ev.disaster_type}</strong></td>
                        <td style={{ minWidth: '200px', whiteSpace: 'normal', wordBreak: 'break-word' }}>
                          <div style={{ fontWeight: 600 }}>{ev.event_title}</div>
                          <div style={{ fontSize: '0.78rem', color: 'var(--navy-500)' }}>
                            {ev.locality || ev.matched_village_name || 'Location details in panel'}
                          </div>
                        </td>
                        <td style={{ whiteSpace: 'normal' }}>
                          {ev.state || 'India'}
                          {ev.district ? ` / ${ev.district}` : ''}
                        </td>
                        <td>{ev.severity || 'Not Supplied'}</td>
                        <td>{ev.source_name}</td>
                        <td style={{ fontSize: '0.8rem' }}>
                          {ev.reported_at ? new Date(ev.reported_at).toLocaleString() : new Date(ev.retrieved_at).toLocaleString()}
                        </td>
                        <td>
                          <span className="badge" style={{ background: verStyle.bg, color: verStyle.color, fontSize: '0.73rem' }}>
                            {ev.verification_status}
                          </span>
                        </td>
                        <td>
                          <span className="badge" style={{ background: ev.event_status === 'Closed' ? '#e2e8f0' : '#dcfce7', color: ev.event_status === 'Closed' ? '#475569' : '#166534' }}>
                            {ev.event_status}
                          </span>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* Selected Event Detail & Assistance Requirement Assessment */}
        {selectedEvent && (
          <div className="card" style={{ padding: '18px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '12px' }}>
              <div>
                <h3 style={{ margin: 0, fontSize: '1.05rem' }}>{selectedEvent.event_title}</h3>
                <span style={{ fontSize: '0.78rem', color: 'var(--navy-500)' }}>
                  {selectedEvent.event_uid} · {selectedEvent.source_name}
                </span>
              </div>
              <button type="button" onClick={() => setSelectedEvent(null)} className="btn btn-secondary" style={{ padding: '4px 8px' }}>
                <X size={14} />
              </button>
            </div>

            <p style={{ fontSize: '0.86rem', color: 'var(--navy-700)', marginBottom: '12px' }}>
              {selectedEvent.description || 'No narrative description supplied by the external source.'}
            </p>

            <div style={{ fontSize: '0.82rem', display: 'grid', gap: '6px', marginBottom: '14px', background: '#f8fafc', padding: '10px', borderRadius: '8px' }}>
              <div><strong>Verification:</strong> {selectedEvent.verification_status}</div>
              <div><strong>Geographic Confidence:</strong> {selectedEvent.geographic_confidence}</div>
              <div>
                <strong>Coordinates:</strong>{' '}
                {selectedEvent.latitude != null && selectedEvent.longitude != null
                  ? `${selectedEvent.latitude.toFixed(4)}, ${selectedEvent.longitude.toFixed(4)}`
                  : 'Not Available'}
              </div>
              <div><strong>Village Match:</strong> {selectedEvent.location_match_note || 'Not matched'}</div>
              {selectedEvent.source_reference_url && (
                <div>
                  <a href={selectedEvent.source_reference_url} target="_blank" rel="noopener noreferrer" style={{ display: 'inline-flex', alignItems: 'center', gap: '4px', color: '#2563eb' }}>
                    <span>View Original Source Reference</span>
                    <ExternalLink size={12} />
                  </a>
                </div>
              )}
            </div>

            {/* Assistance Requirement Assessment */}
            <div style={{ borderTop: '1px solid #e2e8f0', paddingTop: '14px' }}>
              <h4 style={{ margin: '0 0 8px', fontSize: '0.95rem', display: 'flex', alignItems: 'center', gap: '6px' }}>
                <ClipboardCheck size={16} />
                <span>Assistance Requirement Assessment</span>
              </h4>

              {!selectedEvent.has_verified_assessment ? (
                <div style={{ background: '#fef3c7', color: '#92400e', padding: '10px', borderRadius: '8px', fontSize: '0.83rem', fontWeight: 600, marginBottom: '12px' }}>
                  Assistance requirements have not yet been verified.
                </div>
              ) : (
                <div style={{ display: 'grid', gap: '8px', marginBottom: '14px' }}>
                  {selectedEvent.assessments.map((a) => (
                    <div key={a.id} style={{ border: '1px solid #e2e8f0', borderRadius: '8px', padding: '10px', fontSize: '0.82rem' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '6px' }}>
                        <span className="badge" style={{ background: a.assessment_type === 'Officially Reported' ? '#dbeafe' : '#dcfce7', color: '#1e3a8a' }}>
                          {a.assessment_type}
                        </span>
                        <span style={{ color: 'var(--navy-500)' }}>{new Date(a.assessed_at).toLocaleString()}</span>
                      </div>
                      <div><strong>Assessor:</strong> {a.assessor_name} {a.source_reference ? `(${a.source_reference})` : ''}</div>
                      <ul style={{ margin: '6px 0 0 16px', padding: 0 }}>
                        {a.drinking_water_needed && <li>Drinking Water: {a.drinking_water_notes || 'Required'}</li>}
                        {a.food_supplies_needed && <li>Food & Essential Supplies: {a.food_supplies_notes || 'Required'}</li>}
                        {a.medical_kits_needed && <li>Emergency Medical Kits: {a.medical_kits_notes || 'Required'}</li>}
                        {a.shelter_materials_needed && <li>Shelter Materials: {a.shelter_materials_notes || 'Required'}</li>}
                        {a.rescue_evacuation_needed && <li>Rescue & Evacuation Support: {a.rescue_evacuation_notes || 'Required'}</li>}
                        {a.other_assistance_needed && <li>Other Assistance: {a.other_assistance_notes || 'Required'}</li>}
                      </ul>
                    </div>
                  ))}
                </div>
              )}

              {/* Field Assessment Form */}
              <form onSubmit={handleSubmitAssessment} style={{ display: 'grid', gap: '8px', fontSize: '0.82rem' }}>
                <div style={{ fontWeight: 600, color: 'var(--navy-800)' }}>Record Field / Official Assessment</div>
                <select
                  className="form-select"
                  value={assessmentForm.assessment_type}
                  onChange={(e) => setAssessmentForm({ ...assessmentForm, assessment_type: e.target.value })}
                >
                  <option value="Field-Reported">Field-Reported Requirements</option>
                  <option value="Officially Reported">Officially Reported Requirements</option>
                </select>
                {[
                  ['drinking_water_needed', 'drinking_water_notes', 'Drinking Water'],
                  ['food_supplies_needed', 'food_supplies_notes', 'Food and Essential Supplies'],
                  ['medical_kits_needed', 'medical_kits_notes', 'Emergency Medical Kits'],
                  ['shelter_materials_needed', 'shelter_materials_notes', 'Shelter Materials'],
                  ['rescue_evacuation_needed', 'rescue_evacuation_notes', 'Rescue and Evacuation Support'],
                  ['other_assistance_needed', 'other_assistance_notes', 'Other Assistance'],
                ].map(([flagKey, notesKey, label]) => (
                  <div key={flagKey} style={{ display: 'grid', gap: '4px' }}>
                    <label style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                      <input
                        type="checkbox"
                        checked={assessmentForm[flagKey]}
                        onChange={(e) => setAssessmentForm({ ...assessmentForm, [flagKey]: e.target.checked })}
                      />
                      <span>{label}</span>
                    </label>
                    {assessmentForm[flagKey] && (
                      <input
                        type="text"
                        className="form-input"
                        placeholder={`${label} verified notes (no fabricated quantities)`}
                        value={assessmentForm[notesKey]}
                        onChange={(e) => setAssessmentForm({ ...assessmentForm, [notesKey]: e.target.value })}
                      />
                    )}
                  </div>
                ))}
                <input
                  type="text"
                  className="form-input"
                  placeholder="Assessor Name *"
                  value={assessmentForm.assessor_name}
                  onChange={(e) => setAssessmentForm({ ...assessmentForm, assessor_name: e.target.value })}
                  required
                />
                <input
                  type="text"
                  className="form-input"
                  placeholder="Source Reference (e.g. District Collector Report)"
                  value={assessmentForm.source_reference}
                  onChange={(e) => setAssessmentForm({ ...assessmentForm, source_reference: e.target.value })}
                />
                <button type="submit" disabled={submittingAssessment} className="btn btn-primary">
                  {submittingAssessment ? 'Saving...' : 'Save Verified Assessment'}
                </button>
              </form>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
