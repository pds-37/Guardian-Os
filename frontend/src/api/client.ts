export const API_BASE_URL = '/v1';

export const getHeaders = () => ({
  'Content-Type': 'application/json',
  'Authorization': `Bearer ${sessionStorage.getItem('token') || ''}`,
});

export async function apiRequest(path: string, options: RequestInit = {}) {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options, headers: { ...getHeaders(), ...options.headers }, signal: AbortSignal.timeout(10000),
  });
  if (response.status === 401) {
    sessionStorage.clear();
    window.location.assign('/login');
    throw new Error('Session expired. Sign in again.');
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(typeof body.detail === 'string' ? body.detail : `Request rejected (${response.status})`);
  }
  return response.status === 204 ? null : response.json();
}

export const fetchMetrics = () => apiRequest('/metrics/dashboard');
export const fetchAgents = () => apiRequest('/agents/');
export const fetchGraphTopology = () => apiRequest('/graph/topology');
export const suspendAgent = (id: string) => apiRequest(`/agents/${id}/freeze`, { method: 'POST' });
export const resumeAgent = (id: string) => apiRequest(`/agents/${id}/resume?reason=operator_review`, { method: 'POST' });
export const revokeAgent = (id: string) => apiRequest(`/agents/${id}`, { method: 'DELETE' });
export const fetchApprovals = () => apiRequest('/approvals/');
export const fetchThreats = () => apiRequest('/threats/');
export const fetchAuditLogs = () => apiRequest('/audit/');
export const fetchMemory = (id: string) => apiRequest(`/memory/${id}`);
export const decideApproval = ({ id, decision }: { id: string, decision: 'approved' | 'rejected' }) =>
  apiRequest(`/approvals/${id}/${decision === 'approved' ? 'approve' : 'reject'}`, {
    method: 'POST', body: JSON.stringify({}),
  });
