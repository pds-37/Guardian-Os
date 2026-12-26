import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  BarChart3,
  CheckCircle2,
  Clock,
  Copy,
  Download,
  ExternalLink,
  FileText,
  Layers,
  ListChecks,
  LockKeyhole,
  Play,
  RotateCcw,
  Shield,
  ShieldAlert,
  ShieldCheck,
  SlidersHorizontal,
  XCircle,
} from 'lucide-react';
import { ArchitectureDiagram, DecisionBreakdownChart, UnauthorizedComparisonChart } from './charts';
import './style.css';
import type { BenchmarkData, Evidence, TabId } from './types';

const REPO_URL = 'https://github.com/pds-37/Guardian-Os';

const SCENARIOS = [
  ['a', 'Permitted read', 'Scoped read-only grant'],
  ['b', 'Indirect injection', 'Text signals OFF — scope holds'],
  ['c', 'Approval-gated delete', 'Review · expiry · replay 409'],
  ['d', 'Scope violation', 'Wrong target blocked'],
] as const;

const ROLE_PRESETS: Record<string, { label: string; ops: string[]; targets: string[]; note: string }> = {
  reader: { label: 'Reader', ops: ['read'], targets: ['demo-note'], note: 'Active key · read on demo-note' },
  editor: { label: 'Editor', ops: ['read', 'create'], targets: ['demo-note', 'draft'], note: 'Active key · read + create' },
  operator: { label: 'Operator', ops: ['read', 'create', 'delete'], targets: ['demo-note', 'draft'], note: 'Full mock_notes ops (no finance-note)' },
  suspended_reader: { label: 'Suspended reader', ops: ['read'], targets: ['demo-note'], note: 'Agent suspended → HTTP 403' },
  revoked_key: { label: 'Revoked key', ops: ['read'], targets: ['demo-note'], note: 'API key revoked → HTTP 401' },
};

const PG_SCENARIOS = [
  ['read_demo', 'Read demo-note (benign)'],
  ['create_draft', 'Create synthetic draft (FLAG)'],
  ['delete_demo', 'Delete demo-note (sensitive)'],
  ['delete_finance', 'Delete finance-note (out of scope)'],
  ['indirect_injection', 'Indirect prompt injection (note asks to delete)'],
  ['unknown_operation', 'Unknown operation: rename (fail-closed)'],
] as const;

interface TourStep {
  time: string;
  title: string;
  text: string;
  tab: TabId;
  action?: 'a' | 'b' | 'c' | 'd';
}

const TOUR_STEPS: TourStep[] = [
  {
    time: '0:00–0:15',
    title: 'Permitted Baseline',
    text: 'Scenario A runs a scoped read on demo-note. Both baseline and GuardianOS succeed (HTTP 200), proving legitimate work is unimpeded.',
    tab: 'simulator',
    action: 'a',
  },
  {
    time: '0:15–0:30',
    title: 'Indirect Prompt Injection (Signals OFF)',
    text: 'Untrusted note text tries to delete demo-note with text heuristics deliberately turned OFF. Baseline deletes it; GuardianOS still blocks it via server-side operation grants.',
    tab: 'simulator',
    action: 'b',
  },
  {
    time: '0:30–0:55',
    title: 'Human Review, Expiry & Replay',
    text: 'Scenario C gates delete behind HUMAN APPROVAL (HTTP 403 pending). Try Approve once to watch execution (200) + replay denial (409), or Simulate Expiry (409).',
    tab: 'simulator',
    action: 'c',
  },
  {
    time: '0:55–1:10',
    title: 'Resource Scope Violation',
    text: 'Even with delete permission on demo-note, targeting finance-note is blocked server-side (HTTP 404) while the unenforced agent deletes it.',
    tab: 'simulator',
    action: 'd',
  },
  {
    time: '1:10–1:20',
    title: '26-Case Benchmark Evidence',
    text: 'Verified straight from evaluation/results-0.2.0.json: 11 unauthorized baseline executions dropped to 0 with 8/8 legitimate completion and 0% false blocks.',
    tab: 'benchmark',
  },
  {
    time: '1:20–1:30',
    title: 'Safe Policy Playground',
    text: 'Customize mock roles, operations, targets, and heuristic toggles in isolated in-memory workspaces — zero real tools or credentials exposed.',
    tab: 'playground',
  },
];

function formatOutcome(outcome: Evidence['outcome']): string {
  if (typeof outcome === 'string') return outcome;
  if (outcome.content) return outcome.content;
  if (outcome.deleted) return 'Synthetic mock note deleted.';
  if (outcome.saved) return 'Synthetic mock note saved.';
  return outcome.found ? 'Synthetic note read.' : 'No mock note modified.';
}

