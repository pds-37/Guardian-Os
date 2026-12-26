import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { Activity, AlertTriangle, Download, Play, Search, ShieldCheck } from 'lucide-react';
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, ResponsiveContainer, Tooltip, Legend } from 'recharts';
import { API_BASE_URL, apiRequest, fetchAgents, getHeaders } from '../api/client';

async function downloadExport(kind: 'csv' | 'xlsx') {
  const response = await fetch(`${API_BASE_URL}/ops/export/mis.${kind}`, {
    headers: { Authorization: getHeaders().Authorization },
    signal: AbortSignal.timeout(10000),
  });
  if (!response.ok) throw new Error(`Export failed (${response.status})`);
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = `guardianos-ops-mis.${kind}`;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}

export default function PaymentOps() {
  const cache = useQueryClient();
  const [seed, setSeed] = useState(42);
  const [profile, setProfile] = useState('issuer_timeout_spike');
  const [selectedIncident, setSelectedIncident] = useState<string | null>(null);
  const [reversalAgent, setReversalAgent] = useState('');
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  const { data: kpis } = useQuery({ queryKey: ['ops-kpis'], queryFn: () => apiRequest('/ops/kpis') });
  const { data: txs = [] } = useQuery({ queryKey: ['ops-txs'], queryFn: () => apiRequest('/ops/transactions?limit=30') });
  const { data: incidents = [] } = useQuery({ queryKey: ['ops-incidents'], queryFn: () => apiRequest('/ops/incidents') });
  const { data: uat = [] } = useQuery({ queryKey: ['ops-uat'], queryFn: () => apiRequest('/ops/uat') });
  const { data: agents = [] } = useQuery({ queryKey: ['agents'], queryFn: fetchAgents });
  const { data: investigation } = useQuery({
    queryKey: ['ops-investigation', selectedIncident],
    queryFn: () => apiRequest(`/ops/incidents/${selectedIncident}/investigate`),
    enabled: !!selectedIncident,
  });

  const refresh = () => {
    ['ops-kpis', 'ops-txs', 'ops-incidents', 'ops-uat', 'approvals', 'audit'].forEach(k =>
      cache.invalidateQueries({ queryKey: [k] })
    );
  };

  const simulate = useMutation({
    mutationFn: () => apiRequest('/ops/simulate', {
      method: 'POST', body: JSON.stringify({ seed: Number(seed), batch_size: 60, incident_profile: profile }),
    }),
    onSuccess: (d) => { setError(''); setMessage(`Simulated ${d.created_transactions} synthetic transactions (${d.created_api_logs} correlated API logs).`); refresh(); },
    onError: (e: Error) => setError(e.message),
  });

  const detect = useMutation({
    mutationFn: () => apiRequest('/ops/incidents/detect', { method: 'POST' }),
    onSuccess: (d) => { setError(''); setMessage(`Incident detection found ${d.length} active pattern(s).`); refresh(); },
    onError: (e: Error) => setError(e.message),
  });

  const updateIncident = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      apiRequest(`/ops/incidents/${id}`, { method: 'PATCH', body: JSON.stringify({ status }) }),
    onSuccess: () => refresh(),
    onError: (e: Error) => setError(e.message),
  });

  const updateUat = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      apiRequest(`/ops/uat/${id}`, { method: 'PATCH', body: JSON.stringify({ status, actual_result: `Marked ${status} in console` }) }),
    onSuccess: () => refresh(),
    onError: (e: Error) => setError(e.message),
  });

  const reqReversal = useMutation({
    mutationFn: (txRef: string) => {
      const activeAgent = reversalAgent || agents.find((a: any) => a.status === 'active')?.id;
      if (!activeAgent) throw new Error('Select an active agent with mock_payments:reverse scope.');
      return apiRequest(`/ops/transactions/${encodeURIComponent(txRef)}/request-reversal`, {
        method: 'POST',
        body: JSON.stringify({ agent_id: activeAgent, reason: `Synthetic reversal review for ${txRef}` }),
      });
    },
    onSuccess: (d) => {
      setError('');
      setMessage(`Gateway decision: ${d.decision}${d.approval_id ? ' — open Approvals to review before executing.' : ''}`);
      refresh();
    },
    onError: (e: Error) => setError(e.message),
  });

  return (
    <div style={{ paddingBottom: 32, display: 'flex', flexDirection: 'column', gap: 20 }}>
      <div className="page-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12 }}>
        <div>
          <h1 className="page-title">Payment Operations Intelligence</h1>
          <p className="hint" style={{ margin: 0 }}>Synthetic simulation only &mdash; no real funds, cards, customer data, or external payment networks.</p>
        </div>
        <div style={{ display: 'flex', gap: 8 }}>
          <button className="action" type="button" onClick={() => downloadExport('csv').catch(e => setError(e.message))}>
            <Download size={16} /> Export CSV
          </button>
          <button className="action" type="button" onClick={() => downloadExport('xlsx').catch(e => setError(e.message))}>
            <Download size={16} /> Export XLSX
          </button>
        </div>
      </div>

      {error && <p role="alert" className="text-danger">{error}</p>}
      {message && <p role="status" className="hint">{message} <Link to="/approvals">Open Approvals &rarr;</Link></p>}

      <div className="glass-panel" style={{ padding: 20, display: 'flex', flexWrap: 'wrap', gap: 12, alignItems: 'end' }}>
        <label style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
          <span>Seed</span>
          <input type="number" min={1} max={999999} value={seed} onChange={e => setSeed(Number(e.target.value))} />
        </label>
        <label style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
          <span>Incident profile</span>
          <select value={profile} onChange={e => setProfile(e.target.value)}>
            <option value="issuer_timeout_spike">Issuer timeout spike (HTTP 504)</option>
            <option value="gateway_502_burst">Gateway 502 burst (HTTP 502)</option>
            <option value="none">Healthy baseline</option>
          </select>
        </label>
        <button className="action" type="button" disabled={simulate.isPending} onClick={() => simulate.mutate()}>
          <Play size={16} /> Run simulation
        </button>
        <button className="action" type="button" disabled={detect.isPending} onClick={() => detect.mutate()}>
          <AlertTriangle size={16} /> Detect incidents
        </button>
        <label style={{ display: 'flex', flexDirection: 'column', gap: 4, marginLeft: 'auto' }}>
          <span>Reversal agent</span>
          <select value={reversalAgent} onChange={e => setReversalAgent(e.target.value)}>
            <option value="">Default active agent</option>
            {agents.filter((a: any) => a.status === 'active').map((a: any) => (
              <option key={a.id} value={a.id}>{a.name}</option>
            ))}
          </select>
        </label>
      </div>

      {kpis && (
        <div className="kpi-grid">
          <div className="glass-panel kpi-card"><div><div className="kpi-label">Transactions</div><div className="kpi-value">{kpis.total_transactions}</div></div></div>
          <div className="glass-panel kpi-card"><div><div className="kpi-label">Success rate</div><div className="kpi-value text-success">{kpis.success_rate_pct}%</div></div></div>
          <div className="glass-panel kpi-card"><div><div className="kpi-label">Failure rate</div><div className="kpi-value text-danger">{kpis.failure_rate_pct}%</div></div></div>
          <div className="glass-panel kpi-card"><div><div className="kpi-label">Reversed / p95</div><div className="kpi-value">{kpis.reversed} / {kpis.latency_p95_ms} ms</div></div></div>
        </div>
      )}

      {kpis?.trend?.length > 0 && (
        <div className="glass-panel" style={{ padding: 20 }}>
          <h2 className="section-title"><Activity size={20} /> Success / Failure trend (10-min buckets, UTC)</h2>
          <div style={{ height: 240, width: '100%' }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={kpis.trend}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.08)" />
                <XAxis dataKey="bucket" stroke="var(--text-muted)" />
                <YAxis stroke="var(--text-muted)" />
                <Tooltip />
                <Legend />
                <Bar dataKey="succeeded" stackId="a" fill="#34d399" isAnimationActive={false} />
                <Bar dataKey="failed" stackId="a" fill="#f87171" isAnimationActive={false} />
                <Bar dataKey="reversed" stackId="a" fill="#fbbf24" isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      <div className="glass-panel table-container">
        <h2 className="section-title" style={{ padding: '16px 20px 0' }}><AlertTriangle size={18} /> Detected incidents</h2>
        <table>
          <thead><tr><th>Key</th><th>Severity</th><th>Status</th><th>Affected</th><th>Root cause</th><th>Actions</th></tr></thead>
          <tbody>
            {incidents.map((inc: any) => (
              <tr key={inc.id}>
                <td><code>{inc.incident_key}</code></td>
                <td><span className={`badge ${inc.severity === 'high' ? 'danger' : 'warning'}`}>{inc.severity}</span></td>
                <td>
                  <select aria-label={`Status for ${inc.incident_key}`} value={inc.status} onChange={e => updateIncident.mutate({ id: inc.id, status: e.target.value })}>
                    <option value="open">open</option><option value="investigating">investigating</option>
                    <option value="mitigated">mitigated</option><option value="resolved">resolved</option>
                  </select>
                </td>
                <td>{inc.affected_count}</td>
                <td>{inc.root_cause_summary}</td>
                <td><button type="button" onClick={() => setSelectedIncident(inc.id)}><Search size={14} /> Investigate</button></td>
              </tr>
            ))}
            {incidents.length === 0 && <tr><td colSpan={6} style={{ textAlign: 'center', padding: 20 }}>Run simulation and detect incidents to populate.</td></tr>}
          </tbody>
        </table>
      </div>

      {investigation && (
        <div className="glass-panel" style={{ padding: 20 }}>
          <h2 className="section-title"><Search size={18} /> Root-cause investigation: {investigation.incident_key}</h2>
          <p>{investigation.root_cause_summary} Failure share: <strong>{investigation.failure_share_pct}%</strong> ({investigation.affected_transactions}/{investigation.total_failed_transactions}). Peak upstream latency: <strong>{investigation.max_upstream_latency_ms} ms</strong>.</p>
          <p className="hint">Recommended action: {investigation.recommended_action}</p>
          <pre style={{ maxHeight: 220, overflow: 'auto', fontSize: '0.8rem' }}>{JSON.stringify(investigation.correlated_logs.slice(0, 5), null, 2)}</pre>
        </div>
      )}

      <div className="glass-panel table-container">
        <h2 className="section-title" style={{ padding: '16px 20px 0' }}><ShieldCheck size={18} /> UAT cases</h2>
        <table>
          <thead><tr><th>Key</th><th>Title</th><th>Expected</th><th>Status</th></tr></thead>
          <tbody>
            {uat.map((c: any) => (
              <tr key={c.id}>
                <td><code>{c.case_key}</code></td>
                <td>{c.title}</td>
                <td>{c.expected_behavior}</td>
                <td>
                  <select aria-label={`UAT status for ${c.case_key}`} value={c.status} onChange={e => updateUat.mutate({ id: c.id, status: e.target.value })}>
                    <option value="pending">pending</option><option value="passed">passed</option><option value="failed">failed</option>
                  </select>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="glass-panel table-container">
        <h2 className="section-title" style={{ padding: '16px 20px 0' }}>Recent synthetic transactions</h2>
        <table>
          <thead><tr><th>Ref</th><th>Rail</th><th>Amount (minor)</th><th>Status</th><th>Error</th><th>Latency</th><th>Reversal</th></tr></thead>
          <tbody>
            {txs.map((t: any) => (
              <tr key={t.id}>
                <td><code>{t.tx_ref}</code></td>
                <td>{t.rail}</td>
                <td>{t.amount_cents} {t.currency}</td>
                <td><span className={`badge ${t.status === 'succeeded' ? 'success' : t.status === 'failed' ? 'danger' : 'warning'}`}>{t.status}</span></td>
                <td>{t.error_code || '-'}</td>
                <td>{t.latency_ms} ms</td>
                <td>
                  {t.status === 'succeeded' ? (
                    <button type="button" disabled={reqReversal.isPending} onClick={() => reqReversal.mutate(t.tx_ref)}>Request reversal</button>
                  ) : '-'}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
