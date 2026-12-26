import React, { lazy, Suspense } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { fetchMetrics } from './api/client';
import { BrowserRouter as Router, Routes, Route, Link, NavLink, useLocation, Navigate, useNavigate } from 'react-router-dom';
import { TierProvider, useTier } from './contexts/TierContext';
const Dashboard = lazy(() => import('./pages/Dashboard'));
const Agents = lazy(() => import('./pages/Agents'));
const GraphView = lazy(() => import('./pages/GraphView'));
const Approvals = lazy(() => import('./pages/Approvals'));
const Threats = lazy(() => import('./pages/Threats'));
const Memory = lazy(() => import('./pages/Memory'));
const AuditLogs = lazy(() => import('./pages/AuditLogs'));
const Settings = lazy(() => import('./pages/Settings'));
import Login from './pages/Login';
const Devices = lazy(() => import('./pages/Devices'));
const ApiKeys = lazy(() => import('./pages/ApiKeys'));
const Simulator = lazy(() => import('./pages/Simulator'));
const PaymentOps = lazy(() => import('./pages/PaymentOps'));
import { Shield, Users, Network, CheckSquare, AlertTriangle, Cpu, FileText, Settings as SettingsIcon, LayoutDashboard, Monitor, Key, LogOut, Crosshair, Activity } from 'lucide-react';

const menuGroups = [
  {
    title: 'Core Operations',
    items: [
      { text: 'Simulator', icon: <Crosshair size={18} />, path: '/simulator' },
      { text: 'Payment Ops', icon: <Activity size={18} />, path: '/payment-ops' },
      { text: 'Dashboard', icon: <LayoutDashboard size={18} />, path: '/' },
      { text: 'Devices & Agents', icon: <Monitor size={18} />, path: '/devices' },
    ]
  },
  {
    title: 'Security Posture',
    items: [
      { text: 'Threats', icon: <AlertTriangle size={18} />, path: '/threats' },
      { text: 'Approvals', icon: <CheckSquare size={18} />, path: '/approvals' },
    ]
  },
  {
    title: 'System & Platform',
    items: [
      { text: 'Agents', icon: <Users size={18} />, path: '/agents' },
      { text: 'Memory', icon: <Cpu size={18} />, path: '/memory' },
      { text: 'Graph View', icon: <Network size={18} />, path: '/graph' },
      { text: 'Developer Keys', icon: <Key size={18} />, path: '/keys' },
      { text: 'Audit Logs', icon: <FileText size={18} />, path: '/audit' },
      { text: 'Settings', icon: <SettingsIcon size={18} />, path: '/settings' },
    ]
  }
];

function ProtectedRoute({ children }: { children: JSX.Element }) {
  const token = sessionStorage.getItem('token');
  if (!token) {
    return <Navigate to="/login" replace />;
  }
  return children;
}