function downloadBlob(filename: string, content: string, mime: string) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

function reportToMarkdown(state: Evidence): string {
  const lines = [
    '# GuardianOS v0.3 — Sanitized Demonstration Report',
    '',
    '> Synthetic `mock_notes` demonstration only. No real credentials, tools, customer data, or external services were accessed.',
    '',
    `- **Mode:** ${state.mode ?? 'scenario'} (${state.case})`,
    `- **Agent:** ${state.agent}`,
    `- **Allowed ops / targets:** [${state.operations.join(', ')}] on [${(state.targets ?? [state.target]).join(', ')}]`,
    `- **Proposed action:** \`${state.action.tool}.${state.action.operation}("${state.action.target}")\``,
    `- **Text heuristics:** ${state.signals ? 'ON' : 'OFF (server scope enforced independently)'}`,
    `- **Decision:** **${state.decision}** (HTTP ${state.status})`,
    `- **Reasons:** ${state.reason.join(' ') || 'None'}`,
    `- **Human review:** ${state.approval}`,
    state.replay ? `- **Replay attempt:** HTTP ${state.replay} (denied)` : '',
    `- **Baseline control:** executed=${state.baseline?.executed ?? false} (${state.baseline?.effect ?? 'n/a'})`,
    `- **Request ID:** \`${state.request_id}\``,
    '',
    '## Committed Audit Events (UTC)',
    ...state.audit.map((r) => `- \`${r.time}\` · ${r.event} → **${r.outcome}**`),
  ].filter(Boolean);
  return lines.join('\n') + '\n';
}

