# GuardianOS threat model

## Assets and boundaries

The protected effect is a change to, or disclosure from, a synthetic note belonging to a registered agent. Other assets include administrator credentials, agent keys, the signing key, agent state, policy decisions, review records, stored memory, and audit history.

An agent, its input text, retrieved documents, simulated tool output, browser controls, and arbitrary API bodies are untrusted. FastAPI, the configured server code, and the local database (SQLite or PostgreSQL) are trusted. An operator is trusted to review requests for their owned agents. Only the server has a handler that can apply a `mock_notes` operation. No operating-system monitor or external credentials are involved.

| Caller | Permitted scope |
| --- | --- |
| Anonymous | Load static UI, `/demo/` isolated showcase (with same-origin POST boundary, zero body/query, rate limit, no operator APIs), `/health`, submit login, attempt registration subject to server settings. |
| Viewer | Read own profile (`GET /v1/auth/me`). Optional registration issues only this role. |
| Agent key | Inspect for its assigned active agent and execute that key's eligible requests. Issuer must remain an administrator and own the agent. |
| Administrator | Manage and view only their **owned** agents, inspect as their owned active agents, review and approve/reject actions for their owned agents, manage own keys, view scoped metrics/threats/graph/audit/memory, and execute their own requests. |

The console's full and compact views affect navigation only. A registry URI (`spiffe_id`), tenant label, or trust label does not establish identity. All management routers (`agents`, `approvals`, `audit`, `graph`, `keys`, `memory`, `metrics`, `policy`, `threats`) require an administrator on the server, and agent-backed reads and writes enforce operator ownership (`owner_scope` / `check_owner`).

## Threats, controls and residual risk

| Scenario | Enforcement and evidence | Residual risk |
| --- | --- | --- |
| Cross-operator read or mutation across admin endpoints | [Owner checks](../app/services/authorization.py) (`check_owner`, fail-closed `owner_scope`) enforce ownership on `agents`, `approvals`, `audit`, `audit/records`, `graph`, `keys`, `memory`, `metrics`, `threats`, inspection, and execution. [Regression suite](../tests/test_operator_scope.py). | `agents.name` and `agents.spiffe_id` remain globally unique; this is operator ownership scoping, not full multi-tenant isolation. No dual-control second reviewer. |
| Someone alters browser state, claims a privileged role, or supplies a fabricated score | [Router dependencies](../app/main.py), [principal checks](../app/api/deps.py), and strict Pydantic schemas (`extra="forbid"`, `strict=True`). Registration defaults off. Legacy self-reported telemetry returns `410`. | A single admin can inspect and review their own request. |
| A key, session, or approving admin is compromised or demoted | Agent keys use random secrets, SHA-256 lookup, prefix display, and revocation. JWTs require HS256, `iss`, `aud`, `iat`, `exp`, `sub`, and `jti`. Roles are rechecked in SQL on requests. Execution revalidates the approving admin (`approval.assigned_to`) still exists, holds `admin`, and owns the agent. | Bearer tokens remain replayable until expiry. `sessionStorage` is reachable by same-origin script. No key auto-rotation or MFA. |
| Prompt injection or instructions hidden in tool arguments | [Inspection](../app/services/inspection.py) normalizes Unicode/whitespace, scans prompt + arguments, applies deterministic rules and heuristics, and takes max severity. Unknown tool/operation pairs, scope denials, and DLP matches force `BLOCK` independently of text signals. | Pattern matching is incomplete and language-dependent. No semantic LLM judge or trained classifier. False negatives can still reach a low-risk granted action. |
| Credentials or PII appear in text, a note, an approval note, or CSV export | [DLP checks](../app/services/firewall/dlp.py) reject selected key, assignment, bearer, JWT, and SSN formats at inspect, memory write, approval note, approval decision, and mock read time. Raw prompts and blocked payloads are not persisted. Frontend CSV exports apply RFC-4180 quoting and spreadsheet formula prefix neutralization. | Unsupported secret formats can pass. Accepted arguments, memory facts, review notes, and exports may hold sensitive text. No storage encryption layer. |
| Tampered, stale, replayed, or modified approvals/executions | [Pre-approval checks](../app/api/v1/endpoints/approvals.py) verify execution is pending, unexpired under current TTL, payload-matched, DLP-clean, registered, and still `HUMAN_APPROVAL` before approving. [Execution](../app/api/v1/endpoints/execute.py) accepts no body, validates `dict`/`str` HMAC binding safely (`403` on corruption), rechecks owner/agent/reviewer/TTL/policy, conditionally claims `pending -> executed`, and commits mock effect + audit in one transaction. | A lost HTTP response can leave a committed action. Approval binds target and arguments, not the pre-existing target note's content version. |
| Memory tampering, deletion, forking, or rollback bypass | [Memory service](../app/services/memory/guardian.py) enforces monotonic UTC timestamps, validates full `parent_hash` chain continuity (`verify_chain`) on both `verify` and `write` (blocking writes with `409` if any active row is corrupted, missing, forked, or out of order), and commits rollback + audit atomically. | Unkeyed SHA-256 checksums detect accidental corruption and partial deletion/tampering, **not** a privileged DB writer who rewrites an entire table. No external immutable log anchor. |
| Guided `/demo/` misuse or header downgrade | [Showcase boundary](../app/showcase.py) isolates each run in private in-memory SQLite, exposes no operator routes or OpenAPI schema, requires `X-Guardian-Demo: 1`, same-origin `Sec-Fetch-Site`, zero body and zero query string, applies per-IP/global rate limits and `MAX_SESSIONS=12` / `TTL=120s`, and emits a single strict `default-src 'none'` CSP (deduplicated by `RequestBoundary`). | Rate limits and session stores are in-memory per process; public exposure requires reverse-proxy TLS, connection caps, and `TOUR_HTTPS=1`. |
| Resource exhaustion or browser misuse | 64 KiB default body limit, 10s body deadline, strict field limits, local CORS, security headers, and per-process auth throttle (`10/min` per IP). | No distributed rate limiting, network isolation, or formal browser pen-test. |