function AppContent() {
  const location = useLocation();
  const navigate = useNavigate();
  const { tier, toggleTier } = useTier();
  const isAuthPage = location.pathname === '/login';

  const queryClient = useQueryClient();
  const { data: metrics, isError: metricsError } = useQuery({
    queryKey: ['metrics'], queryFn: fetchMetrics, refetchInterval: 5000,
    enabled: !isAuthPage && !!sessionStorage.getItem('token'), retry: false,
  });

  const blockedCount = metrics?.kpis?.active_threats || 0;

  if (isAuthPage) {
    return (
      <Routes>
        <Route path="/login" element={<Login />} />
      </Routes>
    );
  }

  const handleLogout = () => {
    sessionStorage.clear();
    queryClient.clear();
    navigate('/login');
  };

  return (
    <div className="app-container">
      <a className="skip-link" href="#main-content">Skip to content</a>
      <aside className="sidebar">
        <div className="sidebar-header">
          <Shield className="sidebar-icon" size={24} />
          <span>GuardianOS</span>
        </div>

        <a className="nav-link" href="/demo/" style={{color: '#b6beff', paddingLeft: 24}}>Guided demo &rarr;</a>
        <nav className="nav-links" style={{ overflowY: 'auto' }}>
          {menuGroups.map((group) => (
            <div key={group.title} style={{ marginBottom: '4px' }}>
              <div className="nav-group-title">{group.title}</div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
                {group.items.filter(item => {
                  if (tier === 'PERSONAL' && ['Devices & Agents', 'Agents'].includes(item.text)) {
                    return false;
                  }
                  return true;
                }).map((item) => {
                  const isRoot = item.path === '/';
                  return (
                    <NavLink
                      key={item.text}
                      to={item.path}
                      end={isRoot}
                      className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
                    >
                      {item.icon}
                      <span>{item.text}</span>
                      {item.text === 'Threats' && blockedCount > 0 && (
                        <span className="badge danger" style={{ marginLeft: 'auto', padding: '2px 8px', borderRadius: '10px', fontSize: '0.7rem' }}>
                          <span title="Total blocked inspections">{blockedCount}</span>
                        </span>
                      )}
                      {(item as any).badge && item.text !== 'Threats' && (
                        <span className="badge danger" style={{ marginLeft: 'auto', padding: '2px 8px', borderRadius: '10px', fontSize: '0.7rem' }}>
                          {(item as any).badge}
                        </span>
                      )}
                    </NavLink>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>

        <div style={{ marginTop: 'auto', padding: '16px 20px', borderTop: '1px solid var(--border-subtle)', display: 'flex', flexDirection: 'column', gap: '16px' }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '12px', background: 'rgba(255,255,255,0.05)', borderRadius: '8px' }}>
            <span style={{ fontSize: '0.85rem', fontWeight: 600, color: 'var(--text-main)' }}>{tier === 'ENTERPRISE' ? 'Full dashboard' : 'Compact view'}</span>
            <button
              onClick={toggleTier}
              aria-label="Toggle dashboard layout" aria-pressed={tier === 'ENTERPRISE'}
              style={{
                width: '40px', height: '20px', borderRadius: '10px', background: tier === 'ENTERPRISE' ? 'var(--primary)' : 'rgba(255,255,255,0.2)', border: 'none', position: 'relative', cursor: 'pointer', transition: 'all 0.3s'
              }}
            >
              <div style={{
                width: '16px', height: '16px', borderRadius: '50%', background: '#fff', position: 'absolute', top: '2px', left: tier === 'ENTERPRISE' ? '22px' : '2px', transition: 'all 0.3s'
              }} />
            </button>
          </div>
          <button onClick={handleLogout} style={{ display: 'flex', alignItems: 'center', gap: '8px', background: 'transparent', border: 'none', color: 'var(--text-muted)', cursor: 'pointer', padding: 0 }}>
            <LogOut size={16} /> Sign out
          </button>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <div style={{ width: '8px', height: '8px', borderRadius: '50%', background: 'var(--success)' }} />
            <span style={{ color: 'var(--text-muted)', fontSize: '0.8rem', fontWeight: 600 }}>{metricsError ? 'API connection unavailable' : 'Local mock tool demo'}</span>
          </div>
        </div>
      </aside>

      <main id="main-content" className="main-content">
        <Suspense fallback={<p role="status">Loading page...</p>}>
        <Routes location={location}>
          <Route path="/" element={<ProtectedRoute><Dashboard /></ProtectedRoute>} />
          <Route path="/devices" element={<ProtectedRoute><Devices /></ProtectedRoute>} />
          <Route path="/keys" element={<ProtectedRoute><ApiKeys /></ProtectedRoute>} />
          <Route path="/simulator" element={<ProtectedRoute><Simulator /></ProtectedRoute>} />
          <Route path="/payment-ops" element={<ProtectedRoute><PaymentOps /></ProtectedRoute>} />
          <Route path="/approvals" element={<ProtectedRoute><Approvals /></ProtectedRoute>} />
          <Route path="/threats" element={<ProtectedRoute><Threats /></ProtectedRoute>} />
          <Route path="/agents" element={<ProtectedRoute><Agents /></ProtectedRoute>} />
          <Route path="/memory" element={<ProtectedRoute><Memory /></ProtectedRoute>} />
          <Route path="/graph" element={<ProtectedRoute><GraphView /></ProtectedRoute>} />
          <Route path="/audit" element={<ProtectedRoute><AuditLogs /></ProtectedRoute>} />
          <Route path="*" element={<Navigate to="/" replace />} />
          <Route path="/settings" element={<ProtectedRoute><Settings /></ProtectedRoute>} />
        </Routes>
      </Suspense>
      </main>
    </div>
  );
}

function App() {
  return (
    <TierProvider>
      <Router>
        <AppContent />
      </Router>
    </TierProvider>
  );
}

export default App;
