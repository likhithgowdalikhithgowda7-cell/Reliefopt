/**
 * Central API Client for ReliefOpt Frontend.
 * Communicates with the FastAPI backend service and PostgreSQL database.
 */

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000';

let activeScenarioId = 'original';

export function getActiveScenarioId() {
  return activeScenarioId;
}

export function setActiveScenarioId(scenarioId) {
  activeScenarioId = scenarioId || 'original';
}

/**
 * Generic fetch wrapper with timeout, JSON parsing, and unified error handling.
 */
async function request(endpoint, options = {}, timeoutMs = 8000) {
  const url = `${API_BASE_URL}${endpoint}`;
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), timeoutMs);

  const headers = {
    Accept: 'application/json',
    'X-Scenario-ID': activeScenarioId,
    ...(options.body ? { 'Content-Type': 'application/json' } : {}),
    ...options.headers,
  };

  try {
    const response = await fetch(url, {
      ...options,
      headers,
      signal: controller.signal,
    });

    clearTimeout(timeoutId);

    if (response.status === 204) {
      return { success: true, data: null, error: null };
    }

    const data = await response.json().catch(() => null);

    if (!response.ok) {
      const errorMsg =
        data?.detail ||
        (Array.isArray(data?.detail)
          ? data.detail.map((e) => e.msg).join(', ')
          : `HTTP ${response.status}: ${response.statusText}`);
      return { success: false, data: null, error: errorMsg, status: response.status };
    }

    return { success: true, data, error: null, status: response.status };
  } catch (err) {
    clearTimeout(timeoutId);
    let errorMsg = 'Failed to connect to backend server.';
    if (err.name === 'AbortError') {
      errorMsg = `Request timed out after ${timeoutMs / 1000} seconds.`;
    } else if (err.message) {
      errorMsg = err.message;
    }
    return { success: false, data: null, error: errorMsg, status: 0 };
  }
}

/**
 * Health check
 */
export async function checkBackendHealth(timeoutMs = 4000) {
  const result = await request('/health', { method: 'GET' }, timeoutMs);
  return {
    ...result,
    url: `${API_BASE_URL}/health`,
  };
}

/**
 * Warehouse API service
 */
export const warehousesApi = {
  list: (activeOnly = false) => {
    const active = typeof activeOnly === 'boolean' ? activeOnly : Boolean(activeOnly?.active_only);
    return request(`/api/warehouses${active ? '?active_only=true' : ''}`, { method: 'GET' });
  },
  getAll: (params = {}) => {
    const active = typeof params === 'boolean' ? params : Boolean(params?.active_only);
    return request(`/api/warehouses${active ? '?active_only=true' : ''}`, { method: 'GET' });
  },
  get: (id) => request(`/api/warehouses/${id}`, { method: 'GET' }),
  create: (data) =>
    request('/api/warehouses', {
      method: 'POST',
      body: JSON.stringify(data),
    }),
  update: (id, data) =>
    request(`/api/warehouses/${id}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),
  delete: (id, hardDelete = false) =>
    request(`/api/warehouses/${id}${hardDelete ? '?hard_delete=true' : ''}`, {
      method: 'DELETE',
    }),
};

/**
 * Relief Supply API service
 */
export const suppliesApi = {
  list: () => request('/api/supplies', { method: 'GET' }),
  get: (id) => request(`/api/supplies/${id}`, { method: 'GET' }),
  create: (data) =>
    request('/api/supplies', {
      method: 'POST',
      body: JSON.stringify(data),
    }),
  update: (id, data) =>
    request(`/api/supplies/${id}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),
  delete: (id) => request(`/api/supplies/${id}`, { method: 'DELETE' }),
};

/**
 * Warehouse Inventory API service
 */
