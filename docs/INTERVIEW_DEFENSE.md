# GuardianOS | Interview Defense & Architecture Guide

This document prepares you to explain, defend, and reproduce GuardianOS in an AI security, SOC engineering, or GRC interview without overstating what it does.

## 1. Core thesis (30-second pitch)

"GuardianOS is a local, reproducible AI agent authorization gateway for synthetic tool calls. Instead of trusting prompt-injection heuristics as the security boundary, it enforces identity, operator ownership, active-agent status, explicit tool allowlists, resource scope, DLP, and HMAC-bound human approval on the server—and revalidates everything atomically when the original principal executes a single-use request ID. In the guided `/demo/` lab, Scenario B turns text heuristics completely off and still blocks an indirect-injection delete because the agent lacks the permission."

## 2. Architecture & trust boundaries

- **Untrusted:** Agent callers, prompts, retrieved documents, tool outputs, browser UI state, arbitrary request bodies.
- **Trusted:** FastAPI gateway code, server configuration (`JWT_SECRET_KEY`, `DATABASE_URL`), configured database (SQLite or PostgreSQL), and the owning administrator.
- **Hard boundary vs. signal:**
  - *Hard gates (independent of text heuristics):* authentication (`get_principal` / `require_admin`), issuer/reviewer role still `admin`, operator ownership (`owner_scope` / `check_owner`), active agent status, registered `(tool, operation)` allowlist, granted operations and target IDs, DLP match, strict Pydantic schemas (`extra="forbid"`, `strict=True`), HMAC receipt binding, TTL expiry, and atomic `pending -> executed` conditional SQL update.
  - *Additional signal:* regex rules (`regex_engine.py`), deterministic keyword heuristics (`classifier.py`), and risk scoring (`max()` severity — severe signals are never diluted by averaging).
- **Four decisions:** `ALLOW` (`<30`), `FLAG` (`30-<60`), `HUMAN_APPROVAL` (`60-<80`), `BLOCK` (`>=80` or any hard gate). Only non-blocked tool requests create an `Execution` row; text-only inspections never grant tool access.

## 3. Key tradeoffs & why

| Decision | Tradeoff | Why chosen |
| --- | --- | --- |
| Synthetic `mock_notes` tool only | Does not show live Slack/email/shell integration | Lets anyone reproduce replay, revocation, concurrency, and DB-failure rollbacks safely with zero external credentials or blast radius |
| Deterministic rules & `max()` scoring | Lower recall on novel/obfuscated phrasing than an LLM judge | Predictable, fast, zero external API dependency, fail-closed on missing rules, honestly framed as triage rather than a boundary |
| Unkeyed SHA-256 `parent_hash` memory chain | Cannot stop a privileged DB writer who rewrites the whole table | Detects partial deletion, gaps, forks, reordering, and row tampering without inventing external KMS/anchoring infrastructure |
| Single-admin demo model | Same admin can simulate and approve their own request | Keeps local onboarding simple; dual-control (separate initiator vs reviewer) is explicitly documented as a production requirement |
| Bodyless `POST /v1/execute/{request_id}` | Caller must store `request_id` and re-send original credential | Eliminates parameter substitution (TOCTOU) between inspection/review and execution |
| Operator `owner_scope` vs full multi-tenancy | `agents.name` and `spiffe_id` remain globally unique | Closes cross-operator read/mutation leaks consistently without schema redesign |

## 4. Failure cases & how the gateway fails closed

- **Detector exception or empty rule list:** `inspect_request` raises HTTP `503` with zero `Execution` or `RiskEvent` rows committed.
- **Database commit failure on inspect or memory rollback:** HTTP `503`; no `ALLOW` receipt or un-audited rollback is returned.
- **Mock tool failure mid-execution:** Transaction rolls back the conditional `pending -> executed` claim so the state remains consistent.
- **Concurrent approve or execute race:** Conditional SQL `UPDATE ... WHERE status = 'pending'` yields exactly one `200` and one `409`.
- **Demoted or deleted reviewer after approval:** `execute.py` rechecks `approval.assigned_to` exists, holds `role="admin"`, and owns the agent; returns `403`.
- **Corrupted `top_factors` or non-string `binding`:** Fails closed with `403` (not `500`).
- **Deleted root/middle memory row or tampered earlier row:** `verify_chain()` marks the broken chain invalid and blocks new writes (`409`).
- **Expired or tampered approval payload:** Blocked both at approval time (`approvals.py`) and execution time (`execute.py`).

