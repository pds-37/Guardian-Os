import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Shield } from 'lucide-react';

import { API_BASE_URL } from '../api/client';

export default function Login() {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const navigate = useNavigate();

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    sessionStorage.clear();

    try {
      const formData = new URLSearchParams();
      formData.append('username', email);
      formData.append('password', password);

      const response = await fetch(`${API_BASE_URL}/auth/login`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/x-www-form-urlencoded',
        },
        body: formData.toString()
      });

      if (!response.ok) {
        throw new Error(response.status === 429 ? 'Too many attempts. Try again in a minute.' : 'Unable to sign in. Check your email and password.');
      }

      const data = await response.json();
      sessionStorage.setItem('token', data.access_token);
      const profile = await fetch(`${API_BASE_URL}/auth/me`, { headers: { Authorization: `Bearer ${data.access_token}` } });
      if (!profile.ok || (await profile.json()).role !== 'admin') {
        sessionStorage.removeItem('token');
        throw new Error('This operator dashboard requires an administrator account.');
      }
      navigate('/'); // Redirect to chat/dashboard
    } catch (err: any) {
      sessionStorage.clear();
      setError(err.message);
    }
  };

  return (
    <div style={{ display: 'flex', height: '100vh', justifyContent: 'center', alignItems: 'center', background: 'var(--bg-main)' }}>
      <div className="glass-panel" style={{ padding: '40px', width: '100%', maxWidth: '400px', display: 'flex', flexDirection: 'column', gap: '24px' }}>
        <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '12px' }}>
          <Shield size={48} color="var(--primary)" />
          <h2 style={{ color: 'var(--text-main)', margin: 0 }}>Welcome Back</h2>
          <p style={{ color: 'var(--text-muted)', margin: 0 }}>Sign in to GuardianOS</p>
        </div>

        {error && <div role="alert" style={{ background: 'rgba(229, 83, 83, 0.1)', color: 'var(--danger)', padding: '12px', borderRadius: '8px', textAlign: 'center', fontSize: '0.9rem' }}>{error}</div>}

        <form onSubmit={handleLogin} style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
            <label htmlFor="auth-email" style={{ color: 'var(--text-muted)', fontSize: '0.85rem' }}>Email Address</label>
            <input
              id="auth-email" autoComplete="username" type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              style={{ background: 'var(--bg-main)', border: '1px solid var(--border-subtle)', color: 'var(--text-main)', padding: '10px 12px', borderRadius: '8px' }}
            />
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
            <label htmlFor="auth-password" style={{ color: 'var(--text-muted)', fontSize: '0.85rem' }}>Password</label>
            <input
              id="auth-password" autoComplete="current-password" type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              style={{ background: 'var(--bg-main)', border: '1px solid var(--border-subtle)', color: 'var(--text-main)', padding: '10px 12px', borderRadius: '8px' }}
            />
          </div>
          <button type="submit" style={{ background: 'var(--primary)', color: '#000', border: 'none', padding: '12px', borderRadius: '8px', fontWeight: 600, cursor: 'pointer', marginTop: '8px' }}>
            Sign In
          </button>
        </form>

        <div style={{ textAlign: 'center', fontSize: '0.9rem', color: 'var(--text-muted)' }}>
          Use the local administrator account.<br/><a href="/demo/" style={{color:"#adb7ff"}}>Try the guided demo without signing in</a>
        </div>
      </div>
    </div>
  );
}