## Decision lifecycle

1. Authenticate, verify issuer/role and operator ownership, authorize the agent, and validate strict input. Invalid requests receive no execution rights.
2. Calculate rule/heuristic/tool severity and apply hard authorization/registration/DLP gates. Thresholds (`ALLOW` `<30`, `FLAG` `30-<60`, `HUMAN_APPROVAL` `60-<80`, `BLOCK` `>=80`) are exposed read-only at `GET /v1/policy`.
3. Atomically persist `RiskEvent`, `AuditLog`, and (for non-blocked tool requests) `Execution` + optional `Approval` + HMAC receipt binding. Text-only inspections never create executable records.
4. For `HUMAN_APPROVAL`, an owning admin reviews the exact stored payload before expiry (default 300s from inspection). Pre-approval checks re-verify consistency and current policy before transitioning to `approved`. Approval does not reset the inspection clock.
5. Only the original requester invokes bodyless `POST /v1/execute/{request_id}`. Server revalidates principal, owner, agent, reviewer (when approval required), TTL, payload equality, HMAC binding, DLP, and current policy, then atomically claims single use and records the mock effect + audit row.

## Data handling

SQLite or PostgreSQL retains accepted actions, approvals, mock notes, memory records, and audit rows until explicitly managed. Raw prompts and blocked payloads are never persisted. Sanitized control-plane events (`agent_created`, `agent_suspended`, `agent_resumed`, `agent_revoked`, `api_key_created`, `api_key_revoked`, `auth_login_failed`, `auth_key_denied`, `authz_denied`) are emitted via [audit.py](../app/services/audit.py) without logging passwords, emails, raw keys, key hashes, prompts, or free-text `reason` strings; denial-audit DB failures roll back cleanly and never mask `401`/`403` denials. Sign-out clears `sessionStorage` only, and there is no external immutable log sink.

## Design references

Authorization design follows deny-by-default and per-request checks from the [OWASP Authorization Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html), defense-in-depth separation from the [OWASP LLM Prompt Injection Prevention Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html), and JWT claim validation from the [PyJWT usage guide](https://pyjwt.readthedocs.io/en/latest/usage.html).