export const inventoryApi = {
  list: () => request('/api/inventory', { method: 'GET' }),
  getByWarehouse: (warehouseId) =>
    request(`/api/inventory/warehouse/${warehouseId}`, { method: 'GET' }),
  getSummary: () => request('/api/inventory/summary', { method: 'GET' }),
  get: (id) => request(`/api/inventory/${id}`, { method: 'GET' }),
  add: (data) =>
    request('/api/inventory', {
      method: 'POST',
      body: JSON.stringify(data),
    }),
  update: (id, data) =>
    request(`/api/inventory/${id}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),
  delete: (id) => request(`/api/inventory/${id}`, { method: 'DELETE' }),
};

/**
 * Affected Village API service
 */
export const villagesApi = {
  list: (activeOnly = false) => {
    const active = typeof activeOnly === 'boolean' ? activeOnly : Boolean(activeOnly?.active_only);
    return request(`/api/villages${active ? '?active_only=true' : ''}`, { method: 'GET' });
  },
  getAll: (params = {}) => {
    const active = typeof params === 'boolean' ? params : Boolean(params?.active_only);
    return request(`/api/villages${active ? '?active_only=true' : ''}`, { method: 'GET' });
  },
  get: (id) => request(`/api/villages/${id}`, { method: 'GET' }),
  create: (data) =>
    request('/api/villages', {
      method: 'POST',
      body: JSON.stringify(data),
    }),
  update: (id, data) =>
    request(`/api/villages/${id}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),
  delete: (id, hardDelete = false) =>
    request(`/api/villages/${id}${hardDelete ? '?hard_delete=true' : ''}`, {
      method: 'DELETE',
    }),
};

/**
 * Village Demand API service
 */
export const demandsApi = {
  list: (params = {}) => {
    const query = new URLSearchParams();
    if (params.village_id) query.append('village_id', params.village_id);
    if (params.urgency) query.append('urgency', params.urgency);
    const qs = query.toString();
    return request(`/api/demands${qs ? `?${qs}` : ''}`, { method: 'GET' });
  },
  get: (id) => request(`/api/demands/${id}`, { method: 'GET' }),
  create: (data) =>
    request('/api/demands', {
      method: 'POST',
      body: JSON.stringify(data),
    }),
  update: (id, data) =>
    request(`/api/demands/${id}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),
  delete: (id) => request(`/api/demands/${id}`, { method: 'DELETE' }),
};

/**
 * Dashboard API service
 */
export const dashboardApi = {
  getSummary: () => request('/api/dashboard/summary', { method: 'GET' }),
};

/**
 * Transportation Costs API service
 */
export const transportCostsApi = {
  getAll: (params = {}) => {
    const query = new URLSearchParams();
    if (params.warehouse_id) query.append('warehouse_id', params.warehouse_id);
    if (params.village_id) query.append('village_id', params.village_id);
    const qs = query.toString() ? `?${query.toString()}` : '';
    return request(`/api/transportation-costs${qs}`, { method: 'GET' });
  },
  getMatrix: () => request('/api/transportation-costs/matrix', { method: 'GET' }),
  createOrUpdate: (data) =>
    request('/api/transportation-costs', {
      method: 'POST',
      body: JSON.stringify(data),
    }),
  batchUpdate: (costs) =>
    request('/api/transportation-costs/batch', {
      method: 'POST',
      body: JSON.stringify({ costs }),
    }),
  seedSample: () =>
    request('/api/transportation-costs/seed-sample', { method: 'POST' }),
  delete: (id) => request(`/api/transportation-costs/${id}`, { method: 'DELETE' }),
};

/**
 * Disaster Monitoring Parameters API service
 */
export const disasterMonitoringApi = {
  list: (filters = {}) => {
    const query = new URLSearchParams();
    if (filters.disaster_type) query.append('disaster_type', filters.disaster_type);
    if (filters.severity) query.append('severity', filters.severity);
    if (filters.village_id) query.append('village_id', filters.village_id);
    const qs = query.toString() ? `?${query.toString()}` : '';
    return request(`/api/disaster-monitoring${qs}`, { method: 'GET' });
  },
  get: (id) => request(`/api/disaster-monitoring/${id}`, { method: 'GET' }),
  create: (data) =>
    request('/api/disaster-monitoring', {
      method: 'POST',
      body: JSON.stringify(data),
    }),
  update: (id, data) =>
    request(`/api/disaster-monitoring/${id}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),
  delete: (id) => request(`/api/disaster-monitoring/${id}`, { method: 'DELETE' }),
  getLiveWeather: (villageId) =>
    request(`/api/disaster-monitoring/live-weather?village_id=${villageId}`, { method: 'GET' }, 15000),
};

/**
 * Emergency Alerts & Configurable Thresholds API service
 */
