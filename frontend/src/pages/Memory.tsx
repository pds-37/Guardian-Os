import React, { useState, useEffect } from 'react';
import { useQuery } from '@tanstack/react-query';
import { fetchAgents, fetchMemory } from '../api/client';
import { formatDistanceToNow } from 'date-fns';

export default function Memory() {
  const { data: agents, isError: agentsError } = useQuery({ queryKey: ['agents'], queryFn: fetchAgents });
  const [selectedAgentId, setSelectedAgentId] = useState<string | null>(null);

  useEffect(() => {
    if (agents && agents.length > 0 && !selectedAgentId) {
      setSelectedAgentId(agents[0].id);
    }
  }, [agents, selectedAgentId]);

  const { data: memories, isLoading, isError } = useQuery({
    queryKey: ['memory', selectedAgentId],
    queryFn: () => fetchMemory(selectedAgentId!),
    enabled: !!selectedAgentId,
    refetchInterval: 5000
  });

  if (agentsError || isError) return <p role="alert">Unable to load memory records.</p>;
  return (
    <div style={{ paddingBottom: '32px' }}>
      <div className="page-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <h1 className="page-title">Memory Explorer</h1>
        {agents && (
          <select aria-label="Agent memory"
            value={selectedAgentId || ''}
            onChange={e => setSelectedAgentId(e.target.value)}
            style={{
              padding: '10px 16px',
              background: 'var(--bg-panel)',
              color: 'var(--text-main)',
              border: '1px solid var(--border-subtle)',
              borderRadius: '8px',
              fontFamily: 'inherit'
            }}
          >
            {agents.map((a: any) => (
              <option key={a.id} value={a.id}>{a.name} ({a.id.split('-')[0]})</option>
            ))}
          </select>
        )}
      </div>

      <div className="glass-panel table-container">
        {isLoading ? (
          <div style={{ padding: '2rem' }}><h3 style={{ color: 'var(--text-muted)' }}>Loading Memory...</h3></div>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Time</th>
                <th>Layer</th>
                <th>Fact</th>
                <th>Source</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {memories?.map((mem: any) => (
                <tr key={mem.id}>
                  <td style={{ color: 'var(--text-muted)' }}>
                    {formatDistanceToNow(new Date(mem.created_at), { addSuffix: true })}
                  </td>
                  <td>
                    <span className="badge info">{mem.layer}</span>
                  </td>
                  <td style={{ fontWeight: 500 }}>
                    {mem.fact}
                  </td>
                  <td style={{ color: 'var(--text-muted)', fontSize: '0.85rem' }}>
                    {mem.source} ({mem.source_type})
                  </td>
                  <td>
                    <span className={`badge ${mem.validation_status === 'validated' ? 'success' : 'warning'}`}>
                      {mem.validation_status}
                    </span>
                  </td>
                </tr>
              ))}
              {(!memories || memories.length === 0) && (
                <tr>
                  <td colSpan={5} style={{ textAlign: 'center', color: 'var(--text-muted)', padding: '32px' }}>
                    No memories found for this agent.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
