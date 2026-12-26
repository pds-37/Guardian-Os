import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { apiRequest } from '../api/client';

export default function Settings() {
  const { data, isLoading, isError } = useQuery({ queryKey: ['policy'], queryFn: () => apiRequest('/policy') });
  return <div style={{ maxWidth: 900 }}><h1 className="page-title">Effective Server Policy</h1>
    <p>Read-only policy loaded from the backend. UI layout preferences do not affect authorization.</p>
    <p>This release is a local demo with mock tools. It does not provide system-wide interception, trained semantic detection, sandboxing or network isolation.</p>
    {isLoading && <p role="status">Loading policy...</p>}
    {isError && <p role="alert">Unable to load server policy.</p>}
    {data && <div className="glass-panel" style={{ padding: 24 }}>
      <h2>Decision thresholds</h2><dl>{Object.entries(data.thresholds).map(([k,v]) => <React.Fragment key={k}><dt>{k}</dt><dd>{String(v)}</dd></React.Fragment>)}</dl>
      <p>Inspection and approval lifetime: {data.inspection_ttl_seconds} seconds.</p>
      <p>Unknown actions: {data.unknown_actions}. Failure behavior: {data.failure_behavior}.</p>
      <p>Raw prompts are not retained. Accepted mock action contents and memory facts remain in the local database.</p>
      <h2>Registered mock actions</h2><ul>{data.tools.map((t: any) => <li key={t.operation}>{t.tool}.{t.operation}: {t.risk}/100</li>)}</ul>
    </div>}
  </div>;
}
