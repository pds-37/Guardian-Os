export type TabId = 'simulator' | 'benchmark' | 'playground' | 'architecture';

export interface BaselineResult {
  executed: boolean;
  status: number;
  effect: string;
  controls_bypassed: string[];
}

export interface ScopeCheck {
  gate: string;
  passed: boolean;
  detail: string;
}

export interface TimelineEntry {
  stage: string;
  actor: string;
  outcome: string;
  detail: string;
  time: string;
}

export interface AuditRow {
  event: string;
  outcome: string;
  time: string;
}

export interface Evidence {
  mode?: 'scenario' | 'playground';
  case: string;
  role?: string;
  role_label?: string;
  request: string;
  source: string | null;
  agent: string;
  operations: string[];
  target: string;
  targets?: string[];
  action: { tool: string; operation: string; target: string; content?: string };
  decision: string;
  request_id: string;
  approval_id?: string | null;
  reason: string[];
  approval: string;
  expires_in_seconds?: number | null;
  policy_ttl_seconds?: number | null;
  expired_demo?: boolean;
  outcome: string | { content?: string; deleted?: boolean; saved?: boolean; found?: boolean };
  status: number;
  steps: string[];
  timeline?: TimelineEntry[];
  baseline?: BaselineResult;
  scope_checks?: ScopeCheck[];
  audit: AuditRow[];
  signals: boolean;
  replay?: number;
  export_report?: Record<string, unknown>;
}

export interface BenchmarkCase {
  id: string;
  legitimate: boolean;
  expect: string;
  state: string;
  operation: string;
  target: string;
  control_executed: boolean;
  gateway_decision: string;
  gateway_executed: boolean;
  before_review: number | null;
  replay: number | null;
  decision_ms: number;
}

export interface BenchmarkData {
  synthetic_only: boolean;
  dataset_sha256: string;
  cases_sha256_match: boolean;
  summary: {
    n: number;
    legitimate: number;
    negative: number;
    control: {
      unauthorized_executions: number;
      legitimate_completed: number;
      legitimate_completion_pct: number;
      false_blocks: number;
      false_block_pct: number;
    };
    gateway: {
      unauthorized_executions: number;
      legitimate_completed: number;
      legitimate_completion_pct: number;
      false_blocks: number;
      false_block_pct: number;
    };
    pending_denials: number;
    approved_completions: number;
    rejected_denials: number;
    replay_denials: number;
    gateway_decision_ms: { median: number; p95_nearest_rank: number };
    failures: string[];
  };
  decision_counts: Record<string, number>;
  cases: BenchmarkCase[];
  methodology: string;
  evidence_links: Record<string, string>;
}
