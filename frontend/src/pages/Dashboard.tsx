import { useQuery } from '@tanstack/react-query';
import { fetchMetrics } from '../api/client';
import { useNavigate } from 'react-router-dom';
import { ShieldAlert, Activity, Database, Lock, AlertCircle, ChevronRight } from 'lucide-react';
import { LineChart, Line, XAxis, YAxis, CartesianGrid, ResponsiveContainer, ReferenceLine } from 'recharts';
import { useTier } from '../contexts/TierContext';

const formatRelativeTime = (timeStr: string) => {
  try {
    const d = new Date(timeStr);
    const diff = Math.floor((new Date().getTime() - d.getTime()) / 1000);
    if (diff < 60) return 'just now';
    if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
    if (diff < 86400) return `${Math.floor(diff / 3600)}h ${Math.floor((diff % 3600)/60)}m ago`;
    return d.toLocaleDateString();
  } catch {
    return timeStr;
  }
};

export default function Dashboard() {
  const navigate = useNavigate();
  const { tier } = useTier();
  const { data, isError } = useQuery({ queryKey: ['metrics'], queryFn: fetchMetrics, refetchInterval: 5000 });

  if (!data && !isError) {
    return <div style={{ padding: '2rem' }}><h3 className="page-title" style={{ fontSize: '2rem' }}>Loading Dashboard...</h3></div>;
  }

  if (isError || !data) return <h3 className="text-danger">Error loading dashboard data.</h3>;

  const { kpis, recent_alerts, chart_data } = data;

  const formattedChartData = chart_data.map((d: any) => ({
    ...d,
    timeLabel: d.time,
    risk: Math.round(Number(d.risk) * 100)
  }));

  const latestRisk = formattedChartData.length > 0 ? formattedChartData[formattedChartData.length - 1].risk : 0.00;

  const riskLabel = !formattedChartData.length ? 'Awaiting inspection'
    : latestRisk >= 80 ? 'Block' : latestRisk >= 60 ? 'Human review' : latestRisk >= 30 ? 'Flag' : 'Allow';
  const riskColor = latestRisk >= 80 ? 'var(--danger)' : latestRisk >= 30 ? 'var(--warning)' : 'var(--success)';

  return (
    <div style={{ paddingBottom: '32px' }}>

      <div className="page-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <h1 className="page-title">SOC Dashboard</h1>

        <div style={{ display: 'flex', alignItems: 'center', gap: '16px' }}>


          <span className="eyebrow">Latest inspection &nbsp; <strong style={{ color: riskColor }}>{riskLabel}</strong></span>
        </div>
      </div>

      <div className="kpi-grid">
        <div className="glass-panel kpi-card">
          <div className="kpi-icon-wrapper danger">
            <AlertCircle size={28} />
          </div>
          <div>
            <div className="kpi-label">Total blocked</div>
            <div className="kpi-value text-danger">{kpis.active_threats}</div>
          </div>
        </div>

        <div className="glass-panel kpi-card">
          <div className="kpi-icon-wrapper info">
            <Activity size={28} />
          </div>
          <div>
            <div className="kpi-label">Past hour</div>
            <div className="kpi-value text-primary">{kpis.inspections_hr}</div>
          </div>
        </div>

        {tier === 'ENTERPRISE' ? (
          <>
            <div className="glass-panel kpi-card">
              <div className="kpi-icon-wrapper success">
                <Database size={28} />
              </div>
              <div>
                <div className="kpi-label">Active agents</div>
                <div className="kpi-value text-success">{kpis.active_agents}</div>
              </div>
            </div>

            <div className="glass-panel kpi-card">
              <div className="kpi-icon-wrapper warning">
                <Lock size={28} />
              </div>
              <div>
                <div className="kpi-label">Suspended agents</div>
                <div className="kpi-value text-warning">{kpis.frozen_agents}</div>
              </div>
            </div>
          </>
        ) : (
          <div className="glass-panel kpi-card" style={{ gridColumn: 'span 2' }}>
            <div className="kpi-icon-wrapper success">
              <ShieldAlert size={28} />
            </div>
            <div>
              <div className="kpi-label">Local Agent Status</div>
              <div className="kpi-value text-success" style={{ fontSize: '1.5rem' }}>Mock tools only</div>
              <div style={{ color: 'var(--text-muted)', fontSize: '0.85rem', fontWeight: 600 }}>Policies apply to requests routed through GuardianOS</div>
            </div>
          </div>
        )}
      </div>

      <div className="dashboard-grid">
        <div className="glass-panel" style={{ display: 'flex', flexDirection: 'column' }}>

          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '32px' }}>
            <div>
              <h2 className="section-title" style={{ margin: 0, marginBottom: '8px' }}>
                <Activity size={24} color="var(--primary)" style={{ filter: 'drop-shadow(0 0 10px var(--primary-glow))' }} />
                Composite risk trend
              </h2>
              <div style={{ color: 'var(--text-muted)', fontSize: '0.9rem' }}>Last 10 inspections on a 0-100 scale &middot; UTC</div>
            </div>

          </div>

          <div style={{ height: '300px', width: '100%', marginTop: 'auto' }}>
            {!formattedChartData.length ? <p className="hint">Run a request in Simulator to start the chart.</p> : <ResponsiveContainer width="100%" height="100%">
              <LineChart data={formattedChartData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" vertical={false} />
                <XAxis dataKey="timeLabel" stroke="var(--text-muted)" tick={{ fill: 'var(--text-muted)', fontSize: 12 }} tickLine={false} axisLine={false} dy={10} />
                <YAxis stroke="var(--text-muted)" tick={{ fill: 'var(--text-muted)', fontSize: 12 }} tickLine={false} axisLine={false} dx={-10} domain={[0, 100]} ticks={[0, 20, 40, 60, 80, 100]} />
                <ReferenceLine y={80} stroke="var(--danger)" strokeDasharray="3 3" label={{ position: 'top', value: 'block threshold', fill: 'var(--danger)', fontSize: 11, fontWeight: 'bold' }} />
                <Line type="linear" dataKey="risk" stroke="var(--primary)" strokeWidth={3} dot={{ r: 4, fill: 'var(--primary)' }} isAnimationActive={false} style={{ filter: 'drop-shadow(0 0 8px var(--primary-glow))' }} />
              </LineChart>
            </ResponsiveContainer>}
          </div>
        </div>

        <div className="glass-panel" style={{ display: 'flex', flexDirection: 'column' }}>

          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '24px' }}>
            <h2 className="section-title" style={{ margin: 0 }}>
              <AlertCircle size={24} color="var(--danger)" style={{ filter: 'drop-shadow(0 0 10px var(--danger-glow))' }} />
              Recent blocks
            </h2>
            <button
              onClick={() => navigate('/threats')}
              style={{
              background: 'transparent', border: '1px solid var(--border-subtle)', color: '#fff',
              padding: '6px 12px', borderRadius: '8px', display: 'flex', alignItems: 'center', gap: '4px', cursor: 'pointer', fontSize: '0.85rem'
            }}>
              All <ChevronRight size={14} />
            </button>
          </div>

          <div className="alert-list" style={{ overflowY: 'auto', paddingRight: '8px', maxHeight: '340px' }}>
            {!recent_alerts.length && <p className="hint">No blocked inspections.</p>}
            {recent_alerts.map((alert: any) => {
              const score = Math.round(alert.risk * 100);
              const threatTitle = alert.threat_type.replace(/_/g, ' ');

              return (
                <div key={alert.id} className="alert-item">
                  <div style={{ width: '100%' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '8px' }}>
                      <span className="alert-type">{threatTitle.toUpperCase()}</span>
                      <span style={{ color: 'var(--text-muted)', fontSize: '0.85rem', fontWeight: 600 }}>{formatRelativeTime(alert.time)}</span>
                    </div>

                    <div className="alert-desc" style={{ whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                      {alert.description}
                    </div>

                    <div style={{ display: 'flex', alignItems: 'center', gap: '12px', marginTop: '12px' }}>
                      <span style={{ color: '#fff', fontSize: '0.85rem', fontWeight: 700 }}>
                        Risk <span style={{ color: score >= 80 ? 'var(--danger)' : 'var(--warning)', marginLeft: '4px' }}>{score}</span>
                      </span>

                      <div style={{ flexGrow: 1, height: '4px', background: 'rgba(255,255,255,0.1)', borderRadius: '4px', overflow: 'hidden' }}>
                        <div style={{ width: `${Math.min(score, 100)}%`, height: '100%', background: score >= 80 ? 'var(--danger)' : 'var(--warning)', borderRadius: '4px', boxShadow: `0 0 8px ${score >= 80 ? 'var(--danger)' : 'var(--warning)'}` }} />
                      </div>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
}