## 5. Honest limitations (say these upfront)

1. Cannot constrain an agent that holds direct external credentials bypassing the gateway.
2. Regex/heuristic detection is neither multilingual nor a trained classifier; no real-world recall/precision benchmark is claimed.
3. Unkeyed SHA-256 memory checksums are tamper-*evident* against partial edits, not tamper-*proof* against a DBA.
4. Auth failures, agent/key lifecycle mutations, and hard `403` denials emit sanitized `AuditLog` events (no emails, passwords, raw keys, prompts, or free-text `reason` strings), and best-effort denial auditing rolls back cleanly on DB failure without masking `401`/`403`; there is still no external immutable log sink.
5. `evaluation/cases.json` (`n=26`) is a deterministic functional/regression evaluation comparing unenforced vs gateway execution on synthetic fixtures—not a large-scale red-team study.
6. Docker image build/runtime, hosted GitHub Actions CI, authenticated browser CSV export click-through, and formal accessibility conformance are explicitly unverified in this environment (Python `3.12.10` and disposable PostgreSQL **are** verified).

## 6. Reproduce the demo yourself

```powershell
# Isolated guided demo (no sign-in, 30 seconds)
npm --prefix frontend ci
npm --prefix frontend run build
uv run --no-sync python -m app.showcase
# Open http://127.0.0.1:8766/demo/

# Automated regression + evaluation + PostgreSQL checks
uv run --no-sync python -m pytest -q --tb=short
uv run --no-sync python -m scripts.demo
uv run --no-sync python -m scripts.evaluate
uv run --no-sync python -m scripts.verify_local
uv run --no-sync python -m scripts.verify_postgres --bin pgsql/bin
```

Never run legacy root scripts (`test_api.py`, `test_auth.py`, `test_db.py`, `test_sec.py`), as documented they can drop database tables.

## 7. Five technical interview questions & answers (engineering trade-offs)

1. **Why isn't prompt-injection detection enough?**  
   Natural language is ambiguous and adversarial; any regex or classifier has false negatives. GuardianOS treats heuristics as a risk signal only and enforces hard identity, ownership, allowlist, resource scope, DLP, and approval gates independently—Scenario B proves a forbidden delete is still blocked with text signals completely off. *Trade-off:* an attacker who only asks for an already-granted low-risk `read` can still succeed unless scoping itself is tight.
2. **How do you prevent TOCTOU between inspection/approval and execution?**  
   `inspect` stores the canonical action payload and an HMAC over event/request/agent/principal/payload/timestamps/TTL; `approvals.py` rechecks execution status, TTL, payload equality, DLP, and current policy before approving; `execute.py` takes no body and revalidates principal, owner, agent, approving admin role, HMAC binding, TTL, and policy before an atomic `UPDATE ... WHERE status = 'pending'`. *Trade-off:* callers must persist `request_id` and reuse the original credential, and approval binds arguments rather than the target note's content version.
3. **Why did you use unkeyed SHA-256 `parent_hash` chains instead of claiming tamper-proof storage?**  
   `verify_chain()` catches accidental corruption, gaps, deleted roots, forks, cycles, non-monotonic timestamps, and partial edits—and blocks further writes (`409`). *Trade-off:* without an external append-only sink or KMS-backed signature, a privileged DBA can rewrite the entire table and recompute every hash. Claiming "tamper-proof" would be dishonest.
4. **Why keep `owner_scope` and single-admin self-review instead of full multi-tenancy and dual-control?**  
   Fixing horizontal read exposure across all admin read endpoints closed a real BOLA consistency bug without migrating the schema. *Trade-off:* `agents.name` and `spiffe_id` remain globally unique, and one admin can still inspect and approve their own request—both acceptable for a local demo, both mandatory upgrades (tenant partitioning + initiator != reviewer) before production.
5. **How did you handle failed-audit logging without breaking fail-closed enforcement or introducing log leaks?**  
   `add_audit_event()` / `record_denied_event()` accept structured metadata only (UUIDs, status codes, truncated reason labels—never passwords, emails, raw keys, key hashes, prompts, or free-text `reason` strings). On denial, `record_denied_event()` wraps commit in `try/except SQLAlchemyError: await db.rollback()` so a database outage never turns a `401`/`403` into a `500` or an allow. *Trade-off:* denial audit writes are best-effort during DB outages, so production needs out-of-band gateway/SIEM logging.