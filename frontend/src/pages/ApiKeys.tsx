import React, { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { apiRequest, fetchAgents } from '../api/client';

export default function ApiKeys() {
  const [name, setName] = useState('');
  const [agent, setAgent] = useState('');
  const [raw, setRaw] = useState<string | null>(null);
  const cache = useQueryClient();
  const { data: agents = [], isError: agentsError } = useQuery({ queryKey: ['agents'], queryFn: fetchAgents });
  const { data: keys = [], isError } = useQuery({ queryKey: ['apikeys'], queryFn: () => apiRequest('/keys') });
  const active = agents.filter((a: any) => a.status === 'active');
  const scopedAgent = active.find((a: any) => a.id === agent)?.id || active[0]?.id;
  const create = useMutation({ mutationFn: () => apiRequest('/keys', { method: 'POST', body: JSON.stringify({ name, agent_id: scopedAgent }) }),
    onSuccess: data => { setRaw(data.raw_key); setName(''); cache.invalidateQueries({ queryKey: ['apikeys'] }); } });
  const revoke = useMutation({ mutationFn: (id: string) => apiRequest(`/keys/${id}`, { method: 'DELETE' }),
    onSuccess: () => { setRaw(null); cache.invalidateQueries({ queryKey: ['apikeys'] }); } });
  return <div><h1 className="page-title">Agent API Keys</h1><p className="hint">Each key is limited to one active agent and cannot manage the dashboard or approve actions. Store keys privately. The server keeps a prefix and a hash.</p>
    <form className="glass-panel" style={{ display: 'grid', gap: 12, padding: 24 }} onSubmit={e => { e.preventDefault(); setRaw(null); create.mutate(); }}>
      <label htmlFor="key-name">Key name</label><input id="key-name" value={name} maxLength={80} required onChange={e => setName(e.target.value)} />
      <label htmlFor="key-agent">Registered agent</label><select id="key-agent" value={scopedAgent || ''} required onChange={e => setAgent(e.target.value)}>
        {active.map((a: any) => <option key={a.id} value={a.id}>{a.name}</option>)}
      </select><button className="action" disabled={!scopedAgent || create.isPending} type="submit">Generate scoped key</button>
    </form>
    {(agentsError || isError || create.isError || revoke.isError) && <p role="alert">{create.error?.message || revoke.error?.message || 'Unable to load agents or keys.'}</p>}
    {raw && <div role="status" className="glass-panel" style={{ padding: 24 }}><h2>Copy your key now</h2><code style={{ overflowWrap: 'anywhere' }}>{raw}</code><p><button onClick={() => setRaw(null)}>Dismiss key</button></p></div>}
    <div className="table-container"><table><thead><tr><th>Name</th><th>Agent ID</th><th>Prefix</th><th>Status</th><th>Action</th></tr></thead><tbody>
      {keys.map((k: any) => <tr key={k.id}><td>{k.name}</td><td><code>{k.agent_id}</code></td><td>{k.prefix}...</td><td>{k.is_active ? 'Active' : 'Revoked'}</td><td><button disabled={!k.is_active || revoke.isPending} onClick={() => revoke.mutate(k.id)}>Revoke {k.name}</button></td></tr>)}
    </tbody></table></div>
  </div>;
}
