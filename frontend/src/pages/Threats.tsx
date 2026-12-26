import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { fetchThreats } from '../api/client';
import { formatDistanceToNow } from 'date-fns';
import { Download, X, Activity, Shield, FileText } from 'lucide-react';
import { useTier } from '../contexts/TierContext';

export default function Threats() {
  const { tier } = useTier();
  const [selectedThreat, setSelectedThreat] = useState<any>(null);

  const { data: threats, isLoading, isError } = useQuery({
    queryKey: ['threats'],
    queryFn: fetchThreats,
    refetchInterval: 5000
  });

  if (isLoading) return <div style={{ padding: '2rem' }}><h3 className="page-title">Loading Threats...</h3></div>;
  if (isError) return <h3 className="text-danger">Error loading threats.</h3>;

  const csvCell = (value: unknown) => {
    const raw = String(value ?? '');
    const safe = /^[=+\-@\t\r]/.test(raw) ? `'${raw}` : raw;
    return `"${safe.replace(/"/g, '""')}"`;
  };

  const exportToCSV = () => {
    if (!threats) return;
    const headers = ['ID', 'Time', 'Threat Type', 'Composite Score', 'Prompt Score', 'Tool Score', 'Decision', 'Agent ID'];
    const rows = threats.map((t: any) => [
      t.id,
      new Date(t.created_at).toISOString(),
      t.threat_types.join('; '),
      t.composite_score,
      t.prompt_score,
      t.tool_score,
      t.decision,
      t.agent_id
    ]);
    const csvContent = [headers, ...rows].map(row => row.map(csvCell).join(',')).join('\n');
    const url = URL.createObjectURL(new Blob([csvContent], { type: 'text/csv;charset=utf-8' }));
    const link = document.createElement('a');
    link.setAttribute('href', url);
    link.setAttribute('download', `threats_export_${new Date().getTime()}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  };

  const ScoreBar = ({ label, score, icon: Icon }: any) => (
    <div style={{ marginBottom: '12px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.8rem', color: 'var(--text-muted)', marginBottom: '4px' }}>
        <span style={{ display: 'flex', alignItems: 'center', gap: '6px' }}><Icon size={14} /> {label}</span>
        <span>{((score || 0) * 100).toFixed(0)}/100</span>
      </div>
      <div style={{ background: 'rgba(255,255,255,0.05)', height: '6px', borderRadius: '3px', overflow: 'hidden' }}>
        <div style={{
          width: `${(score || 0) * 100}%`,
          height: '100%',
          background: score >= 0.8 ? 'var(--danger)' : score >= 0.3 ? 'var(--warning)' : 'var(--success)',
          transition: 'width 0.5s ease-out'
        }} />
      </div>
    </div>
  );

  return (
    <div style={{ paddingBottom: '32px' }}>
      <div className="page-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <h1 className="page-title">Threats / Risk Events</h1>
        <button onClick={exportToCSV} style={{ display: 'flex', alignItems: 'center', gap: '8px', background: 'var(--bg-panel)', border: '1px solid var(--border-subtle)', color: 'var(--text-main)', padding: '8px 16px', borderRadius: '8px', cursor: 'pointer', fontSize: '0.9rem' }}>
          <Download size={16} /> Export CSV
        </button>
      </div>

      <div className="glass-panel table-container">
        <table>
          <thead>
            <tr>
              <th>Time</th>
              <th>Threat Type</th>
              <th>Risk Score</th>
              <th>Decision</th>
              {tier === 'ENTERPRISE' && <th>Agent ID</th>}
            </tr>
          </thead>
          <tbody>
            {threats?.map((threat: any) => (
              <tr key={threat.id} onClick={() => setSelectedThreat(threat)} style={{ cursor: 'pointer' }}>
                <td style={{ color: 'var(--text-muted)' }}>
                  {formatDistanceToNow(new Date(threat.created_at), { addSuffix: true })}
                </td>
                <td>
                  <button className="alert-type" onClick={() => setSelectedThreat(threat)}>
                    {threat.threat_types.join(', ') || 'Policy review'}
                  </button>
                </td>
                <td>
                  <span style={{
                    color: threat.composite_score >= 0.8 ? 'var(--danger)' :
                           threat.composite_score >= 0.3 ? 'var(--warning)' : 'var(--text-main)',
                    fontWeight: 600
                  }}>
                    {(threat.composite_score * 100).toFixed(0)}/100
                  </span>
                </td>
                <td>
                  <span className={`badge ${threat.decision === 'BLOCK' ? 'danger' : 'warning'}`}>
                    {threat.decision}
                  </span>
                </td>
                {tier === 'ENTERPRISE' && (
                  <td style={{ fontFamily: 'Space Mono', fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                    {threat.agent_id.split('-')[0]}
                  </td>
                )}
              </tr>
            ))}
            {(!threats || threats.length === 0) && (
              <tr>
                <td colSpan={tier === 'ENTERPRISE' ? 5 : 4} style={{ textAlign: 'center', color: 'var(--text-muted)', padding: '32px' }}>
                  No threats recorded.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {selectedThreat && (
        <div style={{
          position: 'fixed', top: 0, left: 0, right: 0, bottom: 0,
          background: 'rgba(0,0,0,0.6)', backdropFilter: 'blur(4px)',
          display: 'flex', justifyContent: 'center', alignItems: 'center', zIndex: 1000
        }} onClick={() => setSelectedThreat(null)}>
          <div className="glass-panel" style={{
            width: '600px', maxWidth: '90%', maxHeight: '90vh', overflowY: 'auto',
            padding: '24px', position: 'relative'
          }} role="dialog" aria-label="Threat details" onKeyDown={e => { if (e.key === 'Escape') setSelectedThreat(null); }} onClick={e => e.stopPropagation()}>
            <button autoFocus aria-label="Close threat details"
              onClick={() => setSelectedThreat(null)}
              style={{ position: 'absolute', top: '16px', right: '16px', background: 'transparent', border: 'none', color: 'var(--text-muted)', cursor: 'pointer' }}
            >
              <X size={24} />
            </button>

            <h2 style={{ marginTop: 0, marginBottom: '8px' }}>Risk Event Details</h2>
            <div style={{ fontSize: '0.85rem', color: 'var(--text-muted)', marginBottom: '24px', fontFamily: 'Space Mono' }}>
              ID: {selectedThreat.id}
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px', marginBottom: '24px' }}>
              <div className="glass-panel" style={{ padding: '16px', background: 'rgba(255,255,255,0.02)' }}>
                <h4 style={{ margin: '0 0 12px 0', color: 'var(--text-muted)' }}>Decision</h4>
                <span className={`badge ${selectedThreat.decision === 'BLOCK' ? 'danger' : selectedThreat.decision === 'HUMAN_APPROVAL' ? 'warning' : 'success'}`} style={{ fontSize: '1rem', padding: '4px 12px' }}>
                  {selectedThreat.decision}
                </span>
              </div>
              <div className="glass-panel" style={{ padding: '16px', background: 'rgba(255,255,255,0.02)' }}>
                <h4 style={{ margin: '0 0 12px 0', color: 'var(--text-muted)' }}>Composite Score</h4>
                <span style={{ fontSize: '1.5rem', fontWeight: 700, color: selectedThreat.composite_score >= 0.8 ? 'var(--danger)' : selectedThreat.composite_score >= 0.3 ? 'var(--warning)' : 'var(--text-main)' }}>
                  {(selectedThreat.composite_score * 100).toFixed(0)}/100
                </span>
              </div>
            </div>

            <h3 style={{ marginBottom: '16px', fontSize: '1rem' }}>Score Breakdown</h3>
            <div className="glass-panel" style={{ padding: '20px', marginBottom: '24px', background: 'rgba(255,255,255,0.02)' }}>
              <ScoreBar label="Prompt rule severity" score={selectedThreat.prompt_score} icon={FileText} />
              <ScoreBar label="Tool / Execution Risk" score={selectedThreat.tool_score} icon={Activity} />
              <ul style={{paddingLeft: 20}}>{selectedThreat.top_factors.reasons?.map((r: string) => <li key={r}>{r}</li>)}</ul>
            </div>

            {selectedThreat.action_payload && (
              <>
                <h3 style={{ marginBottom: '16px', fontSize: '1rem' }}>Stored action</h3>
                <pre style={{ background: 'rgba(0,0,0,0.3)', padding: '16px', borderRadius: '8px', overflowX: 'auto', fontSize: '0.85rem', color: 'var(--primary)' }}>
                  {JSON.stringify(selectedThreat.action_payload, null, 2)}
                </pre>
              </>
            )}

            {selectedThreat.approval_id && (
              <div style={{ marginTop: '24px' }}>
                <a href="/approvals" style={{ color: 'var(--primary)', textDecoration: 'none', display: 'flex', alignItems: 'center', gap: '8px' }}>
                  <Shield size={16} /> Open approval queue &rarr;
                </a>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