export const alertsApi = {
  list: (filters = {}) => {
    const query = new URLSearchParams();
    if (filters.status) query.append('status', filters.status);
    if (filters.severity) query.append('severity', filters.severity);
    if (filters.disaster_type) query.append('disaster_type', filters.disaster_type);
    if (filters.unread_only) query.append('unread_only', 'true');
    const qs = query.toString() ? `?${query.toString()}` : '';
    return request(`/api/alerts${qs}`, { method: 'GET' });
  },
  getSummary: () => request('/api/alerts/summary', { method: 'GET' }),
  markRead: (id) => request(`/api/alerts/${id}/read`, { method: 'POST' }),
  markAllRead: () => request('/api/alerts/read-all', { method: 'POST' }),
  acknowledge: (id) => request(`/api/alerts/${id}/acknowledge`, { method: 'POST' }),
  getThresholds: () => request('/api/alerts/thresholds', { method: 'GET' }),
  updateThreshold: (id, data) =>
    request(`/api/alerts/thresholds/${id}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),
};

/**
 * Optimization API service
 */
export const optimizationApi = {
  getOverview: () => request('/api/optimization/overview', { method: 'GET' }),
  solve: (scenarioName) => {
    const qs = scenarioName ? `?scenario_name=${encodeURIComponent(scenarioName)}` : '';
    return request(`/api/optimization/solve${qs}`, { method: 'POST' });
  },
  simulate: (data) =>
    request('/api/optimization/simulate', {
      method: 'POST',
      body: JSON.stringify(data),
    }),
  getRuns: (params = {}) => {
    const query = new URLSearchParams();
    if (params.limit) query.append('limit', params.limit);
    if (params.is_scenario !== undefined) query.append('is_scenario', params.is_scenario);
    const qs = query.toString() ? `?${query.toString()}` : '';
    return request(`/api/optimization/runs${qs}`, { method: 'GET' });
  },
  getRun: (id) => request(`/api/optimization/runs/${id}`, { method: 'GET' }),
  deleteRun: (id) => request(`/api/optimization/runs/${id}`, { method: 'DELETE' }),
  compare: (runAId, runBId) =>
    request(`/api/optimization/compare?run_a_id=${runAId}&run_b_id=${runBId}`, { method: 'GET' }),
  getScenarios: () => request('/api/optimization/scenarios', { method: 'GET' }),
  seedScenario: (scenarioKey, runSolver = true) =>
    request(
      `/api/optimization/seed-scenario?scenario_key=${encodeURIComponent(scenarioKey)}&run_solver=${runSolver}`,
      { method: 'POST' }
    ),
};

/**
 * Analytics & Maps API service
 */
export const analyticsApi = {
  getOverview: (params = {}) => {
    const query = new URLSearchParams();
    if (params.plan_id) query.append('plan_id', params.plan_id);
    if (params.warehouse_id) query.append('warehouse_id', params.warehouse_id);
    if (params.village_id) query.append('village_id', params.village_id);
    if (params.supply_id) query.append('supply_id', params.supply_id);
    if (params.urgency) query.append('urgency', params.urgency);
    const qs = query.toString() ? `?${query.toString()}` : '';
    return request(`/api/analytics/overview${qs}`, { method: 'GET' });
  },
};

/**
 * India Disaster Intelligence API service
 */
export const disasterIntelligenceApi = {
  getSummary: () => request('/api/disaster-intelligence/summary', { method: 'GET' }),
  listEvents: (params = {}) => {
    const query = new URLSearchParams();
    if (params.state) query.append('state', params.state);
    if (params.disaster_type) query.append('disaster_type', params.disaster_type);
    if (params.severity) query.append('severity', params.severity);
    if (params.source_name) query.append('source_name', params.source_name);
    if (params.event_status) query.append('event_status', params.event_status);
    const qs = query.toString() ? `?${query.toString()}` : '';
    return request(`/api/disaster-intelligence/events${qs}`, { method: 'GET' });
  },
  getEvent: (eventId) => request(`/api/disaster-intelligence/events/${eventId}`, { method: 'GET' }),
  syncAll: () => request('/api/disaster-intelligence/sync', { method: 'POST' }),
  submitAssessment: (eventId, payload) =>
    request(`/api/disaster-intelligence/events/${eventId}/assessments`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateStatus: (eventId, payload) =>
    request(`/api/disaster-intelligence/events/${eventId}/status`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
};

export default {
  API_BASE_URL,
  checkBackendHealth,
  warehousesApi,
  suppliesApi,
  inventoryApi,
  villagesApi,
  demandsApi,
  dashboardApi,
  transportCostsApi,
  optimizationApi,
  analyticsApi,
  disasterIntelligenceApi,
};


