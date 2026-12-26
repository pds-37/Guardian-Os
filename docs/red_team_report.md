# GuardianOS engineering audit and release assessment

**Candidate** &middot; 0.2.0-rc1

**Scope** &middot; Local source review, synthetic defensive regression tests, isolated SQLite databases, loopback HTTP and browser walkthrough. No live third-party target, independent penetration test or detection-accuracy study.

## Before and after

| Area | Observed baseline | Candidate |
| --- | --- | --- |
| Source control | Local implementation was untracked on an unborn branch. The public repository contained the license. | Separate local review branch and explicit release file list. Existing MIT attribution retained. No publication or remote changes. |
| Startup | Existing virtual environment lacked pytest. Original server logged an unavailable vector dependency, detector fallback and an approval task querying a missing table. Initial HTTP probe timed out. | Locked Python and frontend dependencies, explicit CLI bootstrap, initial Alembic migration, compiled UI, temporary demo and repeatable loopback check. |
| Tests | 13 tests passed with seven warnings using the available system Python and a disposable database. The old fixtures could drop configured tables. | 104 cases passed with isolated fixtures. Covers unit, API, migration, failure, concurrency and authorization scenarios. The suite changed, so the count is not a performance comparison. |
| UI and evidence | Placeholder functionality, fabricated fallback data and unsupported protection and accuracy claims. | Simulator, approval queue, SQL-backed dashboard, activity graph and inspection history use server data. Screenshots show synthetic inputs. |
| Dependencies | npm reported 10 findings, including one critical and five high. Optional infrastructure complicated startup. | Updated lockfiles, smaller direct dependency list, lazy UI routes, deterministic offline checks. See the [verification record](VERIFICATION.md) for audit scope. |

## Findings and remediation

Priority reflects local design review and potential impact. No exploitability score is assigned.

| Priority | Finding and impact | Resolution | Evidence |
| --- | --- | --- | --- |
| High | Unprotected management routes, permissive account creation, embedded credentials and plaintext password comparison could give an untrusted caller administrative access. | Admin dependencies on management routes, role checks against current SQL state, CLI bootstrap, disabled registration by default, bcrypt, generated signing key and required token claims. | [Authentication](../app/api/v1/endpoints/auth.py), [security tests](../tests/test_security.py) |
| High | A shared agent credential, incomplete key schema and weak agent binding made scope unreliable. | Hash random agent keys, require a registered agent, recheck issuer role and reject missing scope, suspension, revocation and cross-agent access. | [Principal checks](../app/api/deps.py), [end-to-end cases](../tests/test_e2e.py) |
| High | Client telemetry and a client-side policy switch could misrepresent decisions. An advisory response could be treated as permission to execute elsewhere. | Retire self-reported decisions. Server policy evaluates a typed action. Only a registered local handler can run, using the stored request. Console layout has no authority. | [Inspection](../app/services/inspection.py), [executor](../app/api/v1/endpoints/execute.py) |
| High | Review was not a complete execution boundary. Decisions or mock effects could outlive authorization or be repeated. | Bind reviewer to the session, check payload equality, expiry, agent and original principal, recheck tool policy, conditionally claim once and commit the mock effect and audit together. | [Approval workflow](../app/services/approvals/workflow.py), [release tests](../tests/test_release.py) |
| High | A failure path in the demo could proceed without enforceable authorization. Deferred persistence could return a decision without durable evidence. | Detector and policy failures deny execution. Commit decision, review state and audit first. Failure during execution rolls the claim back. | [Failure and race coverage](../tests/test_security.py) |
| Medium | Scoring could dilute severe signals. A benign prompt could obscure risky parameters or sensitive content. | Normalize input, inspect arguments as well as prompts, take maximum severity, force denial of unregistered actions and matched sensitive patterns, and scan mock read output. | [Tool registry](../app/services/tools.py), [risk engine](../app/services/risk/engine.py) |
| Medium | Validation responses, diagnostics and local artifacts risked exposing untrusted input or machine data. | Sanitized errors, hidden SQL parameters, no raw prompt persistence, explicit source packaging and exclusions for private state. Historical credentials require separate rotation if ever used. | [Application boundary](../app/main.py), [security policy](../SECURITY.md) |
| Medium | Creation could replace an existing note. Memory checks had timestamp and rollback inconsistencies. Requests arriving within a second could appear out of order. | Reject conflicting creates. Use precise UTC timestamps, verify active memory rows and skip inactive parents. Verify chronological history and show denied and expired execution states. | [Memory service](../app/services/memory/guardian.py), [release tests](../tests/test_release.py) |
| Medium | Duplicate demo paths, disconnected experiments, empty UI routes and exaggerated labels obscured actual behavior. | Route legacy demo entry points through one isolated demo. Exclude disconnected prototypes from the release. Use one tool registry for inspection and execution and the same thresholds for decisions and the settings API. | [Demo](../scripts/demo.py), [policy](../app/services/policy/engine.py), [UI](../frontend/src/pages/) |

## Feature status

**Implemented and tested locally**

- Admin and scoped key authorization, active-agent checks, prompt and parameter inspection, four decision bands, time-limited review and single-use mock execution.
- SQL audit records, score history and dashboard metrics. Browser verification covers login, simulator, review, audit and sign-out.
- SQLite migration and persistence, mock note lifecycle, memory API validation, checksum verification and soft rollback.
- Developer setup, local configuration generation, temporary demo, HTTP smoke check and locked dependencies.

**Partial or environment-dependent**

- Pattern-based injection and sensitive-data detection can miss content. No measured recall or false-positive rate.
- Registry URIs are labels. Trust metadata grants no permissions. An administrator can review their own simulation.
- The activity graph visualizes a bounded SQL history. Memory validation has no complete independent review pipeline. Logs have no external tamper-evident storage.
- Compose configuration validated locally. Container execution, hosted CI, alternate Python versions and PostgreSQL remain unverified.

**Proposed only**

- Separate initiator and reviewer identities, federated sign-in, workload attestation, tenant isolation and distributed limits.
- Credential-isolated real adapters, idempotent external delivery, configurable retention and independently protected audit storage.
- Broader multilingual evaluation with labeled synthetic cases and automated browser accessibility regression tests.

## Release decision

Suitable for maintainer review as a scoped, reproducible open-source security demonstration. Keep deployment local with synthetic data. Before publishing, review the candidate manifest, reconcile the local initial history with the existing license commit, rotate any previously used credentials and verify the private reporting channel. Production use requires a separate assessment and additional controls described in the [threat model](THREAT_MODEL.md).

Suggested commit subject is `Harden GuardianOS agent authorization and ship a reproducible mock-tool demo`.
