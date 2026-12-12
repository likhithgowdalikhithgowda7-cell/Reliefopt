import React, { useState, useEffect, useCallback } from 'react';
import {
  Bell,
  AlertTriangle,
  CheckCircle2,
  Check,
  Sliders,
  RefreshCw,
  ShieldAlert,
  History,
  MapPin,
  Edit2,
} from 'lucide-react';
import { alertsApi } from '../services/api';
import Modal from '../components/Modal';
import EmptyState from '../components/EmptyState';

export default function EmergencyAlertsPage({ showNotification, onAlertsUpdated }) {
  const [activeSubTab, setActiveSubTab] = useState('active'); // 'active' | 'history' | 'thresholds'
  const [alerts, setAlerts] = useState([]);
  const [summary, setSummary] = useState({
    unread_count: 0,
    active_count: 0,
    acknowledged_count: 0,
    critical_active_count: 0,
  });
  const [thresholds, setThresholds] = useState([]);
  const [loading, setLoading] = useState(true);
  const [typeFilter, setTypeFilter] = useState('All');
  const [severityFilter, setSeverityFilter] = useState('All');

  // Threshold edit modal
  const [editingThreshold, setEditingThreshold] = useState(null);
  const [thresholdForm, setThresholdForm] = useState({
    low_threshold: '',
    moderate_threshold: '',
    high_threshold: '',
    critical_threshold: '',
    is_active: true,
  });
  const [savingThreshold, setSavingThreshold] = useState(false);

  const fetchAll = useCallback(async () => {
    setLoading(true);
    const filters = {};
    if (typeFilter !== 'All') filters.disaster_type = typeFilter;
    if (severityFilter !== 'All') filters.severity = severityFilter;

    const [alertsRes, sumRes, threshRes] = await Promise.all([
      alertsApi.list(filters),
      alertsApi.getSummary(),
      alertsApi.getThresholds(),
    ]);

    if (alertsRes.success && Array.isArray(alertsRes.data)) setAlerts(alertsRes.data);
    if (sumRes.success && sumRes.data) setSummary(sumRes.data);
    if (threshRes.success && Array.isArray(threshRes.data)) setThresholds(threshRes.data);
    setLoading(false);
  }, [typeFilter, severityFilter]);

  useEffect(() => {
    fetchAll();
  }, [fetchAll]);

  const handleMarkRead = async (alertId) => {
    const res = await alertsApi.markRead(alertId);
    if (res.success) {
      await fetchAll();
      onAlertsUpdated?.();
    } else {
      showNotification?.('error', res.error || 'Failed to mark alert as read.');
    }
  };

  const handleMarkAllRead = async () => {
    const res = await alertsApi.markAllRead();
    if (res.success) {
      showNotification?.('success', 'All alerts marked as read.');
      await fetchAll();
      onAlertsUpdated?.();
    }
  };

  const handleAcknowledge = async (alertId) => {
    const res = await alertsApi.acknowledge(alertId);
    if (res.success) {
      showNotification?.('success', 'Alert acknowledged and archived in history.');
      await fetchAll();
      onAlertsUpdated?.();
    } else {
      showNotification?.('error', res.error || 'Failed to acknowledge alert.');
    }
  };

  const handleOpenEditThreshold = (t) => {
    setEditingThreshold(t);
    setThresholdForm({
      low_threshold: String(t.low_threshold),
      moderate_threshold: String(t.moderate_threshold),
      high_threshold: String(t.high_threshold),
      critical_threshold: String(t.critical_threshold),
      is_active: Boolean(t.is_active),
    });
  };

  const handleSaveThreshold = async (e) => {
    e.preventDefault();
    if (!editingThreshold) return;
    setSavingThreshold(true);
    const res = await alertsApi.updateThreshold(editingThreshold.id, {
      low_threshold: parseFloat(thresholdForm.low_threshold),
      moderate_threshold: parseFloat(thresholdForm.moderate_threshold),
      high_threshold: parseFloat(thresholdForm.high_threshold),
      critical_threshold: parseFloat(thresholdForm.critical_threshold),
      is_active: thresholdForm.is_active,
    });
    if (res.success) {
      showNotification?.('success', `Updated threshold for ${editingThreshold.parameter_label}.`);
      setEditingThreshold(null);
      fetchAll();
    } else {
      showNotification?.('error', res.error || 'Failed to update threshold.');
    }
    setSavingThreshold(false);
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

  const activeAlerts = alerts.filter((a) => a.status === 'Active');
  const displayedAlerts = activeSubTab === 'active' ? activeAlerts : alerts;

  return (
    <div className="page-container container">
      <div className="page-header">
        <div>
          <h1 className="page-title">Emergency Alerts &amp; Risk Thresholds</h1>
          <p className="page-subtitle">
            System-generated risk alerts evaluated from monitoring observations and configurable demonstration thresholds
          </p>
        </div>
        <div className="page-actions">
          {summary.unread_count > 0 && (
            <button onClick={handleMarkAllRead} className="btn btn-secondary btn-sm">
              <Check size={14} />
              <span>Mark All Read</span>
            </button>
          )}
          <button onClick={fetchAll} className="btn btn-secondary btn-sm" disabled={loading}>
            <RefreshCw size={14} className={loading ? 'spin-icon' : ''} />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      {/* Safety Notice */}
      <div
        className="status-banner"
        style={{
          marginBottom: '20px',
          background: '#fffbeb',
          border: '1px solid #fde68a',
          borderRadius: '8px',
          padding: '12px 16px',
          color: '#92400e',
          display: 'flex',
          alignItems: 'center',
          gap: '10px',
        }}
      >
        <ShieldAlert size={18} color="#d97706" style={{ flexShrink: 0 }} />
        <span style={{ fontSize: '0.85rem' }}>
          <strong>Alert Information:</strong> ReliefOpt generates system-based risk alerts using configurable monitoring thresholds. Official warnings from NDMA SACHET are displayed separately with their original source information. Weather observations alone do not confirm a disaster.
        </span>
      </div>

      {/* KPI Summary Cards */}
      <div
        className="metrics-grid"
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))',
          gap: '16px',
          marginBottom: '20px',
          alignItems: 'stretch',
        }}
      >
        <div
          className="metric-card"
          style={{ display: 'flex', flexDirection: 'row', alignItems: 'flex-start', gap: '14px', height: '100%', cursor: 'default' }}
        >
          <div
            className="metric-icon-box"
            style={{
              background: '#fef2f2',
              color: '#dc2626',
              width: '40px',
              height: '40px',
              borderRadius: '10px',
              display: 'inline-flex',
              alignItems: 'center',
              justifyContent: 'center',
              flexShrink: 0,
            }}
          >
            <AlertTriangle size={20} />
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '6px', minWidth: 0, flex: 1 }}>
            <span className="metric-label" style={{ lineHeight: 1.25 }}>Active Alerts</span>
            <span className="metric-value" style={{ lineHeight: 1.15 }}>{summary.active_count}</span>
            <span className="metric-subtext" style={{ lineHeight: 1.3 }}>{summary.critical_active_count} Critical</span>
          </div>
        </div>

        <div
          className="metric-card"
          style={{ display: 'flex', flexDirection: 'row', alignItems: 'flex-start', gap: '14px', height: '100%', cursor: 'default' }}
        >
          <div
            className="metric-icon-box"
            style={{
              background: '#eff6ff',
              color: '#2563eb',
              width: '40px',
              height: '40px',
              borderRadius: '10px',
              display: 'inline-flex',
              alignItems: 'center',
              justifyContent: 'center',
              flexShrink: 0,
            }}
          >
            <Bell size={20} />
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '6px', minWidth: 0, flex: 1 }}>
            <span className="metric-label" style={{ lineHeight: 1.25 }}>Unread Notifications</span>
            <span className="metric-value" style={{ lineHeight: 1.15 }}>{summary.unread_count}</span>
            <span className="metric-subtext" style={{ lineHeight: 1.3 }}>Pending review</span>
          </div>
        </div>

        <div
          className="metric-card"
          style={{ display: 'flex', flexDirection: 'row', alignItems: 'flex-start', gap: '14px', height: '100%', cursor: 'default' }}
        >
          <div
            className="metric-icon-box"
            style={{
              background: '#f0fdf4',
              color: '#16a34a',
              width: '40px',
              height: '40px',
              borderRadius: '10px',
              display: 'inline-flex',
              alignItems: 'center',
              justifyContent: 'center',
              flexShrink: 0,
            }}
          >
            <CheckCircle2 size={20} />
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '6px', minWidth: 0, flex: 1 }}>
            <span className="metric-label" style={{ lineHeight: 1.25 }}>Acknowledged History</span>
            <span className="metric-value" style={{ lineHeight: 1.15 }}>{summary.acknowledged_count}</span>
            <span className="metric-subtext" style={{ lineHeight: 1.3 }}>Reviewed alerts</span>
          </div>
        </div>
      </div>

      {/* Sub-Tabs */}
      <div className="sub-tabs-nav" style={{ marginBottom: '18px' }}>
        <button
          onClick={() => setActiveSubTab('active')}
          className={`sub-tab-btn ${activeSubTab === 'active' ? 'active' : ''}`}
        >
          <AlertTriangle size={15} />
          <span>Active Alerts ({activeAlerts.length})</span>
        </button>
        <button
          onClick={() => setActiveSubTab('history')}
          className={`sub-tab-btn ${activeSubTab === 'history' ? 'active' : ''}`}
        >
          <History size={15} />
          <span>Alert History ({alerts.length})</span>
        </button>
        <button
          onClick={() => setActiveSubTab('thresholds')}
          className={`sub-tab-btn ${activeSubTab === 'thresholds' ? 'active' : ''}`}
        >
          <Sliders size={15} />
          <span>Configurable Thresholds ({thresholds.length})</span>
        </button>
      </div>

      {activeSubTab !== 'thresholds' ? (
        <>
          {/* Filters */}
          <div className="section-card" style={{ marginBottom: '18px', padding: '12px 18px' }}>
            <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '16px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <label htmlFor="alert-filter-type" style={{ fontSize: '0.84rem', color: '#475569' }}>
                  Disaster Type:
                </label>
                <select
                  id="alert-filter-type"
                  value={typeFilter}
                  onChange={(e) => setTypeFilter(e.target.value)}
                  className="form-input"
                  style={{ width: 'auto', padding: '5px 10px' }}
                >
                  <option value="All">All Types</option>
                  <option value="Flood">Flood</option>
                  <option value="Landslide">Landslide</option>
                  <option value="Cyclone">Cyclone</option>
                </select>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <label htmlFor="alert-filter-sev" style={{ fontSize: '0.84rem', color: '#475569' }}>
                  Severity:
                </label>
                <select
                  id="alert-filter-sev"
                  value={severityFilter}
                  onChange={(e) => setSeverityFilter(e.target.value)}
                  className="form-input"
                  style={{ width: 'auto', padding: '5px 10px' }}
                >
                  <option value="All">All Severities</option>
                  <option value="Critical">Critical</option>
                  <option value="High">High</option>
                  <option value="Moderate">Moderate</option>
                  <option value="Low">Low</option>
                </select>
              </div>
            </div>
          </div>

          {loading ? (
            <div className="loading-card">
              <RefreshCw size={24} className="spin-icon" />
              <span>Loading emergency risk alerts...</span>
            </div>
          ) : displayedAlerts.length === 0 ? (
            <EmptyState
              icon={<Bell size={40} strokeWidth={1.5} />}
              title={activeSubTab === 'active' ? 'No Active Risk Alerts' : 'No Alert History'}
              description="System-generated risk alerts appear here when live weather or manual monitoring observations cross configured demonstration thresholds."
            />
          ) : (
            <div className="table-responsive-wrapper">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Generated</th>
                    <th>Disaster Type</th>
                    <th>Affected Village / Location</th>
                    <th>Severity</th>
                    <th>Triggering Measurements &amp; Rules</th>
                    <th>Status</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {displayedAlerts.map((a) => (
                    <tr
                      key={a.id}
                      className={a.severity === 'Critical' && a.status === 'Active' ? 'row-critical' : ''}
                    >
                      <td style={{ whiteSpace: 'nowrap', fontSize: '0.83rem' }}>
                        <div>{new Date(a.created_at).toLocaleString()}</div>
                        <div style={{ fontSize: '0.75rem', color: '#64748b' }}>
                          Source: {a.data_source}
                        </div>
                      </td>
                      <td>
                        <strong>{a.disaster_type}</strong>
                        {!a.is_read && (
                          <span
                            style={{
                              marginLeft: '6px',
                              padding: '1px 6px',
                              borderRadius: '9999px',
                              fontSize: '0.7rem',
                              fontWeight: 700,
                              background: '#dbeafe',
                              color: '#1d4ed8',
                            }}
                          >
                            Unread
                          </span>
                        )}
                      </td>
                      <td>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '5px' }}>
                          <MapPin size={14} color="#64748b" />
                          <span>{a.village_name ? `${a.village_name} (${a.village_district || ''})` : a.location_name}</span>
                        </div>
                      </td>
                      <td>{renderSeverityBadge(a.severity)}</td>
                      <td style={{ fontSize: '0.8rem', maxWidth: '340px' }}>
                        {(a.triggered_rules || []).map((rule, idx) => (
                          <div key={idx} style={{ marginBottom: '2px', color: '#1e293b' }}>
                            • {rule}
                          </div>
                        ))}
                      </td>
                      <td>
                        <span
                          className={`pill-badge ${
                            a.status === 'Active' ? 'badge-warning' : 'badge-success'
                          }`}
                        >
                          {a.status}
                        </span>
                        {a.acknowledged_at && (
                          <div style={{ fontSize: '0.72rem', color: '#64748b', marginTop: '2px' }}>
                            Ack: {new Date(a.acknowledged_at).toLocaleString()}
                          </div>
                        )}
                      </td>
                      <td>
                        <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                          {!a.is_read && (
                            <button
                              onClick={() => handleMarkRead(a.id)}
                              className="btn btn-secondary btn-sm"
                              style={{ padding: '4px 8px', fontSize: '0.76rem' }}
                            >
                              Mark Read
                            </button>
                          )}
                          {a.status === 'Active' && (
                            <button
                              onClick={() => handleAcknowledge(a.id)}
                              className="btn btn-primary btn-sm"
                              style={{ padding: '4px 8px', fontSize: '0.76rem' }}
                            >
                              Acknowledge
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      ) : (
        <div className="table-responsive-wrapper">
          <table className="data-table">
            <thead>
              <tr>
                <th>Disaster Type</th>
                <th>Parameter</th>
                <th>Rule</th>
                <th>Low</th>
                <th>Moderate</th>
                <th>High</th>
                <th>Critical</th>
                <th>Status</th>
                <th>Edit</th>
              </tr>
            </thead>
            <tbody>
              {thresholds.map((t) => (
                <tr key={t.id}>
                  <td><strong>{t.disaster_type}</strong></td>
                  <td>
                    {t.parameter_label} <span style={{ color: '#64748b' }}>({t.unit})</span>
                  </td>
                  <td><code>{t.comparison_operator}</code></td>
                  <td>{t.low_threshold}</td>
                  <td>{t.moderate_threshold}</td>
                  <td>{t.high_threshold}</td>
                  <td><strong>{t.critical_threshold}</strong></td>
                  <td>
                    <span className={`pill-badge ${t.is_active ? 'badge-success' : 'badge-neutral'}`}>
                      {t.is_active ? 'Active' : 'Disabled'}
                    </span>
                  </td>
                  <td>
                    <button
                      onClick={() => handleOpenEditThreshold(t)}
                      className="btn-icon"
                      aria-label={`Edit threshold ${t.parameter_label}`}
                    >
                      <Edit2 size={15} />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Edit Threshold Modal */}
      <Modal
        isOpen={Boolean(editingThreshold)}
        onClose={() => setEditingThreshold(null)}
        title={
          editingThreshold
            ? `Configure ${editingThreshold.disaster_type}: ${editingThreshold.parameter_label}`
            : 'Configure Threshold'
        }
      >
        {editingThreshold && (
          <form onSubmit={handleSaveThreshold} className="modal-form">
            <div style={{ fontSize: '0.84rem', color: '#475569' }}>
              Comparison: <strong>{editingThreshold.comparison_operator}</strong> ({editingThreshold.unit}).
              {editingThreshold.comparison_operator === '>='
                ? ' Must satisfy Low <= Moderate <= High <= Critical.'
                : ' Must satisfy Low >= Moderate >= High >= Critical.'}
            </div>
            <div className="form-row">
              <div className="form-group">
                <label htmlFor="th-low" className="form-label">Low ({editingThreshold.unit})</label>
                <input
                  id="th-low"
                  type="number"
                  step="0.1"
                  value={thresholdForm.low_threshold}
                  onChange={(e) => setThresholdForm({ ...thresholdForm, low_threshold: e.target.value })}
                  className="form-input"
                  required
                />
              </div>
              <div className="form-group">
                <label htmlFor="th-mod" className="form-label">Moderate ({editingThreshold.unit})</label>
                <input
                  id="th-mod"
                  type="number"
                  step="0.1"
                  value={thresholdForm.moderate_threshold}
                  onChange={(e) => setThresholdForm({ ...thresholdForm, moderate_threshold: e.target.value })}
                  className="form-input"
                  required
                />
              </div>
              <div className="form-group">
                <label htmlFor="th-high" className="form-label">High ({editingThreshold.unit})</label>
                <input
                  id="th-high"
                  type="number"
                  step="0.1"
                  value={thresholdForm.high_threshold}
                  onChange={(e) => setThresholdForm({ ...thresholdForm, high_threshold: e.target.value })}
                  className="form-input"
                  required
                />
              </div>
              <div className="form-group">
                <label htmlFor="th-crit" className="form-label">Critical ({editingThreshold.unit})</label>
                <input
                  id="th-crit"
                  type="number"
                  step="0.1"
                  value={thresholdForm.critical_threshold}
                  onChange={(e) => setThresholdForm({ ...thresholdForm, critical_threshold: e.target.value })}
                  className="form-input"
                  required
                />
              </div>
            </div>
            <label className="form-checkbox-row">
              <input
                type="checkbox"
                checked={thresholdForm.is_active}
                onChange={(e) => setThresholdForm({ ...thresholdForm, is_active: e.target.checked })}
              />
              <span>Rule enabled</span>
            </label>
            <div className="modal-actions">
              <button
                type="button"
                onClick={() => setEditingThreshold(null)}
                className="btn btn-secondary"
              >
                Cancel
              </button>
              <button type="submit" className="btn btn-primary" disabled={savingThreshold}>
                {savingThreshold ? 'Saving...' : 'Save Thresholds'}
              </button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
}