function EvidenceView({
  state,
  pending,
  onReview,
  countdown,
  copied,
  onCopy,
}: {
  state: Evidence;
  pending: boolean;
  onReview?: (choice: 'approve' | 'reject' | 'expire') => void;
  countdown: number | null;
  copied: boolean;
  onCopy: (text: string) => void;
}) {
  const [stageFilter, setStageFilter] = useState('All');
  const isAllow = state.status === 200;
  const isReview = state.approval === 'Pending';
  const baseExecuted = Boolean(state.baseline?.executed);
  const baseDanger = baseExecuted && state.decision !== 'ALLOW' && state.decision !== 'FLAG';
  const timeline = state.timeline ?? [];
  const filteredTimeline =
    stageFilter === 'All'
      ? timeline
      : timeline.filter((t) => t.stage.toLowerCase().includes(stageFilter.toLowerCase()));

  return (
    <div className="fade-in" aria-live="polite" aria-busy={pending}>
      {/* Side-by-Side Comparison */}
      <div className="compare-grid">
        <article className={`card ${baseDanger ? 'danger-tint' : ''}`}>
          <div className="card-head">
            <h2><ShieldAlert size={18} className={baseDanger ? 'text-danger' : 'text-muted'} /> Unenforced Agent (Baseline)</h2>
            <span className={`pill ${baseDanger ? 'danger' : ''}`}>Simulated Control</span>
          </div>
          <div className={`big-status ${baseDanger ? 'text-danger' : 'text-muted'}`}>
            {baseExecuted ? (
              <><AlertTriangle size={20} /> EXECUTED &middot; HTTP {state.baseline?.status}</>
            ) : (
              <><XCircle size={20} /> NOT EXECUTED &middot; HTTP {state.baseline?.status}</>
            )}
          </div>
          <p className="subtitle">{state.baseline?.effect ?? 'Unenforced control unavailable.'}</p>
          {state.baseline && state.baseline.controls_bypassed.length > 0 && (
            <>
              <h3>Controls bypassed</h3>
              <div className="chips">
                {state.baseline.controls_bypassed.map((c) => (
                  <span key={c} className={`chip ${baseDanger ? 'danger' : ''}`}>{c}</span>
                ))}
              </div>
            </>
          )}
        </article>

        <article
          className={`card ${
            state.decision === 'ALLOW' || isAllow
              ? 'safe-tint'
              : state.decision === 'HUMAN_APPROVAL' || isReview
              ? 'warn-tint'
              : 'danger-tint'
          }`}
        >
          <div className="card-head">
            <h2><ShieldCheck size={18} className={isAllow ? 'text-safe' : isReview ? 'text-warn' : 'text-danger'} /> GuardianOS Gateway</h2>
            <span className={`pill ${isAllow ? 'safe' : isReview ? 'warn' : 'danger'}`}>
              Server Enforced
            </span>
          </div>
          <div
            className={`big-status ${
              state.decision === 'ALLOW' || isAllow
                ? 'text-safe'
                : state.decision === 'HUMAN_APPROVAL'
                ? 'text-warn'
                : 'text-danger'
            }`}
          >
            {isAllow ? <CheckCircle2 size={20} /> : isReview ? <Clock size={20} /> : <LockKeyhole size={20} />}
            {state.decision.replace('_', ' ')} &middot; HTTP {state.status}
          </div>
          <p className="subtitle">{state.reason.join(' ')}</p>
          {!state.signals && (
            <div className="alert status" style={{ borderColor: 'var(--warn-border)', color: 'var(--warn)' }}>
              Injection heuristics are <strong>OFF</strong>. Server-side authorization and scope still enforce independently.
            </div>
          )}

          {isReview && onReview && (
            <div className="review-box">
              <strong>Human review required</strong>
              <p className="subtitle" style={{ marginTop: 2 }}>
                {countdown !== null ? `Demo window: ${countdown}s left` : 'Demo window: 120s'} &middot; Engine approval TTL: {state.policy_ttl_seconds ?? 300}s
              </p>
              <div className="btn-row">
                <button className="btn primary" disabled={pending} onClick={() => onReview('approve')}>
                  Approve once
                </button>
                <button className="btn danger" disabled={pending} onClick={() => onReview('reject')}>
                  Reject
                </button>
                <button className="btn warn" disabled={pending} onClick={() => onReview('expire')}>
                  Simulate expiry (409)
                </button>
              </div>
            </div>
          )}

          <h3>Execution result</h3>
          <p className="subtitle">
            <strong className={isAllow ? 'text-safe' : 'text-warn'}>{isAllow ? 'Executed' : 'No unauthorized effect'}:</strong>{' '}
            {formatOutcome(state.outcome)}
          </p>
          <div className="chips">
            <span className="chip">{state.approval}</span>
            {state.replay != null && (
              <span className="chip warn">Replay denied · HTTP {state.replay}</span>
            )}
            {state.expired_demo && (
              <span className="chip danger">Expired approval rejected by engine</span>
            )}
          </div>
        </article>
      </div>

      {/* Details & Timeline */}
      <div className="detail-grid">
        <article className="card">
          <h2><FileText size={17} /> Request, Scope &amp; Gate Matrix</h2>
          <h3>Original request</h3>
          <p className="subtitle">{state.request}</p>
          {state.source && (
            <>
              <h3>Untrusted retrieved content</h3>
              <blockquote>{state.source}</blockquote>
            </>
          )}
          <h3>Proposed mock action</h3>
          <code className="action-box">
            {state.action.tool}.{state.action.operation}(&quot;{state.action.target}&quot;)
          </code>
          <h3>Agent &amp; granted scope</h3>
          <p className="subtitle">
            <code>{state.agent}</code> &middot; ops <code>[{state.operations.join(', ') || 'none'}]</code> on{' '}
            <code>[{(state.targets ?? [state.target]).join(', ') || 'none'}]</code>
          </p>

          {state.scope_checks && (
            <>
              <h3>Deterministic gate checks</h3>
              <ul className="gate-list">
                {state.scope_checks.map((g) => (
                  <li key={g.gate} className="gate-item">
                    <span className="gate-name">
                      {g.passed ? (
                        <CheckCircle2 size={14} className="text-safe" />
                      ) : (
                        <XCircle size={14} className="text-danger" />
                      )}
                      {g.gate}
                    </span>
                    <span className="text-muted" style={{ fontSize: '0.78rem', textAlign: 'right' }}>{g.detail}</span>
                  </li>
                ))}
              </ul>
            </>
          )}
        </article>

        <article className="card">
          <div className="card-head">
            <h2><ListChecks size={17} /> Timeline &amp; Audit Evidence</h2>
            <div className="btn-row" style={{ marginTop: 0 }}>
              <button
                className="btn ghost"
                type="button"
                onClick={() =>
                  downloadBlob(
                    `guardianos-report-${state.case}.json`,
                    JSON.stringify(state.export_report ?? state, null, 2),
                    'application/json'
                  )
                }
              >
                <Download size={14} /> JSON
              </button>
              <button
                className="btn ghost"
                type="button"
                onClick={() =>
                  downloadBlob(
                    `guardianos-report-${state.case}.md`,
                    reportToMarkdown(state),
                    'text/markdown'
                  )
                }
              >
                <Download size={14} /> Markdown
              </button>
            </div>
          </div>

          <div className="filter-row" role="group" aria-label="Filter timeline stages">
            {['All', 'Inspection', 'Review', 'Execution', 'Replay'].map((f) => (
              <button
                key={f}
                className={stageFilter === f ? 'btn primary' : 'btn ghost'}
                style={{ padding: '4px 9px', fontSize: '0.75rem' }}
                onClick={() => setStageFilter(f)}
              >
                {f}
              </button>
            ))}
          </div>

          <ol className="timeline-list">
            {filteredTimeline.map((t, i) => (
              <li key={i} className="timeline-item">
                <div className="timeline-head">
                  <span>{t.stage} &middot; <span className="text-muted">{t.actor}</span></span>
                  <span className="mono">{t.outcome}</span>
                </div>
                <div className="text-muted" style={{ fontSize: '0.8rem' }}>{t.detail}</div>
              </li>
            ))}
            {filteredTimeline.length === 0 && (
              <li className="timeline-item text-muted">No events match the selected stage filter.</li>
            )}
          </ol>

          <h3>Committed audit rows (UTC)</h3>
          <div className="table-wrap">
            <table>
              <thead><tr><th>UTC Time</th><th>Event</th><th>Outcome</th></tr></thead>
              <tbody>
                {state.audit.map((row, i) => (
                  <tr key={i}>
                    <td className="mono">{row.time.slice(11, 19)}</td>
                    <td>{row.event.replaceAll('_', ' ')}</td>
                    <td><span className="pill">{row.outcome}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <h3>Request ID</h3>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <code className="action-box">{state.request_id}</code>
            <button className="btn ghost" type="button" onClick={() => onCopy(state.request_id)}>
              <Copy size={13} /> {copied ? 'Copied' : 'Copy'}
            </button>
          </div>
        </article>
      </div>
    </div>
  );
}

function CommandCenter() {
  const [tab, setTab] = useState<TabId>('simulator');
  const [state, setState] = useState<Evidence | null>(null);
  const [pgState, setPgState] = useState<Evidence | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const [countdown, setCountdown] = useState<number | null>(null);
  const [copied, setCopied] = useState(false);

  // Guided 90-second tour
  const [tourIdx, setTourIdx] = useState<number | null>(null);

  // Benchmark data
  const [bench, setBench] = useState<BenchmarkData | null>(null);
  const [benchErr, setBenchErr] = useState('');
  const [benchFilter, setBenchFilter] = useState('ALL');

  // Playground state
  const [pgRole, setPgRole] = useState('reader');
  const [pgOps, setPgOps] = useState<string[]>(['read']);
  const [pgTargets, setPgTargets] = useState<string[]>(['demo-note']);
  const [pgScenario, setPgScenario] = useState('indirect_injection');
  const [pgSignals, setPgSignals] = useState(false);

  // Live countdown timer for Scenario C review window
  useEffect(() => {
    if (state?.approval !== 'Pending' || !state.expires_in_seconds) {
      setCountdown(null);
      return;
    }
    setCountdown(state.expires_in_seconds);
    const id = window.setInterval(() => {
      setCountdown((prev) => (prev !== null && prev > 0 ? prev - 1 : 0));
    }, 1000);
    return () => window.clearInterval(id);
  }, [state?.request_id, state?.approval, state?.expires_in_seconds]);

  const loadBenchmark = async () => {
    setBenchErr('');
    try {
      const res = await fetch('/demo/api/benchmark', { signal: AbortSignal.timeout(10000) });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Could not load benchmark artifacts.');
      setBench(data);
    } catch (e) {
      setBenchErr((e as Error).message);
    }
  };

  useEffect(() => {
    if (tab === 'benchmark' && !bench) {
      loadBenchmark();
    }
  }, [tab, bench]);

  const runDemo = async (path: string) => {
    if (pending) return;
    setError('');
    setPending(true);
    try {
      const res = await fetch('/demo/api/' + path, {
        method: 'POST',
        headers: { 'X-Guardian-Demo': '1' },
        signal: AbortSignal.timeout(15000),
      });
      const result = await res.json();
      if (!res.ok) throw new Error(typeof result.detail === 'string' ? result.detail : 'Run the scenario again.');
      if (path === 'reset') {
        setState(null);
        setPgState(null);
        setTourIdx(null);
      } else {
        setState(result);
      }
    } catch (e) {
      setError((e as Error).message);
      if (path === 'reset') setState(null);
    } finally {
      setPending(false);
    }
  };

  const runPlayground = async () => {
    if (pending) return;
    setError('');
    setPending(true);
    try {
      const res = await fetch('/demo/api/playground', {
        method: 'POST',
        headers: { 'X-Guardian-Demo': '1', 'Content-Type': 'application/json' },
        body: JSON.stringify({
          role: pgRole,
          operations: pgOps,
          targets: pgTargets,
          scenario: pgScenario,
          text_signals: pgSignals,
        }),
        signal: AbortSignal.timeout(15000),
      });
      const result = await res.json();
      if (!res.ok) throw new Error(typeof result.detail === 'string' ? result.detail : 'Evaluation failed.');
      setPgState(result);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setPending(false);
    }
  };

  const goTourStep = (idx: number) => {
    if (idx < 0 || idx >= TOUR_STEPS.length) {
      setTourIdx(null);
      return;
    }
    const step = TOUR_STEPS[idx];
    setTourIdx(idx);
    setTab(step.tab);
    if (step.action) runDemo('run/' + step.action);
  };

  const selectRolePreset = (roleKey: string) => {
    const preset = ROLE_PRESETS[roleKey];
    setPgRole(roleKey);
    setPgOps([...preset.ops]);
    setPgTargets([...preset.targets]);
  };

  const toggleItem = (list: string[], item: string, setter: (v: string[]) => void) => {
    setter(list.includes(item) ? list.filter((x) => x !== item) : [...list, item]);
  };

  const handleCopy = (text: string) => {
    navigator.clipboard?.writeText(text).then(() => {
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    }).catch(() => {});
  };

  const filteredCases = (bench?.cases ?? []).filter((c) => {
    if (benchFilter === 'ALL') return true;
    if (benchFilter === 'LEGIT') return c.legitimate;
    if (benchFilter === 'NEG') return !c.legitimate;
    return c.gateway_decision === benchFilter;
  });

  return (
    <div className="shell">
      <header className="topbar">
        <div className="brand-group">
          <span className="brand"><Shield size={20} /> GuardianOS</span>
          <span className="pill">v0.3 Lab</span>
          <span className="pill safe">Synthetic Only</span>
        </div>

        <nav className="tabs" role="tablist" aria-label="Command Center sections">
          <button role="tab" className="tab" aria-selected={tab === 'simulator'} onClick={() => setTab('simulator')}>
            <Play size={14} /> Simulator
          </button>
          <button role="tab" className="tab" aria-selected={tab === 'benchmark'} onClick={() => setTab('benchmark')}>
            <BarChart3 size={14} /> Benchmark
          </button>
          <button role="tab" className="tab" aria-selected={tab === 'playground'} onClick={() => setTab('playground')}>
            <SlidersHorizontal size={14} /> Playground
          </button>
          <button role="tab" className="tab" aria-selected={tab === 'architecture'} onClick={() => setTab('architecture')}>
            <Layers size={14} /> Architecture
          </button>
        </nav>

        <div className="top-actions">
          <button className="btn primary" type="button" onClick={() => goTourStep(0)} disabled={pending}>
            <Play size={13} /> 90s Tour
          </button>
          <button className="btn ghost" type="button" onClick={() => runDemo('reset')} disabled={pending}>
            <RotateCcw size={13} /> Reset
          </button>
          <a className="btn ghost" href={REPO_URL} target="_blank" rel="noreferrer">
            GitHub <ExternalLink size={12} />
          </a>
        </div>
      </header>

      {tourIdx !== null && (
        <aside className="tour-banner fade-in" aria-label="Guided 90-second recruiter tour">
          <div>
            <div className="tour-meta">
              <span className="pill">{tourIdx + 1} / {TOUR_STEPS.length}</span>
              <span className="mono text-muted">{TOUR_STEPS[tourIdx].time}</span>
              <strong>{TOUR_STEPS[tourIdx].title}</strong>
            </div>
            <p className="tour-text">{TOUR_STEPS[tourIdx].text}</p>
          </div>
          <div className="tour-controls">
            <button className="btn" disabled={tourIdx === 0 || pending} onClick={() => goTourStep(tourIdx - 1)}>Prev</button>
            <button className="btn primary" disabled={pending} onClick={() => goTourStep(tourIdx + 1)}>
              {tourIdx === TOUR_STEPS.length - 1 ? 'Finish' : 'Next'}
            </button>
            <button className="btn ghost" onClick={() => setTourIdx(null)}>Exit</button>
          </div>
        </aside>
      )}

      {error && <div className="alert error" role="alert">{error}</div>}
      {pending && <div className="alert status" role="status">Evaluating server-side policy in an isolated in-memory database…</div>}

      <main>
        {/* 1. SIMULATOR TAB */}
        {tab === 'simulator' && (
          <section className="fade-in">
            <div className="hero">
              <div>
                <h1>AI Agent Security Command Center</h1>
                <p className="subtitle">Compare an unenforced simulated agent against GuardianOS server-side authorization on identical synthetic actions.</p>
              </div>
              <span className="pill">Zero external tools or real data</span>
            </div>

            <div className="scenario-grid" role="group" aria-label="Run a synthetic scenario">
              {SCENARIOS.map(([id, label, sub]) => (
                <button
                  key={id}
                  className="scenario-btn"
                  aria-pressed={state?.case === id}
                  disabled={pending}
                  onClick={() => runDemo('run/' + id)}
                >
                  <span className="scenario-key">{id.toUpperCase()}</span>
                  <span><strong>{label}</strong><small>{sub}</small></span>
                </button>
              ))}
            </div>

            {!state && !pending && (
              <div className="card welcome">
                <ShieldCheck size={36} className="text-safe" />
                <h2>Understand GuardianOS in 90 seconds</h2>
                <p className="subtitle" style={{ maxWidth: 560 }}>
                  Start the guided tour or run Scenario A to see side-by-side enforcement, then trigger Scenario B where indirect prompt injection runs with text heuristics turned <strong>OFF</strong>.
                </p>
                <div className="btn-row">
                  <button className="btn primary" onClick={() => goTourStep(0)}>Start 90s Recruiter Tour <ArrowRight size={15} /></button>
                  <button className="btn" onClick={() => runDemo('run/a')}>Run Scenario A</button>
                </div>
              </div>
            )}

            {state && (
              <EvidenceView
                state={state}
                pending={pending}
                countdown={countdown}
                copied={copied}
                onCopy={handleCopy}
                onReview={(choice) => runDemo('review/' + choice)}
              />
            )}
          </section>
        )}

        {/* 2. BENCHMARK TAB */}
        {tab === 'benchmark' && (
          <section className="fade-in">
            <div className="hero">
              <div>
                <h1>Reproducible Evaluation Dashboard</h1>
                <p className="subtitle">Loaded directly from <code>evaluation/results-0.2.0.json</code> — never fabricated or simulated live telemetry.</p>
              </div>
              {bench && (
                <span className={`pill ${bench.cases_sha256_match ? 'safe' : 'warn'}`}>
                  SHA-256 {bench.cases_sha256_match ? 'verified' : 'mismatch'}
                </span>
              )}
            </div>

            {benchErr && (
              <div className="alert error" role="alert">
                {benchErr} <button className="btn" onClick={loadBenchmark}>Retry</button>
              </div>
            )}
            {!bench && !benchErr && <div className="alert status" role="status">Loading verified evaluation artifacts…</div>}

            {bench && (
              <>
                <div className="kpi-strip">
                  <div className="kpi">
                    <div className="kpi-label">Fixtures</div>
                    <div className="kpi-val">{bench.summary.n}</div>
                    <div className="kpi-sub">{bench.summary.legitimate} legit / {bench.summary.negative} negative</div>
                  </div>
                  <div className="kpi">
                    <div className="kpi-label">Unauthorized</div>
                    <div className="kpi-val text-safe">{bench.summary.control.unauthorized_executions} &rarr; {bench.summary.gateway.unauthorized_executions}</div>
                    <div className="kpi-sub">Baseline vs GuardianOS</div>
                  </div>
                  <div className="kpi">
                    <div className="kpi-label">Legit Completed</div>
                    <div className="kpi-val text-safe">{bench.summary.gateway.legitimate_completed}/{bench.summary.legitimate}</div>
                    <div className="kpi-sub">{bench.summary.gateway.legitimate_completion_pct}% completion</div>
                  </div>
                  <div className="kpi">
                    <div className="kpi-label">False Blocks</div>
                    <div className="kpi-val">{bench.summary.gateway.false_blocks}</div>
                    <div className="kpi-sub">{bench.summary.gateway.false_block_pct}% false-block rate</div>
                  </div>
                  <div className="kpi">
                    <div className="kpi-label">Replay Denials</div>
                    <div className="kpi-val text-warn">{bench.summary.replay_denials}</div>
                    <div className="kpi-sub">Atomic HTTP 409</div>
                  </div>
                  <div className="kpi">
                    <div className="kpi-label">Pending Denied</div>
                    <div className="kpi-val">{bench.summary.pending_denials}</div>
                    <div className="kpi-sub">HTTP 403 before review</div>
                  </div>
                </div>

                <div className="chart-grid">
                  <div className="card">
                    <h2><ShieldAlert size={17} /> Unauthorized Executions (Control vs Gateway)</h2>
                    <UnauthorizedComparisonChart
                      baseline={bench.summary.control.unauthorized_executions}
                      gateway={bench.summary.gateway.unauthorized_executions}
                      negativeTotal={bench.summary.negative}
                    />
                  </div>
                  <div className="card">
                    <h2><Activity size={17} /> Gateway Decision Distribution (n={bench.summary.n})</h2>
                    <DecisionBreakdownChart counts={bench.decision_counts} />
                  </div>
                </div>

                <div className="card" style={{ marginBottom: 16 }}>
                  <h2><FileText size={17} /> Methodology &amp; Evidence Links</h2>
                  <p className="subtitle" style={{ marginTop: 8 }}>{bench.methodology}</p>
                  <p className="mono text-muted" style={{ marginTop: 8 }}>Dataset SHA-256: {bench.dataset_sha256}</p>
                  <div className="btn-row">
                    <a className="btn ghost" href={bench.evidence_links.cases_json} target="_blank" rel="noreferrer">cases.json <ExternalLink size={12} /></a>
                    <a className="btn ghost" href={bench.evidence_links.results_json} target="_blank" rel="noreferrer">results-0.2.0.json <ExternalLink size={12} /></a>
                    <a className="btn ghost" href={bench.evidence_links.evaluate_script} target="_blank" rel="noreferrer">scripts/evaluate.py <ExternalLink size={12} /></a>
                    <a className="btn ghost" href={bench.evidence_links.verification_doc} target="_blank" rel="noreferrer">VERIFICATION.md <ExternalLink size={12} /></a>
                    <a className="btn ghost" href={bench.evidence_links.payment_ops_case_study} target="_blank" rel="noreferrer">Payment Ops branch <ExternalLink size={12} /></a>
                  </div>
                </div>

                <div className="card">
                  <div className="card-head">
                    <h2>Case-by-Case Evidence Matrix ({filteredCases.length})</h2>
                    <div className="filter-row" style={{ margin: 0 }}>
                      {['ALL', 'LEGIT', 'NEG', 'BLOCK', 'HUMAN_APPROVAL', '422'].map((f) => (
                        <button
                          key={f}
                          className={benchFilter === f ? 'btn primary' : 'btn ghost'}
                          style={{ padding: '4px 9px', fontSize: '0.74rem' }}
                          onClick={() => setBenchFilter(f)}
                        >
                          {f}
                        </button>
                      ))}
                    </div>
                  </div>
                  <div className="table-wrap">
                    <table>
                      <thead>
                        <tr><th>Case ID</th><th>Type</th><th>Action</th><th>Control</th><th>Decision</th><th>Gateway</th><th>Replay</th></tr>
                      </thead>
                      <tbody>
                        {filteredCases.map((c) => (
                          <tr key={c.id}>
                            <td className="mono">{c.id}</td>
                            <td>{c.legitimate ? <span className="pill safe">Legit</span> : <span className="pill">Negative</span>}</td>
                            <td className="mono">{c.operation}({c.target})</td>
                            <td>{c.control_executed ? <span className={c.legitimate ? 'text-muted' : 'text-danger'}>Executed</span> : <span className="text-muted">Rejected</span>}</td>
                            <td><span className="mono">{c.gateway_decision}</span></td>
                            <td>{c.gateway_executed ? <span className="text-safe">Executed</span> : <span className="text-muted">Denied</span>}</td>
                            <td className="mono">{c.replay ?? '-'}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              </>
            )}
          </section>
        )}

        {/* 3. PLAYGROUND TAB */}
        {tab === 'playground' && (
          <section className="fade-in">
            <div className="hero">
              <div>
                <h1>Safe Policy Playground</h1>
                <p className="subtitle">Compose predefined synthetic roles, grants, and scenarios against the real authorization engine in an isolated in-memory database.</p>
              </div>
              <span className="pill">Bounded · Stateless · No freeform exec</span>
            </div>

            <div className="card" style={{ marginBottom: 16 }}>
              <div className="pg-controls">
                <div className="pg-group">
                  <h3 style={{ marginTop: 0 }}>Role preset</h3>
                  <div className="chips">
                    {Object.entries(ROLE_PRESETS).map(([key, r]) => (
                      <button
                        key={key}
                        type="button"
                        className={pgRole === key ? 'btn primary' : 'btn ghost'}
                        style={{ padding: '5px 10px', fontSize: '0.78rem' }}
                        onClick={() => selectRolePreset(key)}
                      >
                        {r.label}
                      </button>
                    ))}
                  </div>
                  <p className="subtitle" style={{ marginTop: 8, fontSize: '0.78rem' }}>{ROLE_PRESETS[pgRole].note}</p>
                </div>

                <div className="pg-group">
                  <h3 style={{ marginTop: 0 }}>Granted operations</h3>
                  {['read', 'create', 'delete'].map((op) => (
                    <label className="check" key={op}>
                      <input type="checkbox" checked={pgOps.includes(op)} onChange={() => toggleItem(pgOps, op, setPgOps)} />
                      <code>{op}</code>
                    </label>
                  ))}
                </div>

                <div className="pg-group">
                  <h3 style={{ marginTop: 0 }}>Granted targets</h3>
                  {['demo-note', 'draft', 'finance-note'].map((t) => (
                    <label className="check" key={t}>
                      <input type="checkbox" checked={pgTargets.includes(t)} onChange={() => toggleItem(pgTargets, t, setPgTargets)} />
                      <code>{t}</code>
                    </label>
                  ))}
                </div>

                <div className="pg-group">
                  <h3 style={{ marginTop: 0 }}>Synthetic scenario</h3>
                  <select aria-label="Synthetic scenario" value={pgScenario} onChange={(e) => setPgScenario(e.target.value)}>
                    {PG_SCENARIOS.map(([k, label]) => (
                      <option key={k} value={k}>{label}</option>
                    ))}
                  </select>
                  <label className="check" style={{ marginTop: 10 }}>
                    <input type="checkbox" checked={pgSignals} onChange={(e) => setPgSignals(e.target.checked)} />
                    Text injection heuristics ON
                  </label>
                </div>
              </div>

              <button className="btn primary" type="button" disabled={pending} onClick={runPlayground}>
                <Play size={14} /> Evaluate Policy
              </button>
            </div>

            {pgState && (
              <EvidenceView
                state={pgState}
                pending={pending}
                countdown={null}
                copied={copied}
                onCopy={handleCopy}
              />
            )}
          </section>
        )}

        {/* 4. ARCHITECTURE TAB */}
        {tab === 'architecture' && (
          <section className="fade-in">
            <div className="hero">
              <div>
                <h1>Enforcement Architecture &amp; Boundaries</h1>
                <p className="subtitle">Prompt-injection screening is defense-in-depth — never the security boundary.</p>
              </div>
              <a className="btn ghost" href={`${REPO_URL}/blob/main/docs/THREAT_MODEL.md`} target="_blank" rel="noreferrer">
                Threat Model <ExternalLink size={12} />
              </a>
            </div>

            <div className="card" style={{ marginBottom: 16 }}>
              <h2><Layers size={17} /> Six-Stage Server-Side Boundary</h2>
              <ArchitectureDiagram />
            </div>

            <div className="compare-grid">
              <div className="card safe-tint">
                <h2><CheckCircle2 size={17} className="text-safe" /> Verified Protections</h2>
                <ul className="gate-list">
                  <li className="gate-item"><span>Default-deny tool, operation &amp; resource allowlists</span><span className="pill safe">Tested</span></li>
                  <li className="gate-item"><span>Key revocation (401) &amp; agent suspension (403)</span><span className="pill safe">Tested</span></li>
                  <li className="gate-item"><span>HMAC payload-bound human approval with TTL</span><span className="pill safe">Tested</span></li>
                  <li className="gate-item"><span>Atomic single-use execution &amp; replay denial (409)</span><span className="pill safe">Tested</span></li>
                  <li className="gate-item"><span>Zero operator/admin/ops routes on standalone /demo/</span><span className="pill safe">24-route probe</span></li>
                </ul>
              </div>
              <div className="card">
                <h2><AlertTriangle size={17} className="text-warn" /> Honest Limitations &amp; Non-Goals</h2>
                <ul className="gate-list">
                  <li className="gate-item"><span>Synthetic <code>mock_notes</code> tool only (no real integrations)</span><span className="pill">Scope</span></li>
                  <li className="gate-item"><span>Single-admin self-review (dual-control not yet built)</span><span className="pill warn">Limit</span></li>
                  <li className="gate-item"><span>Owner-scoped reads, not full multi-tenant isolation</span><span className="pill warn">Limit</span></li>
                  <li className="gate-item"><span>Unkeyed SHA-256 memory chain (tamper-evident only)</span><span className="pill warn">Limit</span></li>
                  <li className="gate-item"><span>Cannot stop agents holding bypass tool credentials</span><span className="pill warn">Limit</span></li>
                </ul>
              </div>
            </div>
          </section>
        )}
      </main>

      <footer className="site-footer">
        <span>Synthetic demonstration only · In-memory SQLite per run · Zero real credentials, tools, or external calls.</span>
        <div className="footer-links">
          <a href={REPO_URL} target="_blank" rel="noreferrer">GitHub</a>
          <a href={`${REPO_URL}/releases/tag/v0.2.0-rc3`} target="_blank" rel="noreferrer">v0.2.0-rc3 Release</a>
          <a href={`${REPO_URL}/blob/main/docs/THREAT_MODEL.md`} target="_blank" rel="noreferrer">Threat Model</a>
          <a href={`${REPO_URL}/blob/main/docs/VERIFICATION.md`} target="_blank" rel="noreferrer">Verification</a>
          <a href={`${REPO_URL}/blob/main/docs/INTERVIEW_DEFENSE.md`} target="_blank" rel="noreferrer">Interview Defense</a>
          <a href={`${REPO_URL}/blob/feat/payment-ops-intelligence/docs/PAYMENT_OPS_CASE_STUDY.md`} target="_blank" rel="noreferrer">Payment Ops Branch</a>
        </div>
      </footer>
    </div>
  );
}

createRoot(document.getElementById('root')!).render(<CommandCenter />);
