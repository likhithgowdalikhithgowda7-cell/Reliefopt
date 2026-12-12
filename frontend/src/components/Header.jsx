import React, { useState, useEffect, useRef } from 'react';
import {
  ShieldAlert,
  LayoutDashboard,
  Warehouse,
  Boxes,
  Layers,
  MapPin,
  ClipboardList,
  Home,
  Cpu,
  Map,
  Activity,
  Bell,
  Globe,
  Database,
  ChevronDown,
  Menu,
  X,
} from 'lucide-react';

const DATA_MANAGEMENT_ITEMS = [
  { id: 'warehouses', label: 'Warehouses', icon: <Warehouse size={16} /> },
  { id: 'supplies', label: 'Supplies', icon: <Boxes size={16} /> },
  { id: 'inventory', label: 'Inventory', icon: <Layers size={16} /> },
  { id: 'villages', label: 'Villages', icon: <MapPin size={16} /> },
  { id: 'demands', label: 'Demand', icon: <ClipboardList size={16} /> },
];

const DISASTER_RESPONSE_ITEMS = [
  { id: 'monitoring', label: 'Disaster Monitoring', icon: <Activity size={16} /> },
  { id: 'intelligence', label: 'India Disaster Intelligence', icon: <Globe size={16} /> },
  { id: 'alerts', label: 'Emergency Alerts', icon: <Bell size={16} /> },
];

