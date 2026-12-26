# GuardianOS | From prompt screening to controlled tool execution

**Role** &middot; Project owner, security architect, and developer

**Stack** &middot; Python, FastAPI, SQLAlchemy, Alembic, SQLite, PostgreSQL (`asyncpg`), React, TypeScript, Vite, pytest, Ruff

## Problem

An AI agent can pair a benign prompt with a destructive or out-of-scope tool call—or ingest untrusted content that attempts to trigger a forbidden action. Prompt screening alone leaves a gap between a policy decision and the action that actually executes. GuardianOS puts one server-side authorization boundary in front of synthetic tool execution and makes every decision inspectable and reproducible.

## Engineering decisions

- **Single server-side boundary:** `POST /v1/inspect` checks identity, operator ownership, active agent status, explicit tool allowlist, resource scope, DLP, and deterministic risk rules—then atomically commits the decision, audit row, and (only for eligible tool calls) an HMAC-bound execution record. Heuristic injection signals raise risk scores as defense-in-depth and are never the security boundary.
- **Exact, time-limited human approval:** Destructive mock deletes always require `HUMAN_APPROVAL` even on benign text. Approvals are re-checked before transition (pending status, TTL, payload equality, DLP, current policy) and revalidated at execution time (including verifying the approving admin still exists, holds `admin`, and owns the agent).
- **Atomic single-use execution & scoped visibility:** Execution is bodyless (`POST /v1/execute/{request_id}`), restricted to the original requester, and claims `pending -> executed` conditionally inside the same transaction as the mock note effect and audit log. All admin read endpoints enforce `owner_scope`, and `MemoryGuardianService` validates full `parent_hash` chain continuity with monotonic timestamps.
- **Isolated guided demo & paired evaluation:** A standalone `/demo/` app (strict `default-src 'none'` CSP, private in-memory SQLite per run, zero operator APIs) demonstrates Scenarios A–D in under 30 seconds, including blocking indirect injection with text heuristics turned off.

## Demonstrated outcome

- **135 passing pytest tests** on both Python `3.14.3` and a clean Python `3.12.10` venv across unit, integration, concurrency, failure-injection, owner-scope, hash-chain, sanitized lifecycle/denial audit, showcase, and migration suites (`ruff` clean across `72` files; TypeScript + Vite builds clean; `pip-audit` and `npm audit` clean).
- **Paired synthetic evaluation ([results-0.2.0.json](../evaluation/results-0.2.0.json), 26 fixed cases):** Unenforced baseline executed `11` unauthorized requests; GuardianOS allowed `0` unauthorized executions, completed `8/8` (`100%`) legitimate cases (`0%` false blocks), denied `4` pending requests, completed `2` approved deletes, denied `1` rejected delete, and rejected `8/8` replays (`HTTP 409`).
- **Real PostgreSQL & browser verification:** Fresh database migration (`alembic upgrade head` twice + `alembic check`), HTTP smoke test, concurrent execution (`200/409`, `1` effect, `1` audit), cross-owner isolation, key revocation after approval, and approval expiry passed on a fresh disposable loopback PostgreSQL cluster (`scripts.verify_postgres`). `/demo/` passed interactive desktop + `390×844` mobile browser checks with zero console/CSP/external errors.

See [VERIFICATION.md](VERIFICATION.md) for latency figures, environment caveats, and unverified items (Docker image build, hosted CI).

## Three resume bullets

- **AI Security:** Designed and implemented a fail-closed AI agent authorization gateway (FastAPI, SQLAlchemy, React) separating heuristic prompt screening from hard identity, tool-allowlist, resource-scope, and HMAC-bound approval enforcement—cutting unauthorized mock-tool executions from `11/18` to `0/18` (`8/8` legitimate completed) in a reproducible 26-case paired evaluation.
- **SOC / Security Engineering:** Hardened multi-layer API and session security with bcrypt auth, strict-claim HS256 JWTs, scoped revocable agent keys, operator-scoped read endpoints (`owner_scope`), sanitized lifecycle and failed-authorization audit logging, reviewer revalidation, formula-safe CSV exports, full SHA-256 `parent_hash` memory-chain verification, and `135` passing pytest tests verified on Python `3.12`/`3.14`, SQLite, and PostgreSQL (including concurrent `200/409` execution).
- **GRC / Assurance:** Authored threat model, security policy, verification ledger, and auditable human-in-the-loop workflow (`ALLOW`/`FLAG`/`HUMAN_APPROVAL`/`BLOCK`) with atomic single-use execution, separate inspection/review/execution/denial audit records, explicit residual-risk disclosures (single-admin self-review, unkeyed checksums, unverified Docker/hosted CI), and reproducible sanitized release packaging.