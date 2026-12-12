import React, { useState, useEffect, useCallback } from 'react';
import {
  Activity,
  Plus,
  RefreshCw,
  Edit2,
  Trash2,
  Filter,
  MapPin,
  Users,
  CloudRain,
  Wind,
  Mountain,
  AlertTriangle,
  Database,
  Radio,
  Clock,
  CheckCircle2,
  BookmarkPlus,
} from 'lucide-react';
import { disasterMonitoringApi, villagesApi } from '../services/api';
import Modal from '../components/Modal';
import EmptyState from '../components/EmptyState';

const DISASTER_TYPES = ['Flood', 'Landslide', 'Cyclone'];
const SEVERITY_LEVELS = ['Low', 'Moderate', 'High', 'Critical'];

function getDefaultDateTimeLocal() {
  const now = new Date();
  const offsetMs = now.getTimezoneOffset() * 60000;
  return new Date(now.getTime() - offsetMs).toISOString().slice(0, 16);
}

function toDateTimeLocal(isoString) {
  if (!isoString) return getDefaultDateTimeLocal();
  const d = new Date(isoString);
  if (Number.isNaN(d.getTime())) return getDefaultDateTimeLocal();
  const offsetMs = d.getTimezoneOffset() * 60000;
  return new Date(d.getTime() - offsetMs).toISOString().slice(0, 16);
}

function createInitialForm(villages = []) {
  return {
    disaster_type: 'Flood',
    village_id: villages.length > 0 ? String(villages[0].id) : '',
    location_name: '',
    severity: 'High',
    people_affected: '0',
    observed_at: getDefaultDateTimeLocal(),
    rainfall_intensity_mm_hr: '',
    water_level_m: '',
    water_level_change_m_hr: '',
    soil_moisture_pct: '',
    ground_movement_mm: '',
    wind_speed_km_hr: '',
    atmospheric_pressure_hpa: '',
    data_source: 'manual',
    source_timestamp: null,
    retrieved_at: null,
    is_forecast: false,
    notes: '',
  };
}

