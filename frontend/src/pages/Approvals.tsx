import React, { useState, useEffect } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { decideApproval, fetchApprovals } from '../api/client';
import { motion } from 'framer-motion';
import { CheckSquare, ChevronDown, Clock, ShieldAlert, Terminal, Globe } from 'lucide-react';

const containerVariants = {
  hidden: { opacity: 0, y: 20 },
  show: { opacity: 1, y: 0, transition: { duration: 0.4 } }
};

const CountdownTimer = ({ expiresAt }: { expiresAt: string }) => {
  const [timeLeft, setTimeLeft] = useState<string>('');
  const [isUrgent, setIsUrgent] = useState(false);

  useEffect(() => {
    const calculateTime = () => {
      const target = new Date(expiresAt).getTime();
      const now = new Date().getTime();
      const diff = target - now;

      if (diff <= 0) {
        setTimeLeft('Expired');
        setIsUrgent(true);
        return;
      }

      const minutes = Math.floor((diff % (1000 * 60 * 60)) / (1000 * 60));
      const seconds = Math.floor((diff % (1000 * 60)) / 1000);

      setTimeLeft(`${minutes}m ${seconds}s`);
      setIsUrgent(minutes < 1);
    };

    calculateTime();
    const interval = setInterval(calculateTime, 1000);
    return () => clearInterval(interval);
  }, [expiresAt]);

  const badgeClass = timeLeft === 'Expired' ? 'badge revoked' : (isUrgent ? 'badge suspended' : 'badge');

  return (
    <span className={badgeClass} style={{ display: 'flex', alignItems: 'center', gap: '4px', marginLeft: '16px' }}>
      <Clock size={14} />
      {timeLeft}
    </span>
  );
};

export default function Approvals() {
  const queryClient = useQueryClient();
  const { data: approvals = [], isLoading, isError } = useQuery({
    queryKey: ['approvals'], queryFn: fetchApprovals, refetchInterval: 3000,
  });
  const decideMutation = useMutation({
    mutationFn: decideApproval,
    onSuccess: () => { queryClient.invalidateQueries({ queryKey: ['approvals'] }); queryClient.invalidateQueries({ queryKey: ['audit'] }); },
  });
  if (isError) return <p role="alert">Unable to load approvals. Check your session and retry.</p>;

  if (isLoading) {
    return <div style={{ padding: '2rem' }}><h3 className="page-title">Loading Approvals...</h3></div>;
  }

  const pendingApprovals = approvals?.filter((a: any) => a.status === 'pending') || [];

  return (
    <motion.div variants={containerVariants} initial="hidden" animate="show" style={{ paddingBottom: '32px' }}>
      <div className="page-header" style={{ display: 'flex', alignItems: 'center', gap: '16px' }}>
        <h1 className="page-title">Action approvals</h1>
        {pendingApprovals.length > 0 && (
          <span className="badge revoked">{pendingApprovals.length} PENDING</span>
        )}
      </div>

      {decideMutation.isError && <p role="alert">{decideMutation.error.message}</p>}
      <p className="hint">Review the exact action before the timer expires. The requester must execute it separately.</p>
      {pendingApprovals.length === 0 ? (
        <div className="glass-panel" style={{ textAlign: 'center', padding: '64px 32px', display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
          <CheckSquare size={48} color="rgba(255,255,255,0.2)" style={{ marginBottom: 16 }} />
          <h2 style={{ fontSize: '1.5rem', color: 'var(--text-muted)' }}>Queue is empty</h2>
          <p style={{ color: 'var(--text-muted)' }}>No pending approvals.</p>
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
          {pendingApprovals.map((approval: any) => (
            <details key={approval.id} className="glass-panel" style={{ padding: '0', cursor: 'pointer' }}>
              <summary style={{ padding: '24px', display: 'flex', alignItems: 'center', borderBottom: '1px solid var(--border-subtle)', listStyle: 'none' }}>
                <div style={{ display: 'flex', alignItems: 'center', width: '100%', gap: '16px' }}>
                  <ShieldAlert color="var(--danger)" style={{ filter: 'drop-shadow(0 0 10px var(--danger-glow))' }} />
                  <span style={{ fontWeight: 700, flexGrow: 1, fontSize: '1.1rem' }}>
                    {approval.action_payload.operation.toUpperCase()} &middot; {approval.action_payload.target}
                  </span>
                  <CountdownTimer expiresAt={approval.expires_at} />
                  <ChevronDown size={20} style={{ marginLeft: '16px', color: 'var(--text-muted)' }} />
                </div>
              </summary>
              <div style={{ padding: '24px', display: 'flex', flexDirection: 'column', gap: '24px' }}>

                <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
                  <h3>Exact stored action</h3>
                  <p>Approve only this tool, operation, target and content. No client-supplied replacement will be accepted at execution.</p>
                  <pre style={{ padding: 16, background: '#101018', whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{JSON.stringify(approval.action_payload, null, 2)}</pre>
                  <p>Request ID &nbsp; <code>{approval.request_id}</code></p>
                  <p>Agent ID &nbsp; <code>{approval.agent_id}</code></p>
                </div>

                <div style={{ display: 'flex', gap: '16px', justifyContent: 'flex-end' }}>
                  <button
                    disabled={decideMutation.isPending}
                    onClick={() => decideMutation.mutate({ id: approval.id, decision: 'rejected' })}
                    style={{ background: 'transparent', color: 'var(--danger)', border: '1px solid var(--danger)', padding: '10px 24px', borderRadius: '8px', fontWeight: 600, cursor: 'pointer' }}
                  >
                    Reject Action
                  </button>
                  <button
                    disabled={decideMutation.isPending}
                    onClick={() => decideMutation.mutate({ id: approval.id, decision: 'approved' })}
                    style={{ background: 'var(--success)', color: '#000', border: 'none', padding: '10px 24px', borderRadius: '8px', fontWeight: 700, cursor: 'pointer', boxShadow: '0 0 15px var(--success-glow)' }}
                  >
                    Approve Action
                  </button>
                </div>

              </div>
            </details>
          ))}
        </div>
      )}
    </motion.div>
  );
}
