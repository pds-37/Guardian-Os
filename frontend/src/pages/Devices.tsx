import React, { useState } from 'react';
import { Monitor, Download, ShieldCheck, Cpu, AlertTriangle } from 'lucide-react';
import { useQuery } from '@tanstack/react-query';
import { fetchAgents } from '../api/client';


export default function Devices() {
  const [downloading, setDownloading] = useState(false);

  const { data: agents, isLoading, isError } = useQuery({
    queryKey: ['agents'],
    queryFn: fetchAgents,
    refetchInterval: 5000
  });

  return (
    <div style={{ padding: '24px', maxWidth: '900px', margin: '0 auto', display: 'flex', flexDirection: 'column', gap: '32px' }}>

      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <div>
          <h1 style={{ margin: '0 0 8px 0', fontSize: '1.8rem', color: 'var(--text-main)' }}>Devices & Agents</h1>
          <p style={{ margin: 0, color: 'var(--text-muted)' }}>Inspect registered agents and their server-side status.</p>
        </div>
        <a className="nav-link" href="/simulator">Open controlled simulator</a>
      </div>

      <div className="glass-panel" style={{ padding: '32px', textAlign: 'center', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '16px' }}>
        <Monitor size={48} color="var(--primary)" />
        <h3 style={{ margin: 0, fontSize: '1.2rem', color: 'var(--text-main)' }}>Controlled agent integration</h3>
        <p style={{ margin: 0, color: 'var(--text-muted)', maxWidth: '500px', lineHeight: '1.5' }}>
          GuardianOS evaluates requests sent to its API. The included mock tool stays inside the demo database. Devices outside this workflow are out of scope.
        </p>
      </div>

      <div>
        <h2 style={{ fontSize: '1.2rem', color: 'var(--text-main)', marginBottom: '16px' }}>Registered agents</h2>

        {isLoading && <p style={{ color: 'var(--text-muted)' }}>Loading agents...</p>}
        {isError && <p style={{ color: 'var(--danger)' }}>Failed to load agents.</p>}

        {!isLoading && !isError && agents?.length === 0 && (
          <div className="glass-panel" style={{ padding: '32px', textAlign: 'center', color: 'var(--text-muted)' }}>
            No registered agents. Run python -m app.cli seed-demo to add a synthetic agent.
          </div>
        )}

        <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
          {agents?.map((agent: any) => (
            <div key={agent.id} className="glass-panel" style={{ padding: '20px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', opacity: agent.status === 'active' ? 1 : 0.7 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '16px' }}>
                <div style={{ background: agent.status === 'active' ? 'rgba(56, 189, 248, 0.1)' : 'var(--bg-main)', padding: '12px', borderRadius: '8px' }}>
                  <Monitor size={24} color={agent.status === 'active' ? 'var(--primary)' : 'var(--text-muted)'} />
                </div>
                <div>
                  <h4 style={{ margin: '0 0 4px 0', color: 'var(--text-main)' }}>{agent.name}</h4>
                  <p style={{ margin: 0, color: 'var(--text-muted)', fontSize: '0.85rem' }}>
                    Registry ID &nbsp; <span style={{ fontFamily: 'var(--font-mono)' }}>{agent.spiffe_id}</span>
                  </p>
                </div>
              </div>

              {agent.status === 'active' ? (
                <div style={{ display: 'flex', alignItems: 'center', gap: '8px', color: 'var(--success)', background: 'rgba(52, 211, 153, 0.1)', padding: '6px 12px', borderRadius: '20px', fontSize: '0.85rem', fontWeight: 500 }}>
                  <ShieldCheck size={16} /> Active
                </div>
              ) : agent.status === 'suspended' ? (
                <div style={{ display: 'flex', alignItems: 'center', gap: '8px', color: 'var(--warning)', background: 'rgba(251, 191, 36, 0.1)', padding: '6px 12px', borderRadius: '20px', fontSize: '0.85rem', fontWeight: 500 }}>
                  <AlertTriangle size={16} /> Suspended
                </div>
              ) : (
                <div style={{ display: 'flex', alignItems: 'center', gap: '8px', color: 'var(--text-muted)', background: 'var(--bg-main)', padding: '6px 12px', borderRadius: '20px', fontSize: '0.85rem', fontWeight: 500 }}>
                  Revoked
                </div>
              )}
            </div>
          ))}
        </div>
      </div>

    </div>
  );
}