export default function DisasterMonitoringPage({ showNotification, onAlertsUpdated }) {
  const [records, setRecords] = useState([]);
  const [villages, setVillages] = useState([]);
  const [loading, setLoading] = useState(true);
  const [typeFilter, setTypeFilter] = useState('All');
  const [severityFilter, setSeverityFilter] = useState('All');

  // Live External Weather Feed state
  const [weatherVillageId, setWeatherVillageId] = useState('');
  const [loadingWeather, setLoadingWeather] = useState(false);
  const [weatherError, setWeatherError] = useState(null);
  const [liveWeather, setLiveWeather] = useState(null);

  const [isModalOpen, setIsModalOpen] = useState(false);
  const [editingRecord, setEditingRecord] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [formData, setFormData] = useState(createInitialForm());

  const fetchData = useCallback(async () => {
    setLoading(true);
    const filters = {};
    if (typeFilter !== 'All') filters.disaster_type = typeFilter;
    if (severityFilter !== 'All') filters.severity = severityFilter;

    const [recRes, vilRes] = await Promise.all([
      disasterMonitoringApi.list(filters),
      villagesApi.list(true),
    ]);

    if (recRes.success && Array.isArray(recRes.data)) {
      setRecords(recRes.data);
    }
    if (vilRes.success && Array.isArray(vilRes.data)) {
      setVillages(vilRes.data);
      setWeatherVillageId((prev) =>
        prev || (vilRes.data.length > 0 ? String(vilRes.data[0].id) : '')
      );
    }
    setLoading(false);
  }, [typeFilter, severityFilter]);

  const handleFetchLiveWeather = async () => {
    if (!weatherVillageId) {
      setWeatherError('Please select an affected village with valid coordinates.');
      return;
    }
    setLoadingWeather(true);
    setWeatherError(null);
    const res = await disasterMonitoringApi.getLiveWeather(weatherVillageId);
    if (res.success && res.data) {
      setLiveWeather(res.data);
      onAlertsUpdated?.();
      if (res.data.open_meteo?.status === 'error') {
        setWeatherError(res.data.open_meteo.error || 'Open-Meteo returned an error.');
      }
    } else {
      setLiveWeather(null);
      setWeatherError(res.error || 'Failed to fetch live weather information.');
    }
    setLoadingWeather(false);
  };

  const handleSaveLiveWeatherAsObservation = () => {
    if (!liveWeather || !liveWeather.open_meteo?.current) return;
    const cur = liveWeather.open_meteo.current;
    const obsTime = liveWeather.open_meteo.source_timestamp
      ? toDateTimeLocal(liveWeather.open_meteo.source_timestamp)
      : getDefaultDateTimeLocal();

    setEditingRecord(null);
    setFormData({
      disaster_type: 'Flood',
      village_id: String(liveWeather.village_id),
      location_name: `${liveWeather.village_name} (${liveWeather.village_district})`,
      severity: 'Moderate',
      people_affected: '0',
      observed_at: obsTime,
      rainfall_intensity_mm_hr:
        cur.precipitation_mm != null ? String(cur.precipitation_mm) : '',
      water_level_m: '',
      water_level_change_m_hr: '',
      soil_moisture_pct:
        cur.soil_moisture_pct != null ? String(cur.soil_moisture_pct) : '',
      ground_movement_mm: '',
      wind_speed_km_hr:
        cur.wind_speed_km_hr != null ? String(cur.wind_speed_km_hr) : '',
      atmospheric_pressure_hpa:
        cur.atmospheric_pressure_hpa != null ? String(cur.atmospheric_pressure_hpa) : '',
      data_source: 'open_meteo',
      source_timestamp: liveWeather.open_meteo.source_timestamp || null,
      retrieved_at: liveWeather.retrieved_at || null,
      is_forecast: false,
      notes: `Imported from Open-Meteo live weather snapshot (retrieved ${new Date(liveWeather.retrieved_at).toLocaleString()}).`,
    });
    setIsModalOpen(true);
  };

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  const handleOpenAdd = () => {
    setEditingRecord(null);
    setFormData(createInitialForm(villages));
    setIsModalOpen(true);
  };

  const handleOpenEdit = (record) => {
    setEditingRecord(record);
    setFormData({
      disaster_type: record.disaster_type || 'Flood',
      village_id: record.village_id != null ? String(record.village_id) : '',
      location_name: record.location_name || '',
      severity: record.severity || 'High',
      people_affected: record.people_affected != null ? String(record.people_affected) : '0',
      observed_at: toDateTimeLocal(record.observed_at),
      rainfall_intensity_mm_hr:
        record.rainfall_intensity_mm_hr != null ? String(record.rainfall_intensity_mm_hr) : '',
      water_level_m: record.water_level_m != null ? String(record.water_level_m) : '',
      water_level_change_m_hr:
        record.water_level_change_m_hr != null ? String(record.water_level_change_m_hr) : '',
      soil_moisture_pct:
        record.soil_moisture_pct != null ? String(record.soil_moisture_pct) : '',
      ground_movement_mm:
        record.ground_movement_mm != null ? String(record.ground_movement_mm) : '',
      wind_speed_km_hr:
        record.wind_speed_km_hr != null ? String(record.wind_speed_km_hr) : '',
      atmospheric_pressure_hpa:
        record.atmospheric_pressure_hpa != null ? String(record.atmospheric_pressure_hpa) : '',
      data_source: record.data_source || 'manual',
      source_timestamp: record.source_timestamp || null,
      retrieved_at: record.retrieved_at || null,
      is_forecast: Boolean(record.is_forecast),
      notes: record.notes || '',
    });
    setIsModalOpen(true);
  };

  const parseOptionalNonNegative = (rawValue, label) => {
    if (rawValue === '' || rawValue === null || rawValue === undefined) return { ok: true, value: null };
    const num = Number(rawValue);
    if (Number.isNaN(num) || num < 0) {
      return { ok: false, error: `${label} cannot be negative.` };
    }
    return { ok: true, value: num };
  };

  const handleSubmit = async (e) => {
    e.preventDefault();

    const hasVillage = formData.village_id !== '';
    const hasCustomLoc = formData.location_name.trim() !== '';
    if (!hasVillage && !hasCustomLoc) {
      showNotification?.('error', 'Please select an affected village or enter a location name.');
      return;
    }

    const people = Number(formData.people_affected);
    if (!Number.isInteger(people) || people < 0) {
      showNotification?.('error', 'People affected must be a non-negative whole number.');
      return;
    }

    if (!formData.observed_at) {
      showNotification?.('error', 'Observation date and time is required.');
      return;
    }

    const rainfall = parseOptionalNonNegative(formData.rainfall_intensity_mm_hr, 'Rainfall intensity');
    if (!rainfall.ok) return showNotification?.('error', rainfall.error);

    let waterLevel = { ok: true, value: null };
    let waterLevelChange = null;
    let soilMoisture = { ok: true, value: null };
    let groundMovement = { ok: true, value: null };
    let windSpeed = { ok: true, value: null };
    let pressure = { ok: true, value: null };

    if (formData.disaster_type === 'Flood') {
      waterLevel = parseOptionalNonNegative(formData.water_level_m, 'Water level');
      if (!waterLevel.ok) return showNotification?.('error', waterLevel.error);

      if (formData.water_level_change_m_hr !== '') {
        const parsedChange = Number(formData.water_level_change_m_hr);
        if (Number.isNaN(parsedChange)) {
          return showNotification?.('error', 'Water level change must be a valid number.');
        }
        waterLevelChange = parsedChange;
      }
    } else if (formData.disaster_type === 'Landslide') {
      soilMoisture = parseOptionalNonNegative(formData.soil_moisture_pct, 'Soil moisture');
      if (!soilMoisture.ok) return showNotification?.('error', soilMoisture.error);
      if (soilMoisture.value !== null && soilMoisture.value > 100) {
        return showNotification?.('error', 'Soil moisture (%) must be between 0 and 100.');
      }

      groundMovement = parseOptionalNonNegative(formData.ground_movement_mm, 'Ground movement');
      if (!groundMovement.ok) return showNotification?.('error', groundMovement.error);
    } else if (formData.disaster_type === 'Cyclone') {
      windSpeed = parseOptionalNonNegative(formData.wind_speed_km_hr, 'Wind speed');
      if (!windSpeed.ok) return showNotification?.('error', windSpeed.error);

      if (formData.atmospheric_pressure_hpa !== '') {
        const p = Number(formData.atmospheric_pressure_hpa);
        if (Number.isNaN(p) || p <= 0 || p > 1100) {
          return showNotification?.(
            'error',
            'Atmospheric pressure (hPa) must be between 1 and 1100.'
          );
        }
        pressure = { ok: true, value: p };
      }
    }

    const payload = {
      disaster_type: formData.disaster_type,
      village_id: hasVillage ? parseInt(formData.village_id, 10) : null,
      location_name: hasCustomLoc ? formData.location_name.trim() : null,
      severity: formData.severity,
      people_affected: people,
      observed_at: new Date(formData.observed_at).toISOString(),
      rainfall_intensity_mm_hr: rainfall.value,
      water_level_m: waterLevel.value,
      water_level_change_m_hr: waterLevelChange,
      soil_moisture_pct: soilMoisture.value,
      ground_movement_mm: groundMovement.value,
      wind_speed_km_hr: windSpeed.value,
      atmospheric_pressure_hpa: pressure.value,
      data_source: formData.data_source || 'manual',
      source_timestamp: formData.source_timestamp || null,
      retrieved_at: formData.retrieved_at || null,
      is_forecast: Boolean(formData.is_forecast),
      notes: formData.notes.trim() || null,
    };

    setSubmitting(true);
    const res = editingRecord
      ? await disasterMonitoringApi.update(editingRecord.id, payload)
      : await disasterMonitoringApi.create(payload);

    if (res.success) {
      showNotification?.(
        'success',
        editingRecord
          ? 'Monitoring observation updated successfully.'
          : 'Monitoring observation recorded successfully.'
      );
      setIsModalOpen(false);
      fetchData();
      onAlertsUpdated?.();
    } else {
      showNotification?.('error', res.error || 'Failed to save monitoring observation.');
    }
    setSubmitting(false);
  };

  const handleDelete = async (record) => {
    if (!window.confirm(`Delete ${record.disaster_type} observation #${record.id}?`)) return;
    const res = await disasterMonitoringApi.delete(record.id);
    if (res.success) {
      showNotification?.('success', 'Monitoring record deleted.');
      fetchData();
    } else {
      showNotification?.('error', res.error || 'Failed to delete monitoring record.');
    }
  };

  const renderSeverityBadge = (severity) => {
    const map = {
      Critical: 'badge-critical',
      High: 'badge-high',
      Moderate: 'badge-medium',
      Low: 'badge-low',
    };
    return <span className={`badge ${map[severity] || 'badge-low'}`}>{severity}</span>;
  };

  const renderDisasterIcon = (type) => {
    if (type === 'Flood') return <CloudRain size={15} color="#0284c7" />;
    if (type === 'Landslide') return <Mountain size={15} color="#b45309" />;
    return <Wind size={15} color="#7c3aed" />;
  };

  const renderMeasurements = (rec) => {
    const parts = [];
    if (rec.rainfall_intensity_mm_hr != null) {
      parts.push(`Rainfall: ${rec.rainfall_intensity_mm_hr} mm/hr`);
    }
    if (rec.disaster_type === 'Flood') {
      if (rec.water_level_m != null) parts.push(`Water Level: ${rec.water_level_m} m`);
      if (rec.water_level_change_m_hr != null) {
        const sign = rec.water_level_change_m_hr > 0 ? '+' : '';
        parts.push(`Change: ${sign}${rec.water_level_change_m_hr} m/hr`);
      }
    } else if (rec.disaster_type === 'Landslide') {
      if (rec.soil_moisture_pct != null) parts.push(`Soil Moisture: ${rec.soil_moisture_pct}%`);
      if (rec.ground_movement_mm != null) parts.push(`Ground Movement: ${rec.ground_movement_mm} mm`);
    } else if (rec.disaster_type === 'Cyclone') {
      if (rec.wind_speed_km_hr != null) parts.push(`Wind: ${rec.wind_speed_km_hr} km/hr`);
      if (rec.atmospheric_pressure_hpa != null) {
        parts.push(`Pressure: ${rec.atmospheric_pressure_hpa} hPa`);
      }
    }

    if (parts.length === 0) {
      return <span className="text-muted">No sensor measurements recorded</span>;
    }
    return (
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
        {parts.map((p, idx) => (
          <span
            key={idx}
            style={{
              background: '#f1f5f9',
              border: '1px solid #e2e8f0',
              borderRadius: '4px',
              padding: '2px 7px',
              fontSize: '0.78rem',
              color: '#1e293b',
              fontWeight: 500,
            }}
          >
            {p}
          </span>
        ))}
      </div>
    );
  };

  const totalAffected = records.reduce((acc, r) => acc + (r.people_affected || 0), 0);
  const criticalCount = records.filter((r) => r.severity === 'Critical').length;

  return (
    <div className="page-container container">
      <div className="page-header">
        <div>
          <h1 className="page-title">Disaster Monitoring Parameters</h1>
          <p className="page-subtitle">
            Record and inspect Flood, Landslide, and Cyclone field observations for the active scenario
          </p>
        </div>
        <div className="page-actions">
          <button onClick={handleOpenAdd} className="btn btn-primary btn-sm">
            <Plus size={16} />
            <span>Add Observation</span>
          </button>
          <button onClick={fetchData} className="btn btn-secondary btn-sm" disabled={loading}>
            <RefreshCw size={14} className={loading ? 'spin-icon' : ''} />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      {/* Future Source Compatibility Notice */}
      <div
        className="status-banner"
        style={{
          marginBottom: '20px',
          background: '#f8fafc',
          border: '1px solid #cbd5e1',
          borderRadius: '8px',
          padding: '12px 16px',
          color: '#334155',
          display: 'flex',
          alignItems: 'center',
          gap: '10px',
        }}
      >
        <Database size={17} color="#2563eb" style={{ flexShrink: 0 }} />
        <span style={{ fontSize: '0.86rem' }}>
          <strong>External &amp; Manual Monitoring:</strong> Fetch live meteorological snapshots from Open-Meteo using village coordinates or log manual field observations. Forecasts are displayed separately from actual observations.
        </span>
      </div>

      {/* Live External Weather & Disaster Feed Card */}
      <div className="section-card" style={{ marginBottom: '20px', padding: '18px' }}>
        <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: '12px', marginBottom: '14px' }}>
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <Radio size={17} color="#2563eb" />
              <h3 style={{ margin: 0, fontSize: '1.02rem', fontWeight: 700, color: '#0f172a' }}>
                Live External Weather &amp; Disaster Data
              </h3>
            </div>
            <p style={{ margin: '4px 0 0', fontSize: '0.83rem', color: '#64748b' }}>
              Select an affected village to retrieve coordinate-based meteorological conditions before confirming an observation.
            </p>
          </div>

          <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '10px' }}>
            <select
              aria-label="Select Village for Live Weather"
              value={weatherVillageId}
              onChange={(e) => setWeatherVillageId(e.target.value)}
              className="form-input"
              style={{ width: 'auto', minWidth: '220px', padding: '6px 10px' }}
            >
              {villages.length === 0 ? (
                <option value="">No active villages</option>
              ) : (
                villages.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.name} ({v.latitude?.toFixed(2)}, {v.longitude?.toFixed(2)})
                  </option>
                ))
              )}
            </select>

            <button
              type="button"
              onClick={handleFetchLiveWeather}
              disabled={loadingWeather || !weatherVillageId}
              className="btn btn-primary btn-sm"
            >
              <RefreshCw size={14} className={loadingWeather ? 'spin-icon' : ''} />
              <span>{loadingWeather ? 'Fetching...' : liveWeather ? 'Refresh Live Weather' : 'Fetch Live Weather'}</span>
            </button>
          </div>
        </div>

        {weatherError && (
          <div
            className="status-banner"
            style={{
              marginBottom: '12px',
              background: '#fef2f2',
              border: '1px solid #fecaca',
              borderRadius: '6px',
              padding: '10px 14px',
              color: '#991b1b',
              fontSize: '0.85rem',
            }}
          >
            <strong>External API Error:</strong> {weatherError}
          </div>
        )}

        {liveWeather && (
          <div style={{ borderTop: '1px solid #e2e8f0', paddingTop: '14px' }}>
            {/* Source Indicator & Timestamps */}
            <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: '10px', marginBottom: '12px' }}>
              <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '8px' }}>
                <span
                  style={{
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: '5px',
                    padding: '3px 9px',
                    borderRadius: '9999px',
                    fontSize: '0.78rem',
                    fontWeight: 700,
                    background: liveWeather.open_meteo?.status === 'ok' ? '#dcfce7' : '#fee2e2',
                    color: liveWeather.open_meteo?.status === 'ok' ? '#166534' : '#991b1b',
                  }}
                >
                  <CheckCircle2 size={13} />
                  <span>{liveWeather.open_meteo?.source_name || 'Open-Meteo Weather API'}</span>
                </span>

              </div>

              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '14px', fontSize: '0.79rem', color: '#475569' }}>
                <span style={{ display: 'inline-flex', alignItems: 'center', gap: '4px' }}>
                  <Clock size={13} />
                  <strong>Source Time:</strong>{' '}
                  {liveWeather.open_meteo?.source_timestamp
                    ? new Date(liveWeather.open_meteo.source_timestamp).toLocaleString()
                    : 'Not Available'}
                </span>
                <span style={{ display: 'inline-flex', alignItems: 'center', gap: '4px' }}>
                  <Clock size={13} />
                  <strong>Last Updated:</strong> {new Date(liveWeather.retrieved_at).toLocaleString()}
                </span>
              </div>
            </div>

            {liveWeather.open_meteo?.status === 'ok' && liveWeather.open_meteo?.current && (
              <>
                <div
                  style={{
                    display: 'grid',
                    gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))',
                    gap: '10px',
                    marginBottom: '12px',
                  }}
                >
                  <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: '6px', padding: '10px' }}>
                    <div style={{ fontSize: '0.75rem', color: '#64748b' }}>Precipitation (Current)</div>
                    <div style={{ fontSize: '1rem', fontWeight: 700, color: '#0f172a' }}>
                      {liveWeather.open_meteo.current.precipitation_mm != null
                        ? `${liveWeather.open_meteo.current.precipitation_mm} mm`
                        : 'Not Available'}
                    </div>
                  </div>
                  <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: '6px', padding: '10px' }}>
                    <div style={{ fontSize: '0.75rem', color: '#64748b' }}>Wind Speed (10m)</div>
                    <div style={{ fontSize: '1rem', fontWeight: 700, color: '#0f172a' }}>
                      {liveWeather.open_meteo.current.wind_speed_km_hr != null
                        ? `${liveWeather.open_meteo.current.wind_speed_km_hr} km/hour`
                        : 'Not Available'}
                    </div>
                  </div>
                  <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: '6px', padding: '10px' }}>
                    <div style={{ fontSize: '0.75rem', color: '#64748b' }}>Atmospheric Pressure</div>
                    <div style={{ fontSize: '1rem', fontWeight: 700, color: '#0f172a' }}>
                      {liveWeather.open_meteo.current.atmospheric_pressure_hpa != null
                        ? `${liveWeather.open_meteo.current.atmospheric_pressure_hpa} hPa`
                        : 'Not Available'}
                    </div>
                  </div>
                  <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: '6px', padding: '10px' }}>
                    <div style={{ fontSize: '0.75rem', color: '#64748b' }}>Soil Moisture (0–1 cm)</div>
                    <div style={{ fontSize: '1rem', fontWeight: 700, color: '#0f172a' }}>
                      {liveWeather.open_meteo.current.soil_moisture_pct != null
                        ? `${liveWeather.open_meteo.current.soil_moisture_pct}%`
                        : 'Not Available'}
                    </div>
                  </div>
                  <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: '6px', padding: '10px' }}>
                    <div style={{ fontSize: '0.75rem', color: '#64748b' }}>Temperature</div>
                    <div style={{ fontSize: '1rem', fontWeight: 700, color: '#0f172a' }}>
                      {liveWeather.open_meteo.current.temperature_c != null
                        ? `${liveWeather.open_meteo.current.temperature_c} °C`
                        : 'Not Available'}
                    </div>
                  </div>
                </div>

                {liveWeather.open_meteo.forecast_hourly?.length > 0 && (
                  <div style={{ marginBottom: '12px' }}>
                    <div style={{ fontSize: '0.78rem', fontWeight: 700, color: '#475569', marginBottom: '6px' }}>
                      Short-Term Forecast (Next {liveWeather.open_meteo.forecast_hourly.length} Hours — Forecast Only, Not Actual Observation)
                    </div>
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
                      {liveWeather.open_meteo.forecast_hourly.map((slot) => (
                        <div
                          key={slot.time}
                          style={{
                            fontSize: '0.76rem',
                            background: '#eff6ff',
                            border: '1px solid #bfdbfe',
                            borderRadius: '6px',
                            padding: '5px 8px',
                            color: '#1e3a8a',
                          }}
                        >
                          <strong>{new Date(slot.time).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</strong>
                          {': '}
                          {slot.precipitation_mm != null ? `${slot.precipitation_mm} mm` : 'N/A'} |{' '}
                          {slot.wind_speed_km_hr != null ? `${slot.wind_speed_km_hr} km/h` : 'N/A'}
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: '10px' }}>
                  <span style={{ fontSize: '0.78rem', color: '#64748b' }}>
                    {liveWeather.disclaimer}
                  </span>
                  <button
                    type="button"
                    onClick={handleSaveLiveWeatherAsObservation}
                    className="btn btn-primary btn-sm"
                  >
                    <BookmarkPlus size={15} />
                    <span>Save as Monitoring Observation</span>
                  </button>
                </div>
              </>
            )}
          </div>
        )}
      </div>

      {/* Summary KPI Row */}
      <div className="metrics-grid" style={{ marginBottom: '20px' }}>
        <div className="metric-card">
          <div className="metric-icon-box" style={{ background: '#eff6ff', color: '#2563eb' }}>
            <Activity size={20} />
          </div>
          <div className="metric-details">
            <span className="metric-label">Total Observations</span>
            <span className="metric-value">{records.length}</span>
          </div>
        </div>

        <div className="metric-card">
          <div className="metric-icon-box" style={{ background: '#fef2f2', color: '#dc2626' }}>
            <AlertTriangle size={20} />
          </div>
          <div className="metric-details">
            <span className="metric-label">Critical Severity</span>
            <span className="metric-value">{criticalCount}</span>
          </div>
        </div>

        <div className="metric-card">
          <div className="metric-icon-box" style={{ background: '#fff7ed', color: '#ea580c' }}>
            <Users size={20} />
          </div>
          <div className="metric-details">
            <span className="metric-label">People Affected (Logged)</span>
            <span className="metric-value">{totalAffected.toLocaleString()}</span>
          </div>
        </div>
      </div>

      {/* Filters Toolbar */}
      <div className="section-card" style={{ marginBottom: '20px', padding: '14px 18px' }}>
        <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '16px' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontWeight: 600, fontSize: '0.88rem' }}>
            <Filter size={15} />
            <span>Filter Observations:</span>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <label htmlFor="filter-disaster-type" style={{ fontSize: '0.84rem', color: '#475569', whiteSpace: 'nowrap' }}>
              Disaster Type:
            </label>
            <select
              id="filter-disaster-type"
              value={typeFilter}
              onChange={(e) => setTypeFilter(e.target.value)}
              className="form-input"
              style={{ width: 'auto', padding: '5px 10px' }}
            >
              <option value="All">All Types</option>
              {DISASTER_TYPES.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <label htmlFor="filter-severity" style={{ fontSize: '0.84rem', color: '#475569', whiteSpace: 'nowrap' }}>
              Severity:
            </label>
            <select
              id="filter-severity"
              value={severityFilter}
              onChange={(e) => setSeverityFilter(e.target.value)}
              className="form-input"
              style={{ width: 'auto', padding: '5px 10px' }}
            >
              <option value="All">All Severities</option>
              {SEVERITY_LEVELS.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>

      {/* Records Table */}
      {loading && records.length === 0 ? (
        <div className="loading-card">
          <RefreshCw size={24} className="spin-icon" />
          <span>Loading disaster monitoring observations...</span>
        </div>
      ) : records.length === 0 ? (
        <EmptyState
          icon={<Activity size={42} strokeWidth={1.5} />}
          title="No Disaster Monitoring Observations"
          description="Record Flood, Landslide, or Cyclone field observations for the active scenario."
          actionLabel="Add Observation"
          onAction={handleOpenAdd}
        />
      ) : (
        <div className="table-responsive-wrapper">
          <table className="data-table">
              <thead>
                <tr>
                  <th>#</th>
                  <th>Observed At</th>
                  <th>Disaster Type</th>
                  <th>Location / Village</th>
                  <th>Severity</th>
                  <th>People Affected</th>
                  <th>Measured Parameters</th>
                  <th>Source</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {records.map((rec, idx) => (
                  <tr
                    key={rec.id}
                    className={rec.severity === 'Critical' ? 'row-critical' : ''}
                  >
                    <td>{idx + 1}</td>
                    <td style={{ whiteSpace: 'nowrap', fontSize: '0.84rem' }}>
                      {new Date(rec.observed_at).toLocaleString()}
                    </td>
                    <td>
                      <div style={{ display: 'inline-flex', alignItems: 'center', gap: '6px', fontWeight: 600 }}>
                        {renderDisasterIcon(rec.disaster_type)}
                        <span>{rec.disaster_type}</span>
                      </div>
                    </td>
                    <td>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '5px' }}>
                        <MapPin size={14} color="#64748b" />
                        <span>
                          {rec.village_name
                            ? `${rec.village_name}${rec.village_district ? ` (${rec.village_district})` : ''}`
                            : rec.location_name || 'Unspecified'}
                        </span>
                      </div>
                    </td>
                    <td>{renderSeverityBadge(rec.severity)}</td>
                    <td style={{ fontWeight: 600 }}>
                      {(rec.people_affected || 0).toLocaleString()}
                    </td>
                    <td>{renderMeasurements(rec)}</td>
                    <td>
                      <span
                        style={{
                          fontSize: '0.75rem',
                          textTransform: 'uppercase',
                          fontWeight: 600,
                          color: '#475569',
                        }}
                      >
                        {rec.data_source || 'manual'}
                      </span>
                    </td>
                    <td>
                      <div style={{ display: 'flex', gap: '6px' }}>
                        <button
                          onClick={() => handleOpenEdit(rec)}
                          className="btn-icon"
                          title="Edit observation"
                          aria-label={`Edit observation ${rec.id}`}
                        >
                          <Edit2 size={15} />
                        </button>
                        <button
                          onClick={() => handleDelete(rec)}
                          className="btn-icon btn-icon-danger"
                          title="Delete observation"
                          aria-label={`Delete observation ${rec.id}`}
                        >
                          <Trash2 size={15} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
      )}

      {/* Add / Edit Modal */}
      <Modal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        maxWidth="620px"
        title={
          editingRecord
            ? 'Edit Disaster Monitoring Observation'
            : 'Add Disaster Monitoring Observation'
        }
      >
        <form onSubmit={handleSubmit} className="modal-form">
          <div className="form-row">
            <div className="form-group">
              <label htmlFor="mon-disaster-type" className="form-label">Disaster Type *</label>
              <select
                id="mon-disaster-type"
                value={formData.disaster_type}
                onChange={(e) => setFormData({ ...formData, disaster_type: e.target.value })}
                className="form-input"
                required
              >
                {DISASTER_TYPES.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
            </div>

            <div className="form-group">
              <label htmlFor="mon-severity" className="form-label">Disaster Severity *</label>
              <select
                id="mon-severity"
                value={formData.severity}
                onChange={(e) => setFormData({ ...formData, severity: e.target.value })}
                className="form-input"
                required
              >
                {SEVERITY_LEVELS.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="form-row">
            <div className="form-group">
              <label htmlFor="mon-village" className="form-label">Affected Village</label>
              <select
                id="mon-village"
                value={formData.village_id}
                onChange={(e) => setFormData({ ...formData, village_id: e.target.value })}
                className="form-input"
              >
                <option value="">-- Custom / Other Location --</option>
                {villages.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.name} ({v.district})
                  </option>
                ))}
              </select>
            </div>

            <div className="form-group">
              <label htmlFor="mon-location" className="form-label">Custom Location Label</label>
              <input
                id="mon-location"
                type="text"
                value={formData.location_name}
                onChange={(e) => setFormData({ ...formData, location_name: e.target.value })}
                className="form-input"
                placeholder="Optional if village selected"
              />
            </div>
          </div>

          <div className="form-row">
            <div className="form-group">
              <label htmlFor="mon-people" className="form-label">Number of People Affected *</label>
              <input
                id="mon-people"
                type="number"
                min="0"
                step="1"
                value={formData.people_affected}
                onChange={(e) => setFormData({ ...formData, people_affected: e.target.value })}
                className="form-input"
                required
              />
            </div>

            <div className="form-group">
              <label htmlFor="mon-observed-at" className="form-label">Date & Time of Observation *</label>
              <input
                id="mon-observed-at"
                type="datetime-local"
                value={formData.observed_at}
                onChange={(e) => setFormData({ ...formData, observed_at: e.target.value })}
                className="form-input"
                required
              />
            </div>
          </div>

          {/* Dynamic Disaster-Specific Parameters */}
          <div
            style={{
              marginTop: '4px',
              padding: '14px',
              borderRadius: '8px',
              background: '#f8fafc',
              border: '1px solid #e2e8f0',
              minWidth: 0,
            }}
          >
            <div style={{ fontWeight: 700, fontSize: '0.85rem', marginBottom: '12px', color: '#1e293b' }}>
              {formData.disaster_type} Specific Parameters (Optional Sensor Measurements)
            </div>

            {formData.disaster_type === 'Flood' && (
              <div className="form-row">
                <div className="form-group">
                  <label htmlFor="mon-rainfall" className="form-label">Rainfall Intensity (mm/hour)</label>
                  <input
                    id="mon-rainfall"
                    type="number"
                    min="0"
                    step="0.1"
                    value={formData.rainfall_intensity_mm_hr}
                    onChange={(e) =>
                      setFormData({ ...formData, rainfall_intensity_mm_hr: e.target.value })
                    }
                    className="form-input"
                    placeholder="e.g., 45.5"
                  />
                </div>
                <div className="form-group">
                  <label htmlFor="mon-water-level" className="form-label">Water Level (metres)</label>
                  <input
                    id="mon-water-level"
                    type="number"
                    min="0"
                    step="0.01"
                    value={formData.water_level_m}
                    onChange={(e) => setFormData({ ...formData, water_level_m: e.target.value })}
                    className="form-input"
                    placeholder="e.g., 4.20"
                  />
                </div>
                <div className="form-group">
                  <label htmlFor="mon-water-change" className="form-label">Water Level Change (metres/hour)</label>
                  <input
                    id="mon-water-change"
                    type="number"
                    step="0.01"
                    value={formData.water_level_change_m_hr}
                    onChange={(e) =>
                      setFormData({ ...formData, water_level_change_m_hr: e.target.value })
                    }
                    className="form-input"
                    placeholder="e.g., 0.35"
                  />
                </div>
              </div>
            )}

            {formData.disaster_type === 'Landslide' && (
              <div className="form-row">
                <div className="form-group">
                  <label htmlFor="mon-rainfall" className="form-label">Rainfall Intensity (mm/hour)</label>
                  <input
                    id="mon-rainfall"
                    type="number"
                    min="0"
                    step="0.1"
                    value={formData.rainfall_intensity_mm_hr}
                    onChange={(e) =>
                      setFormData({ ...formData, rainfall_intensity_mm_hr: e.target.value })
                    }
                    className="form-input"
                    placeholder="e.g., 60.0"
                  />
                </div>
                <div className="form-group">
                  <label htmlFor="mon-soil-moisture" className="form-label">Soil Moisture (%)</label>
                  <input
                    id="mon-soil-moisture"
                    type="number"
                    min="0"
                    max="100"
                    step="0.1"
                    value={formData.soil_moisture_pct}
                    onChange={(e) =>
                      setFormData({ ...formData, soil_moisture_pct: e.target.value })
                    }
                    className="form-input"
                    placeholder="0 - 100"
                  />
                </div>
                <div className="form-group">
                  <label htmlFor="mon-ground-movement" className="form-label">Ground Movement (mm)</label>
                  <input
                    id="mon-ground-movement"
                    type="number"
                    min="0"
                    step="0.1"
                    value={formData.ground_movement_mm}
                    onChange={(e) =>
                      setFormData({ ...formData, ground_movement_mm: e.target.value })
                    }
                    className="form-input"
                    placeholder="e.g., 12.5"
                  />
                </div>
              </div>
            )}

            {formData.disaster_type === 'Cyclone' && (
              <div className="form-row">
                <div className="form-group">
                  <label htmlFor="mon-wind-speed" className="form-label">Wind Speed (km/hour)</label>
                  <input
                    id="mon-wind-speed"
                    type="number"
                    min="0"
                    step="0.1"
                    value={formData.wind_speed_km_hr}
                    onChange={(e) => setFormData({ ...formData, wind_speed_km_hr: e.target.value })}
                    className="form-input"
                    placeholder="e.g., 145.0"
                  />
                </div>
                <div className="form-group">
                  <label htmlFor="mon-pressure" className="form-label">Atmospheric Pressure (hPa)</label>
                  <input
                    id="mon-pressure"
                    type="number"
                    min="1"
                    max="1100"
                    step="0.1"
                    value={formData.atmospheric_pressure_hpa}
                    onChange={(e) =>
                      setFormData({ ...formData, atmospheric_pressure_hpa: e.target.value })
                    }
                    className="form-input"
                    placeholder="e.g., 968.0"
                  />
                </div>
                <div className="form-group">
                  <label htmlFor="mon-rainfall" className="form-label">Rainfall Intensity (mm/hour)</label>
                  <input
                    id="mon-rainfall"
                    type="number"
                    min="0"
                    step="0.1"
                    value={formData.rainfall_intensity_mm_hr}
                    onChange={(e) =>
                      setFormData({ ...formData, rainfall_intensity_mm_hr: e.target.value })
                    }
                    className="form-input"
                    placeholder="e.g., 52.0"
                  />
                </div>
              </div>
            )}
          </div>

          <div className="form-group">
            <label htmlFor="mon-notes" className="form-label">Field Notes (Optional)</label>
            <textarea
              id="mon-notes"
              rows={2}
              value={formData.notes}
              onChange={(e) => setFormData({ ...formData, notes: e.target.value })}
              className="form-input"
              placeholder="Observations from field team or local gauge station..."
            />
          </div>

          <div className="modal-actions">
            <button
              type="button"
              onClick={() => setIsModalOpen(false)}
              className="btn btn-secondary"
              disabled={submitting}
            >
              Cancel
            </button>
            <button type="submit" className="btn btn-primary" disabled={submitting}>
              {submitting ? 'Saving...' : editingRecord ? 'Save Changes' : 'Record Observation'}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
