import React, { useState, useEffect, useCallback } from 'react';
import Header from './components/Header';
import ScenarioBar from './components/ScenarioBar';
import Footer from './components/Footer';
import NotificationToast from './components/NotificationToast';
import LandingPage from './pages/LandingPage';
import DashboardPage from './pages/DashboardPage';
import WarehousesPage from './pages/WarehousesPage';
import SuppliesPage from './pages/SuppliesPage';
import InventoryPage from './pages/InventoryPage';
import VillagesPage from './pages/VillagesPage';
import DemandsPage from './pages/DemandsPage';
import OptimizationPage from './pages/OptimizationPage';
import AnalyticsMapsPage from './pages/AnalyticsMapsPage';
import {
  checkBackendHealth,
  optimizationApi,
  setActiveScenarioId as setApiScenarioId,
} from './services/api';
import './styles/App.css';


export default function App() {
  // Navigation state synced with URL hash
  const getInitialTab = () => {
    const hash = window.location.hash.replace('#', '');
    const validTabs = ['landing', 'dashboard', 'warehouses', 'supplies', 'inventory', 'villages', 'demands', 'optimization', 'analytics_maps'];
    return validTabs.includes(hash) ? hash : 'landing';
  };



  const [currentTab, setCurrentTab] = useState(getInitialTab);
  const [notification, setNotification] = useState(null);

  // Active scenario state (defaults to Original Project Data on open)
  const [activeScenario, setActiveScenario] = useState('original');
  const [scenarios, setScenarios] = useState([]);
  const [switchingScenario, setSwitchingScenario] = useState(false);

  // Health check state
  const [status, setStatus] = useState('connecting'); // 'connecting' | 'connected' | 'unavailable'

  const showNotification = useCallback((type, message) => {
    setNotification({ type, message });
  }, []);

  const refreshScenarios = useCallback(async () => {
    const res = await optimizationApi.getScenarios();
    if (res.success && Array.isArray(res.data)) {
      setScenarios(res.data);
    }
  }, []);

  useEffect(() => {
    setApiScenarioId('original');
    refreshScenarios();
  }, [refreshScenarios]);

  useEffect(() => {
    refreshScenarios();
  }, [currentTab, refreshScenarios]);

  const handleSelectScenario = useCallback(
    async (scenarioKey) => {
      if (!scenarioKey || scenarioKey === activeScenario) return;
      setSwitchingScenario(true);
      try {
        const targetMeta = scenarios.find((s) => s.key === scenarioKey);
        if (scenarioKey !== 'original' && targetMeta && !targetMeta.is_seeded) {
          const seedRes = await optimizationApi.seedScenario(scenarioKey, true);
          if (!seedRes.success) {
            showNotification('error', seedRes.error || 'Failed to initialize scenario.');
            setSwitchingScenario(false);
            return;
          }
        }
        setApiScenarioId(scenarioKey);
        setActiveScenario(scenarioKey);
        await refreshScenarios();
        const label =
          scenarioKey === 'original'
            ? 'Original Project Data'
            : targetMeta?.title || scenarioKey;
        showNotification('info', `Switched active dataset to: ${label}`);
      } finally {
        setSwitchingScenario(false);
      }
    },
    [activeScenario, scenarios, refreshScenarios, showNotification]
  );

  const handleSelectTab = (tabId) => {
    setCurrentTab(tabId);
    window.location.hash = tabId === 'landing' ? '' : tabId;
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  // Sync state if user navigates with browser Back/Forward
  useEffect(() => {
    const handleHashChange = () => {
      const hash = window.location.hash.replace('#', '');
      const validTabs = ['landing', 'dashboard', 'warehouses', 'supplies', 'inventory', 'villages', 'demands', 'optimization', 'analytics_maps'];
      setCurrentTab(validTabs.includes(hash) ? hash : 'landing');
    };

    window.addEventListener('hashchange', handleHashChange);
    return () => window.removeEventListener('hashchange', handleHashChange);
  }, []);

  // Health check polling
  const performHealthCheck = useCallback(async () => {
    setStatus((prev) => (prev === 'connected' ? 'connected' : 'connecting'));

    const result = await checkBackendHealth(4000);

    if (result.success && result.data && result.data.status === 'healthy') {
      setStatus('connected');
    } else {
      setStatus('unavailable');
    }
  }, []);

  useEffect(() => {
    performHealthCheck();
    const interval = setInterval(() => {
      performHealthCheck();
    }, 15000);
    return () => clearInterval(interval);
  }, [performHealthCheck]);

  return (
    <div className="app-layout">
      {/* Top Header Navigation */}
      <Header
        status={status}
        currentTab={currentTab}
        onSelectTab={handleSelectTab}
      />

      {/* Global Scenario Selector & Counts Bar */}
      {currentTab !== 'landing' && (
        <ScenarioBar
          scenarios={scenarios}
          activeScenarioId={activeScenario}
          onSelectScenario={handleSelectScenario}
          switchingScenario={switchingScenario}
        />
      )}

      {/* Main Page View */}
      <main className="app-main-content">
        {currentTab === 'landing' && (
          <LandingPage
            onExploreDashboard={() => handleSelectTab('dashboard')}
          />
        )}

        {currentTab === 'dashboard' && (
          <DashboardPage
            key={`dashboard-${activeScenario}`}
            onNavigate={handleSelectTab}
            showNotification={showNotification}
          />
        )}

        {currentTab === 'warehouses' && (
          <WarehousesPage
            key={`warehouses-${activeScenario}`}
            onNavigate={handleSelectTab}
            showNotification={showNotification}
          />
        )}

        {currentTab === 'supplies' && (
          <SuppliesPage
            key={`supplies-${activeScenario}`}
            showNotification={showNotification}
          />
        )}

        {currentTab === 'inventory' && (
          <InventoryPage
            key={`inventory-${activeScenario}`}
            onNavigate={handleSelectTab}
            showNotification={showNotification}
          />
        )}

        {currentTab === 'villages' && (
          <VillagesPage
            key={`villages-${activeScenario}`}
            onNavigate={handleSelectTab}
            showNotification={showNotification}
          />
        )}

        {currentTab === 'demands' && (
          <DemandsPage
            key={`demands-${activeScenario}`}
            onNavigate={handleSelectTab}
            showNotification={showNotification}
          />
        )}

        {currentTab === 'optimization' && (
          <OptimizationPage
            key={`optimization-${activeScenario}`}
            onNavigate={handleSelectTab}
            showNotification={showNotification}
            onSelectScenario={handleSelectScenario}
            onDataMutated={refreshScenarios}
          />
        )}

        {currentTab === 'analytics_maps' && (
          <AnalyticsMapsPage
            key={`analytics-${activeScenario}`}
            onNavigate={handleSelectTab}
            showNotification={showNotification}
          />
        )}
      </main>



      {/* Footer */}
      <Footer />

      {/* Notification Toast */}
      <NotificationToast
        notification={notification}
        onClose={() => setNotification(null)}
      />
    </div>
  );
}
