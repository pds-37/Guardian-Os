import React from 'react';

export function UnauthorizedComparisonChart({
  baseline,
  gateway,
  negativeTotal,
}: {
  baseline: number;
  gateway: number;
  negativeTotal: number;
}) {
  const maxVal = Math.max(negativeTotal, baseline, 1);
  const bWidth = Math.round((baseline / maxVal) * 260);
  const gWidth = Math.round((gateway / maxVal) * 260);
  return (
    <svg
      className="chart-svg"
      viewBox="0 0 420 120"
      role="img"
      aria-label={`Unauthorized executions across ${negativeTotal} negative cases: baseline ${baseline}, GuardianOS ${gateway}`}
    >
      <text x="8" y="28" className="svg-label">Unenforced baseline</text>
      <rect x="135" y="12" width="260" height="24" rx="6" className="svg-track" />
      <rect x="135" y="12" width={Math.max(bWidth, 4)} height="24" rx="6" className="svg-bar-danger" />
      <text x="145" y="29" className="svg-bar-text">{baseline} / {negativeTotal} executed</text>

      <text x="8" y="76" className="svg-label">GuardianOS gateway</text>
      <rect x="135" y="60" width="260" height="24" rx="6" className="svg-track" />
      <rect x="135" y="60" width={Math.max(gWidth, 4)} height="24" rx="6" className="svg-bar-safe" />
      <text x="148" y="77" className="svg-value-safe">{gateway} / {negativeTotal} executed</text>

      <text x="8" y="109" className="svg-caption">
        Control arm skips identity, scope, approval, and replay gates.
      </text>
    </svg>
  );
}

const DECISION_META: Record<string, { label: string; cls: string }> = {
  ALLOW: { label: 'ALLOW', cls: 'svg-bar-safe' },
  FLAG: { label: 'FLAG', cls: 'svg-bar-info' },
  HUMAN_APPROVAL: { label: 'REVIEW', cls: 'svg-bar-warn' },
  BLOCK: { label: 'BLOCK', cls: 'svg-bar-danger' },
  '401': { label: 'HTTP 401', cls: 'svg-bar-muted' },
  '403': { label: 'HTTP 403', cls: 'svg-bar-muted' },
  '422': { label: 'HTTP 422', cls: 'svg-bar-muted' },
};

export function DecisionBreakdownChart({ counts }: { counts: Record<string, number> }) {
  const order = ['ALLOW', 'FLAG', 'HUMAN_APPROVAL', 'BLOCK', '401', '403', '422'];
  const entries = order
    .filter((k) => counts[k] !== undefined)
    .map((k) => ({ key: k, value: counts[k], ...(DECISION_META[k] || { label: k, cls: 'svg-bar-muted' }) }));
  const maxVal = Math.max(...entries.map((e) => e.value), 1);
  const height = entries.length * 28 + 18;
  return (
    <svg
      className="chart-svg"
      viewBox={`0 0 420 ${height}`}
      role="img"
      aria-label="Gateway decision distribution across 26 benchmark cases"
    >
      {entries.map((e, idx) => {
        const y = idx * 28 + 10;
        const w = Math.max(Math.round((e.value / maxVal) * 240), 6);
        return (
          <g key={e.key}>
            <text x="8" y={y + 15} className="svg-label">{e.label}</text>
            <rect x="92" y={y + 2} width="240" height="18" rx="4" className="svg-track" />
            <rect x="92" y={y + 2} width={w} height="18" rx="4" className={e.cls} />
            <text x="342" y={y + 15} className="svg-count">{e.value}</text>
          </g>
        );
      })}
    </svg>
  );
}

export function ArchitectureDiagram() {
  const stages = [
    { x: 10, title: '1. Untrusted Input', sub: 'Prompt + retrieved note', sub2: 'Treated as data only', stroke: '#64748b' },
    { x: 162, title: '2. Identity Gate', sub: 'Key hash & expiry', sub2: 'Agent status = active', stroke: '#60a5fa' },
    { x: 314, title: '3. Scope & Allowlist', sub: 'Registered tool + op', sub2: 'Exact resource grant', stroke: '#34d399' },
    { x: 466, title: '4. DLP & Heuristics', sub: 'Defense-in-depth score', sub2: 'Never sole boundary', stroke: '#818cf8' },
    { x: 618, title: '5. Human Review', sub: 'Sensitive actions (≥60)', sub2: 'HMAC-bound + TTL', stroke: '#fbbf24' },
    { x: 770, title: '6. Atomic Execute', sub: 'Single-use DB claim', sub2: 'Replay → HTTP 409', stroke: '#f87171' },
  ];
  return (
    <svg
      className="arch-svg"
      viewBox="0 0 924 190"
      role="img"
      aria-label="GuardianOS six-stage server-side authorization architecture"
    >
      <defs>
        <marker id="arrow" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
          <path d="M0,0 L8,4 L0,8 Z" fill="#64748b" />
        </marker>
      </defs>
      {stages.map((s, idx) => (
        <g key={s.title}>
          <rect
            x={s.x}
            y="24"
            width="138"
            height="102"
            rx="10"
            fill="#141822"
            stroke={s.stroke}
            strokeWidth="1.5"
          />
          <text x={s.x + 12} y="50" className="arch-title">{s.title}</text>
          <text x={s.x + 12} y="76" className="arch-sub">{s.sub}</text>
          <text x={s.x + 12} y="96" className="arch-sub-dim">{s.sub2}</text>
          {idx < stages.length - 1 && (
            <line
              x1={s.x + 138}
              y1="75"
              x2={s.x + 152}
              y2="75"
              stroke="#64748b"
              strokeWidth="1.5"
              markerEnd="url(#arrow)"
            />
          )}
        </g>
      ))}
      <rect x="10" y="142" width="898" height="36" rx="8" fill="#0f131b" stroke="#252c3d" />
      <text x="459" y="165" textAnchor="middle" className="arch-bar-text">
        Committed Audit Trail (UTC) · Fail-Closed Denials · SQLite In-Memory Demo / PostgreSQL Concurrent Safety (200 / 409)
      </text>
    </svg>
  );
}
