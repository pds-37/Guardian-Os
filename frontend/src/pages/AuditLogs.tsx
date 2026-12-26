import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { fetchAuditLogs } from '../api/client';
import { Download, Search, Filter } from 'lucide-react';

export default function AuditLogs() {
  const { data: logs, isLoading, isError } = useQuery({
    queryKey: ['audit'],
    queryFn: fetchAuditLogs,
    refetchInterval: 5000
  });

  const [searchTerm, setSearchTerm] = useState('');
  const [filterDecision, setFilterDecision] = useState('ALL');

  if (isLoading) return <div style={{ padding: '2rem' }}><h3 className="page-title">Loading Logs...</h3></div>;
  if (isError) return <h3 className="text-danger">Error loading audit logs.</h3>;

  let filteredLogs = logs || [];
  if (searchTerm) {
    const term = searchTerm.toLowerCase();
    filteredLogs = filteredLogs.filter((log: any) =>
      log.request_id.toLowerCase().includes(term) || log.id.toLowerCase().includes(term) || log.agent_id.toLowerCase().includes(term) || log.threat_types.join(' ').toLowerCase().includes(term)
    );
  }
  if (filterDecision !== 'ALL') {
    filteredLogs = filteredLogs.filter((log: any) => log.decision === filterDecision);
  }

  const csvCell = (value: unknown) => {
    const raw = String(value ?? '');
    const safe = /^[=+\-@\t\r]/.test(raw) ? `'${raw}` : raw;
    return `"${safe.replace(/"/g, '""')}"`;
  };

  const exportToCSV = () => {
    if (!filteredLogs.length) return;
    const headers = ['Event ID', 'Request ID', 'Time', 'Agent ID', 'Threat Types', 'Composite Score', 'Decision', 'Approval Status', 'Execution Status'];
    const rows = filteredLogs.map((log: any) => [
      log.id, log.request_id,
      new Date(log.created_at).toISOString(),
      log.agent_id,
      log.threat_types.join('; '),
      log.composite_score,
      log.decision,
      log.approval_status || 'N/A', log.execution_status || 'N/A'
    ]);
    const csvContent = [headers, ...rows].map(row => row.map(csvCell).join(',')).join('\n');
    const url = URL.createObjectURL(new Blob([csvContent], { type: 'text/csv;charset=utf-8' }));
    const link = document.createElement('a');
    link.setAttribute('href', url);
    link.setAttribute('download', `audit_export_${new Date().getTime()}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  };

  return (
    <div style={{ paddingBottom: '32px' }}>
      <div className="page-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <h1 className="page-title">Inspection history</h1>
        <button onClick={exportToCSV} style={{ display: 'flex', alignItems: 'center', gap: '8px', background: 'var(--bg-panel)', border: '1px solid var(--border-subtle)', color: 'var(--text-main)', padding: '8px 16px', borderRadius: '8px', cursor: 'pointer', fontSize: '0.9rem' }}>
          <Download size={16} /> Export CSV
        </button>
      </div>

      <div style={{ display: 'flex', gap: '16px', marginBottom: '24px' }}>
        <div style={{ display: 'flex', alignItems: 'center', background: 'var(--bg-panel)', border: '1px solid var(--border-subtle)', borderRadius: '8px', padding: '0 12px', flexGrow: 1 }}>
          <Search size={16} color="var(--text-muted)" />
          <input
            aria-label="Search inspection history" type="text"
            placeholder="Search by Event ID, Agent ID, or Threat Type..."
            value={searchTerm}
            onChange={e => setSearchTerm(e.target.value)}
            style={{ background: 'transparent', border: 'none', color: 'var(--text-main)', padding: '12px', width: '100%', outline: 'none' }}
          />
        </div>
        <div style={{ display: 'flex', alignItems: 'center', background: 'var(--bg-panel)', border: '1px solid var(--border-subtle)', borderRadius: '8px', padding: '0 12px' }}>
          <Filter size={16} color="var(--text-muted)" style={{ marginRight: '8px' }} />
          <select aria-label="Filter decisions"
            value={filterDecision}
            onChange={e => setFilterDecision(e.target.value)}
            style={{ background: 'transparent', border: 'none', color: 'var(--text-main)', padding: '12px 0', outline: 'none', cursor: 'pointer' }}
          >
            <option value="ALL" style={{ background: '#1a1a1a', color: '#fff' }}>All Outcomes</option>
            <option value="BLOCK" style={{ background: '#1a1a1a', color: '#fff' }}>Blocked</option>
            <option value="HUMAN_APPROVAL" style={{ background: '#1a1a1a', color: '#fff' }}>Human review</option>
            <option value="FLAG">Flag</option>
            <option value="ALLOW" style={{ background: '#1a1a1a', color: '#fff' }}>Allow</option>
          </select>
        </div>
      </div>

      <div className="glass-panel table-container">
        <table>
          <thead>
            <tr>
              <th>Time</th>
              <th>Agent ID</th>
              <th>Threat Type</th>
              <th>Score</th>
              <th>Decision</th>
              <th>Approval</th>
              <th>Execution</th>
            </tr>
          </thead>
          <tbody>
            {filteredLogs.map((log: any) => (
              <tr key={log.id}>
                <td style={{ color: 'var(--text-muted)', fontSize: '0.85rem' }}>
                  {new Date(log.created_at).toLocaleString()}
                </td>
                <td style={{ fontFamily: 'Space Mono', fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                  {log.agent_id.split('-')[0]}
                </td>
                <td>
                  <span className="alert-type">
                    {log.threat_types.join(', ') || 'N/A'}
                  </span>
                </td>
                <td style={{ fontWeight: 600, color: log.composite_score >= 0.8 ? 'var(--danger)' : log.composite_score >= 0.3 ? 'var(--warning)' : 'var(--text-main)' }}>
                  {(log.composite_score * 100).toFixed(0)}/100
                </td>
                <td>
                  <span className={`badge ${log.decision === 'BLOCK' ? 'danger' : log.decision !== 'ALLOW' ? 'warning' : 'success'}`}>
                    {log.decision}
                  </span>
                </td>
                <td>
                  {log.approval_status ? (
                    <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)', textTransform: 'uppercase', padding: '2px 6px', background: 'rgba(255,255,255,0.05)', borderRadius: '4px' }}>
                      {log.approval_status}
                    </span>
                  ) : (
                    <span style={{ color: 'var(--text-muted)' }}>-</span>
                  )}
                </td>
                <td>{log.execution_status || '-'}</td>
              </tr>
            ))}
            {filteredLogs.length === 0 && (
              <tr>
                <td colSpan={7} style={{ textAlign: 'center', color: 'var(--text-muted)', padding: '32px' }}>
                  No audit logs match the criteria.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
