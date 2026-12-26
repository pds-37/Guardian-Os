import React from 'react';
import { Shield, Play, Pause, XCircle } from 'lucide-react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { fetchAgents, suspendAgent, resumeAgent, revokeAgent } from '../api/client';
import { motion } from 'framer-motion';

const containerVariants = {
  hidden: { opacity: 0, y: 20 },
  show: { opacity: 1, y: 0, transition: { duration: 0.4 } }
};

export default function Agents() {
  const queryClient = useQueryClient();

  const { data: agents, isLoading, isError } = useQuery({
    queryKey: ['agents'],
    queryFn: fetchAgents,
    refetchInterval: 5000
  });

  const suspendMutation = useMutation({
    mutationFn: suspendAgent,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['agents'] })
  });

  const resumeMutation = useMutation({
    mutationFn: resumeAgent,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['agents'] })
  });

  const revokeMutation = useMutation({
    mutationFn: revokeAgent,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['agents'] })
  });

  if (isLoading) {
    return <div style={{ padding: '2rem' }}><h3 className="page-title">Loading Agents...</h3></div>;
  }

  if (isError) return <h3 className="text-danger">Error loading agents.</h3>;

  const getStatusClass = (status: string) => {
    switch(status) {
      case 'active': return 'badge active';
      case 'suspended': return 'badge suspended';
      case 'revoked': return 'badge revoked';
      default: return 'badge';
    }
  };

  return (
    <motion.div variants={containerVariants} initial="hidden" animate="show" style={{ paddingBottom: '32px' }}>
      {[suspendMutation, resumeMutation, revokeMutation].map((mutation, index) =>
        mutation.isError && <p key={index} role="alert">{mutation.error.message}</p>)}
      <div className="page-header">
        <h1 className="page-title">Agent Registry</h1>
      </div>

      <div className="glass-panel" style={{ padding: 0 }}>
        <div style={{ padding: '24px 32px', display: 'flex', alignItems: 'center', gap: '12px', borderBottom: '1px solid var(--border-subtle)' }}>
          <Shield size={24} color="var(--primary)" style={{ filter: 'drop-shadow(0 0 10px var(--primary-glow))' }} />
          <h2 style={{ fontSize: '1.2rem', fontWeight: 700, margin: 0 }}>Managed Agents</h2>
        </div>

        <div className="table-container">
          <table>
            <thead>
              <tr>
                <th>Agent Name</th>
                <th>Registry URI</th>
                <th title="Metadata only. This value grants no permissions.">Trust label</th>
                <th>Status</th>
                <th style={{ textAlign: 'right' }}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {agents?.map((agent: any) => (
                <tr key={agent.id}>
                  <td style={{ fontWeight: 600 }}>{agent.name}</td>
                  <td style={{ fontFamily: '"Space Mono", monospace', color: 'var(--text-muted)' }}>{agent.spiffe_id}</td>
                  <td>
                    <div style={{ display: 'flex', gap: '6px' }}>
                      {[...Array(5)].map((_, i) => (
                        <div
                          key={i}
                          style={{
                            width: '10px',
                            height: '10px',
                            borderRadius: '50%',
                            background: i < agent.trust_level ? 'var(--primary)' : 'rgba(255,255,255,0.1)',
                            boxShadow: i < agent.trust_level ? '0 0 8px var(--primary-glow)' : 'none'
                          }}
                        />
                      ))}
                    </div>
                  </td>
                  <td>
                    <span className={getStatusClass(agent.status)}>
                      {agent.status}
                    </span>
                  </td>
                  <td style={{ textAlign: 'right' }}>
                    <div style={{ display: 'flex', gap: '8px', justifyContent: 'flex-end' }}>
                      {agent.status === 'active' ? (
                        <button
                          onClick={() => suspendMutation.mutate(agent.id)}
                          disabled={suspendMutation.isPending}
                          style={{ background: 'rgba(255, 179, 0, 0.15)', color: 'var(--warning)', border: '1px solid rgba(255, 179, 0, 0.4)', borderRadius: '8px', padding: '6px', cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'center' }}
                          title="Suspend"
                        >
                          <Pause size={18} />
                        </button>
                      ) : (
                        <button
                          onClick={() => resumeMutation.mutate(agent.id)}
                          disabled={resumeMutation.isPending || agent.status === 'revoked'}
                          style={{ background: 'rgba(0, 255, 136, 0.15)', color: 'var(--success)', border: '1px solid rgba(0, 255, 136, 0.4)', borderRadius: '8px', padding: '6px', cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'center' }}
                          title="Activate"
                        >
                          <Play size={18} />
                        </button>
                      )}
                      <button
                        onClick={() => revokeMutation.mutate(agent.id)}
                        disabled={revokeMutation.isPending || agent.status === 'revoked'}
                        style={{ background: 'rgba(255, 0, 85, 0.15)', color: 'var(--danger)', border: '1px solid rgba(255, 0, 85, 0.4)', borderRadius: '8px', padding: '6px', cursor: agent.status === 'revoked' ? 'not-allowed' : 'pointer', opacity: agent.status === 'revoked' ? 0.5 : 1, display: 'flex', alignItems: 'center', justifyContent: 'center' }}
                        title="Revoke"
                      >
                        <XCircle size={18} />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </motion.div>
  );
}