export default function Header({
  status,
  currentTab,
  onSelectTab,
  unreadAlertsCount = 0,
  recentAlerts = [],
  onMarkAlertRead,
  onAcknowledgeAlert,
  onMarkAllAlertsRead,
}) {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [openDropdown, setOpenDropdown] = useState(null); // 'data' | 'disaster' | null
  const navRef = useRef(null);

  const navItems = [
    { id: 'landing', label: 'Home', icon: <Home size={15} /> },
    { id: 'dashboard', label: 'Dashboard', icon: <LayoutDashboard size={15} /> },
    ...DATA_MANAGEMENT_ITEMS,
    ...DISASTER_RESPONSE_ITEMS,
    { id: 'optimization', label: 'Optimization', icon: <Cpu size={15} /> },
    { id: 'analytics_maps', label: 'Analytics & Maps', icon: <Map size={15} /> },
  ];

  const isDataGroupActive = DATA_MANAGEMENT_ITEMS.some((item) => item.id === currentTab);
  const isDisasterGroupActive = DISASTER_RESPONSE_ITEMS.some((item) => item.id === currentTab);

  // Close mobile menu on resize to desktop
  useEffect(() => {
    const handleResize = () => {
      if (window.innerWidth > 1024) {
        setMobileMenuOpen(false);
      }
    };
    window.addEventListener('resize', handleResize);
    return () => window.removeEventListener('resize', handleResize);
  }, []);

  // Close dropdowns when clicking outside or pressing Escape
  useEffect(() => {
    const handleClickOutside = (event) => {
      if (navRef.current && !navRef.current.contains(event.target)) {
        setOpenDropdown(null);
      }
    };
    const handleKeyDown = (event) => {
      if (event.key === 'Escape') {
        setOpenDropdown(null);
        setNotifOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, []);

  const handleNavClick = (tabId) => {
    onSelectTab(tabId);
    setOpenDropdown(null);
    setMobileMenuOpen(false);
  };

  const toggleDropdown = (groupKey) => {
    setNotifOpen(false);
    setOpenDropdown((prev) => (prev === groupKey ? null : groupKey));
  };

  return (
    <header className="header">
      <div className="header-container">
        {/* Brand logo & title */}
        <div
          className="brand-wrapper"
          onClick={() => handleNavClick('landing')}
          style={{ cursor: 'pointer' }}
          role="button"
          tabIndex={0}
        >
          <div className="brand-icon-box">
            <ShieldAlert size={24} strokeWidth={2.2} />
          </div>
          <div className="brand-text-group">
            <span className="brand-title">ReliefOpt</span>
            <span className="brand-subtitle">Smart Emergency Relief Distribution</span>
          </div>
        </div>

        {/* Desktop Navigation links (single horizontal row with grouped dropdowns) */}
        <div className="header-actions">
          <nav className="desktop-nav" aria-label="Main Navigation" ref={navRef}>
            <ul className="nav-links">
              <li>
                <button
                  onClick={() => handleNavClick('landing')}
                  className={`nav-link-btn ${currentTab === 'landing' ? 'active' : ''}`}
                  title="Home"
                >
                  <Home size={16} />
                  <span>Home</span>
                </button>
              </li>

              <li>
                <button
                  onClick={() => handleNavClick('dashboard')}
                  className={`nav-link-btn ${currentTab === 'dashboard' ? 'active' : ''}`}
                  title="Dashboard"
                >
                  <LayoutDashboard size={16} />
                  <span>Dashboard</span>
                </button>
              </li>

              {/* Data Management Dropdown */}
              <li className="nav-dropdown-wrapper">
                <button
                  type="button"
                  onClick={() => toggleDropdown('data')}
                  className={`nav-link-btn ${isDataGroupActive ? 'active' : ''}`}
                  aria-expanded={openDropdown === 'data'}
                  aria-haspopup="menu"
                >
                  <Database size={16} />
                  <span>Data Management</span>
                  <ChevronDown
                    size={15}
                    style={{
                      transform: openDropdown === 'data' ? 'rotate(180deg)' : 'rotate(0deg)',
                      transition: 'transform 0.15s ease',
                    }}
                  />
                </button>
                {openDropdown === 'data' && (
                  <ul className="nav-dropdown-menu" role="menu" aria-label="Data Management Menu">
                    {DATA_MANAGEMENT_ITEMS.map((item) => (
                      <li key={item.id} role="none">
                        <button
                          type="button"
                          role="menuitem"
                          onClick={() => handleNavClick(item.id)}
                          className={`nav-dropdown-item ${currentTab === item.id ? 'active' : ''}`}
                        >
                          {item.icon}
                          <span>{item.label}</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </li>

              {/* Disaster Response Dropdown */}
              <li className="nav-dropdown-wrapper">
                <button
                  type="button"
                  onClick={() => toggleDropdown('disaster')}
                  className={`nav-link-btn ${isDisasterGroupActive ? 'active' : ''}`}
                  aria-expanded={openDropdown === 'disaster'}
                  aria-haspopup="menu"
                >
                  <Activity size={16} />
                  <span>Disaster Response</span>
                  <ChevronDown
                    size={15}
                    style={{
                      transform: openDropdown === 'disaster' ? 'rotate(180deg)' : 'rotate(0deg)',
                      transition: 'transform 0.15s ease',
                    }}
                  />
                </button>
                {openDropdown === 'disaster' && (
                  <ul className="nav-dropdown-menu" role="menu" aria-label="Disaster Response Menu">
                    {DISASTER_RESPONSE_ITEMS.map((item) => (
                      <li key={item.id} role="none">
                        <button
                          type="button"
                          role="menuitem"
                          onClick={() => handleNavClick(item.id)}
                          className={`nav-dropdown-item ${currentTab === item.id ? 'active' : ''}`}
                        >
                          {item.icon}
                          <span>{item.label}</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </li>

              <li>
                <button
                  onClick={() => handleNavClick('optimization')}
                  className={`nav-link-btn ${currentTab === 'optimization' ? 'active' : ''}`}
                  title="Optimization"
                >
                  <Cpu size={16} />
                  <span>Optimization</span>
                </button>
              </li>

              <li>
                <button
                  onClick={() => handleNavClick('analytics_maps')}
                  className={`nav-link-btn ${currentTab === 'analytics_maps' ? 'active' : ''}`}
                  title="Analytics & Maps"
                >
                  <Map size={16} />
                  <span>Analytics & Maps</span>
                </button>
              </li>
            </ul>
          </nav>

          {/* In-App Notification Bell & Dropdown Panel */}
          <div style={{ position: 'relative' }}>
            <button
              type="button"
              onClick={() => setNotifOpen((prev) => !prev)}
              className="nav-link-btn"
              aria-label="In-App Notifications"
              title="Emergency Risk Notifications"
              style={{ position: 'relative', padding: '8px 10px' }}
            >
              <Bell size={18} />
              {unreadAlertsCount > 0 && (
                <span
                  data-testid="unread-alerts-badge"
                  style={{
                    position: 'absolute',
                    top: '1px',
                    right: '2px',
                    background: '#dc2626',
                    color: '#ffffff',
                    borderRadius: '9999px',
                    fontSize: '0.68rem',
                    fontWeight: 700,
                    minWidth: '17px',
                    height: '17px',
                    display: 'inline-flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    padding: '0 4px',
                  }}
                >
                  {unreadAlertsCount}
                </span>
              )}
            </button>

            {notifOpen && (
              <div
                role="region"
                aria-label="Notification Panel"
                style={{
                  position: 'absolute',
                  right: 0,
                  top: 'calc(100% + 8px)',
                  width: '340px',
                  maxHeight: '420px',
                  overflowY: 'auto',
                  background: '#ffffff',
                  border: '1px solid #cbd5e1',
                  borderRadius: '10px',
                  boxShadow: '0 10px 25px rgba(15,23,42,0.16)',
                  zIndex: 1100,
                  padding: '12px',
                }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '10px', borderBottom: '1px solid #e2e8f0', paddingBottom: '8px' }}>
                  <strong style={{ fontSize: '0.88rem', color: '#0f172a' }}>
                    Risk Notifications ({unreadAlertsCount} unread)
                  </strong>
                  {unreadAlertsCount > 0 && (
                    <button
                      type="button"
                      onClick={() => onMarkAllAlertsRead?.()}
                      style={{ fontSize: '0.76rem', color: '#2563eb', fontWeight: 600, background: 'none', border: 'none', cursor: 'pointer' }}
                    >
                      Mark all read
                    </button>
                  )}
                </div>

                {recentAlerts.length === 0 ? (
                  <div style={{ fontSize: '0.82rem', color: '#64748b', padding: '16px 4px', textAlign: 'center' }}>
                    No notifications for the active scenario.
                  </div>
                ) : (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                    {recentAlerts.slice(0, 6).map((a) => (
                      <div
                        key={a.id}
                        style={{
                          padding: '8px 10px',
                          borderRadius: '6px',
                          background: a.is_read ? '#f8fafc' : '#fef2f2',
                          border: `1px solid ${a.is_read ? '#e2e8f0' : '#fecaca'}`,
                          fontSize: '0.8rem',
                        }}
                      >
                        <div style={{ display: 'flex', justifyContent: 'space-between', fontWeight: 700, color: '#0f172a' }}>
                          <span>{a.disaster_type} — {a.severity}</span>
                          <span style={{ fontSize: '0.72rem', color: '#64748b' }}>{a.status}</span>
                        </div>
                        <div style={{ color: '#475569', marginTop: '2px' }}>
                          {a.village_name || a.location_name}
                        </div>
                        <div style={{ display: 'flex', gap: '8px', marginTop: '6px' }}>
                          {!a.is_read && (
                            <button
                              type="button"
                              onClick={() => onMarkAlertRead?.(a.id)}
                              style={{ fontSize: '0.74rem', color: '#2563eb', background: 'none', border: 'none', padding: 0, cursor: 'pointer', fontWeight: 600 }}
                            >
                              Mark Read
                            </button>
                          )}
                          {a.status === 'Active' && (
                            <button
                              type="button"
                              onClick={() => onAcknowledgeAlert?.(a.id)}
                              style={{ fontSize: '0.74rem', color: '#16a34a', background: 'none', border: 'none', padding: 0, cursor: 'pointer', fontWeight: 600 }}
                            >
                              Acknowledge
                            </button>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                <button
                  type="button"
                  onClick={() => {
                    setNotifOpen(false);
                    handleNavClick('alerts');
                  }}
                  className="btn btn-primary btn-sm"
                  style={{ width: '100%', marginTop: '10px', justifyContent: 'center' }}
                >
                  Open Emergency Alerts Page
                </button>
              </div>
            )}
          </div>

          {/* Mobile Menu Toggle Button */}
          <button
            className="mobile-nav-toggle"
            onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
            aria-label={mobileMenuOpen ? 'Close Navigation Menu' : 'Open Navigation Menu'}
            aria-expanded={mobileMenuOpen}
          >
            {mobileMenuOpen ? <X size={22} /> : <Menu size={22} />}
          </button>
        </div>
      </div>

      {/* Mobile Navigation Drawer / Dropdown */}
      {mobileMenuOpen && (
        <>
          <div
            className="mobile-nav-backdrop"
            onClick={() => setMobileMenuOpen(false)}
            aria-hidden="true"
          />
          <nav className="mobile-nav-menu" aria-label="Mobile Navigation">
            <div className="mobile-nav-header">
              <span className="mobile-nav-heading">Navigation Menu</span>
              <button
                className="mobile-nav-close"
                onClick={() => setMobileMenuOpen(false)}
                aria-label="Close Menu"
              >
                <X size={18} />
              </button>
            </div>
            <ul className="mobile-nav-list">
              {navItems.map((item) => (
                <li key={item.id}>
                  <button
                    onClick={() => handleNavClick(item.id)}
                    className={`mobile-nav-item ${currentTab === item.id ? 'active' : ''}`}
                  >
                    <span className="mobile-nav-icon">{item.icon}</span>
                    <span className="mobile-nav-label">{item.label}</span>
                    {currentTab === item.id && <span className="mobile-nav-indicator" />}
                  </button>
                </li>
              ))}
            </ul>
          </nav>
        </>
      )}
    </header>
  );
}
