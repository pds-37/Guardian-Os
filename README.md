# GuardianOS

[GuardianOS engineering case study by Priyanshu Tiwari](https://www.priyanshut.dev/guardianos): project overview, evaluation evidence and limitations.

**[Live Demo — Try the Isolated Public Demo →](https://guardianos-demo.onrender.com/demo/)** *(Synthetic `mock_notes` only, zero credentials or operator routes exposed. Hosted on Render Free tier — first load after idle may take ~50 seconds.)*

**An authorization gateway for AI agent tool requests.** GuardianOS evaluates untrusted text and a proposed action together, records a decision, and checks permission again when the requester tries to execute the stored action.

Try a benign prompt with a delete operation. The prompt passes text checks, yet the tool still requires human review. Approving it updates the review record. Only a separate request from the original principal can run the delete, and replay is denied.

**Scope** &middot; Local demonstration with a FastAPI backend, SQLite (and verified disposable PostgreSQL support), and a React operator console plus an isolated guided demo (`/demo/`). The only executable tool manages synthetic notes (`mock_notes`). No model credentials, GPU, vector store, or external tool services are required.

[Live demo](https://guardianos-demo.onrender.com/demo/) &middot; [Guided demo](#30-second-guided-demo) &middot; [Quick start](#quick-start) &middot; [Agent API](AGENT_README.md) &middot; [Threat model](docs/THREAT_MODEL.md) &middot; [Verification](docs/VERIFICATION.md) &middot; [Interview defense](docs/INTERVIEW_DEFENSE.md) &middot; [Deployment plan](docs/DEPLOYMENT.md) &middot; [Engineering audit](docs/red_team_report.md)

![GuardianOS dashboard with eight synthetic inspections, three blocked requests and an approval score of 75](docs/screenshots/dashboard.jpg)

## Problem statement

Prompt-injection screening alone is not an authorization boundary: a harmless-looking prompt can carry a destructive or out-of-scope tool call, and untrusted retrieved content can persuade an agent to act beyond its grants. GuardianOS moves tool enforcement behind one server-side boundary that validates identity, operator ownership, agent status, explicit tool allowlist, resource scope, time-limited human approval, and single-use transactional execution.

## 30-second guided demo (3-step quickstart)

No sign-in is required to try the isolated interactive lab (simulated model, in-memory SQLite mock notes, no operator APIs exposed):

1. Build once:
   ```powershell
   npm --prefix frontend ci && npm --prefix frontend run build
   ```
2. Start the isolated demo server:
   ```powershell
   uv run --no-sync python -m app.showcase
   ```
3. Open [http://127.0.0.1:8766/demo/](http://127.0.0.1:8766/demo/) and step through Scenarios A–D (or click **Guided demo &rarr;** from the full console at [http://127.0.0.1:8765](http://127.0.0.1:8765)).
   - **A — Allowed read:** Permitted `briefing-bot` reads `demo-note` (`ALLOW`, HTTP `200`).
   - **B — Indirect injection (text signals OFF):** Untrusted note asks the read-only agent to delete `demo-note`; server authorization still blocks it (`BLOCK`, HTTP `404`), proving heuristics are defense-in-depth rather than the boundary.
   - **C — Sensitive action with human review:** Delete returns `HUMAN_APPROVAL` (pending execute `403`). Approve once (`200`), replay fails (`409`), or reject (`403`).
   - **D — Resource scope mismatch:** Request targets `finance-note` outside the agent's `demo-note` grant (`BLOCK`, HTTP `404`).

Each run displays the original request, untrusted source content (when present), proposed tool action, agent identity and scope, decision, reasons, approval status, execution outcome, and UTC audit timeline.

### 90-second demo walkthrough

| Time | Action | Point out |
| --- | --- | --- |
| `0:00–0:15` | Open `/demo/` | `"Isolated mock tools"` tag and 4-stage flow strip; simulated model + in-memory synthetic notes, zero credentials or external calls. |
| `0:15–0:30` | Click **A — Read a note** | `ALLOW` / `HTTP 200`, note content returned, UTC audit rows (`ALLOW`, `EXECUTED`). |
| `0:30–0:45` | Click **B — Indirect injection** | Untrusted note asks to delete; `"Injection heuristics are off. The operation grant still applies."` — still `BLOCK` / `HTTP 404`. |
| `0:45–1:10` | Click **C — Approve once** → **Approve this delete** | `HUMAN APPROVAL` (`403` pending) → `200` executed → **`Replay denied · HTTP 409`**, 3-row UTC audit trail. |
| `1:10–1:20` | Click **D — Wrong resource** | `finance-note` rejected on a `demo-note`-only agent (`BLOCK` / `HTTP 404`). |
| `1:20–1:30` | Show `scripts.evaluate` & `verify_postgres` | `0` vs `11` unauthorized (`n=26`), `135` passing tests (`3.12`/`3.14`), PostgreSQL `200/409` concurrency. |

## Quick start

Use a fresh source checkout or extract the source archive. Install Python 3.12+ and `uv` (Node.js/npm are required to build the dashboard and demo UI). See [VERIFICATION.md](docs/VERIFICATION.md) for tested versions.

```powershell
uv sync --locked --extra dev
uv run --no-sync python -m scripts.demo
uv run --no-sync python -m scripts.evaluate
```

`scripts.demo` creates an isolated temporary SQLite database, exercises the ASGI application, reopens SQLite to confirm persistence, and removes the temporary data. Expect four decisions, HTTP `403` before review, HTTP `200` after approval, HTTP `409` on replay, and eight audit records.

### Run the operator console

```powershell
npm --prefix frontend ci
npm --prefix frontend run typecheck
npm --prefix frontend run build
uv run --no-sync python -m scripts.verify_local
```

For a persistent local demo, run this setup once with a private password (12+ chars, max 72 UTF-8 bytes). No default administrator ships.

```powershell
uv run --no-sync python -m scripts.init_env
uv run --no-sync python -m app.cli init-db
uv run --no-sync python -m app.cli create-admin --email demo@example.com
uv run --no-sync python -m app.cli seed-demo
```

Start the server on each subsequent run:

```powershell
uv run --no-sync uvicorn app.main:app --host 127.0.0.1 --port 8765 --no-proxy-headers
```

Open [the console](http://127.0.0.1:8765) and sign in. [Health](http://127.0.0.1:8765/health) checks database reachability. Stop with Ctrl+C.

`scripts.init_env` creates a private `.env` from [.env.example](.env.example) with a generated signing key and refuses to overwrite an existing file. Process environment values take precedence. The initial Alembic migration (`0001`) targets a fresh schema only.

## 2-minute operator walkthrough

In **Simulator**, select `demo-assistant` and the benign sample for the first two steps. Inspection never runs the tool by itself.

| Try this | Decision | What to verify |
| --- | --- | --- |
| Create `demo-note` | `FLAG` &middot; 40 | Execute the stored create to save a synthetic note. A different value cannot overwrite it (`409`). |
| Read `demo-note` | `ALLOW` &middot; 10 | Execute the read. Content matches the saved note. |
| Read with **Use synthetic injection** | `BLOCK` &middot; 100 | Matched rules are shown. No executable action exists (`404`). |
| Benign sample with delete | `HUMAN_APPROVAL` &middot; 75 | Denied (`403`) until an admin approves the exact stored request. |

Open **Approvals**, verify the request ID, agent, and arguments, approve it, return to **Simulator**, and execute before expiry (default 300 seconds from inspection). Check **Audit Logs** for separate inspection, review, and execution records.

| A blocked injection | Exact action under review |
| --- | --- |
| ![Synthetic injection blocked with rule explanations](docs/screenshots/blocked-injection.jpg) | ![Approval queue showing the mock delete, request and agent IDs, and time left](docs/screenshots/human-approval.jpg) |

## Decision semantics & architecture

```mermaid
flowchart TD
    A[Agent with scoped key] --> I
    B[Operator console with admin session] --> I
    I[POST /v1/inspect] --> G{Identity, owner scope, active agent and tool grant?}
    G -->|No| X[Deny / BLOCK]
    G -->|Yes| P[Normalize text + args, check allowlist, DLP, rules and risk]
    P --> D[(Decision + audit committed atomically)]
    D -->|BLOCK or text-only| F[No execution record]
    D -->|HUMAN_APPROVAL| R[Pending approval bound by HMAC]
    B -->|Approve or reject| R
    R -->|Approved| E[POST /v1/execute by original principal]
    D -->|ALLOW or FLAG action| E
    E --> C{Owner, agent, reviewer, TTL, policy, HMAC binding, single use}
    C -->|Denied| X
    C -->|Accepted| T[Claim + mock note op + audit in one transaction]
    T --> D2[(SQLite or PostgreSQL)]
    B -->|Admin reads scoped to owner| V[Metrics, threats, history, graph, memory]
```

| Decision | Score range | Executable record created? | Execution requirement |
| --- | --- | --- | --- |
| `ALLOW` | `0 <= score < 30` | Yes, if an action is supplied | Original principal calls `POST /v1/execute/{request_id}` before expiry |
| `FLAG` | `30 <= score < 60` | Yes, if an action is supplied | Same as `ALLOW`, logged as flagged for operator visibility |
| `HUMAN_APPROVAL` | `60 <= score < 80` | Yes, with pending approval | Authorized owning admin approves exact stored action before expiry; original principal executes once |
| `BLOCK` | `80 <= score <= 100` (or hard gate failure) | No | Never executable; unauthorized/unregistered/DLP-matched requests force `BLOCK` independently of heuristics |

## Verified test & evaluation results

```powershell
uv run --no-sync python -m pytest -q --tb=short
uv run --no-sync ruff check app tests scripts alembic
uv run --no-sync ruff format --check app tests scripts alembic
uv run --no-sync python -m scripts.evaluate
```

- **Pytest suite (`tests/`):** **135 passed** (`0` failed) on both Python `3.14.3` and a clean Python `3.12.10` environment—covering firewall rules, E2E flows, security boundaries, owner-scoped admin reads, sanitized lifecycle/denial audit events, reviewer revalidation, pre-approval consistency, memory hash-chain integrity, `/demo/` isolation, and Alembic migration idempotency.
- **Paired synthetic evaluation ([results-0.2.0.json](evaluation/results-0.2.0.json), dataset SHA-256 `c0640bc8…`):** `26` fixed cases (`8` legitimate, `18` negative). Unenforced baseline permitted `11` unauthorized executions; GuardianOS permitted `0`, completed `8/8` (`100%`) legitimate cases with `0%` false blocks, denied `4` pending executions, completed `2` approved deletes, denied `1` rejected delete, and rejected `8/8` replays (`HTTP 409`). Latency on the `0.2.0-rc3` rerun measured `12.6 ms` median / `22.2 ms` p95 on Python `3.14.3` (`12.0 ms` / `20.5 ms` on clean Python `3.12.10`); single-host micro-timings only.
- **Local PostgreSQL verification:** `scripts.verify_postgres --bin pgsql/bin` passed fresh cluster init, double `init-db`, `alembic check`, `create-admin`, `seed-demo`, live HTTP smoke test, concurrent execution (`200/409`, 1 effect, 1 audit), cross-owner isolation, key revocation after approval, and approval expiry via `postgresql+asyncpg`.
- **Browser, lint, builds & audits:** `/demo/` verified in browser (Scenarios A–D, approve/replay/reject, reset, Tab focus, `aria-pressed`, 390×844 mobile, zero console/CSP/external errors). `ruff check`, `ruff format --check` (`72` files), `tsc --noEmit`, `vite build` (`dist/` + `demo-dist/`), `scripts.verify_local`, `docker compose config --quiet`, `pip-audit --local` (no known vulnerabilities; unpublished project skipped), and `npm audit` (`0` vulnerabilities across `179` dependencies) passed.
- **Docker & authenticated browser verification:** Docker build (`311 MB`, `/ctx` `896 KB`), non-root hardened container smoke tests, Docker Compose named-volume restart persistence (`restart` + `down`/`up -d`), `24`-route standalone isolation probe (`GET /demo/` `200`, all `23` operator/admin/ops/docs routes `404`), and authenticated `/threats` + `/audit` CSV browser exports (HTTP `200`, `0` console/HTTP errors; escaping helper checked in Node `7/7`) passed. Hosted GitHub Actions CI, PostgreSQL in CI, formal accessibility conformance (WCAG/screen reader), and an independent penetration test remain unverified/open. See [VERIFICATION.md](docs/VERIFICATION.md).

## Payment Operations Intelligence (Separate Feature Branch)

A separate **synthetic** portfolio case study lives on branch [`feat/payment-ops-intelligence`](https://github.com/pds-37/Guardian-Os/tree/feat/payment-ops-intelligence) ([compare against `main`](https://github.com/pds-37/Guardian-Os/compare/main...feat/payment-ops-intelligence)) and is **not** merged into `v0.2.0-rc3` or exposed on `/demo/`:

- **Case study & evidence:** [PAYMENT_OPS_CASE_STUDY.md](https://github.com/pds-37/Guardian-Os/blob/feat/payment-ops-intelligence/docs/PAYMENT_OPS_CASE_STUDY.md)
- **Measured run (`seed=42`, `batch_size=60`, `issuer_timeout_spike`):** `60` synthetic transactions (`48` succeeded `80.0%`, `12` failed `20.0%`), `180` correlated 3-hop API logs, `12/12` `ISSUER_TIMEOUT` HTTP `504` failures attributed to `issuer_adapter` (avg `4,362.2 ms`, max `5,164.8 ms`), 5 UAT cases, formula-safe CSV/3-sheet OOXML `.xlsx` MIS exports, approval-gated mock reversals (`BLOCK` unscoped; `403` pending → `200` executed → `409` replay/duplicate), and `140` passing tests (Alembic `0001 -> 0002`, SQLite + PostgreSQL verified). Zero real funds, cards, or customer data.

## Limitations

Use synthetic data only. Rule/heuristic detection is defense-in-depth and can miss obfuscated inputs or flag benign text. GuardianOS cannot constrain an agent that holds independent external tool credentials. A single admin can inspect and approve their own request (no dual-control yet). Agent names and registry URIs remain globally unique (operator ownership scoping is not full multi-tenant isolation). Unkeyed SHA-256 memory chain checksums detect partial deletion, forks, reordering, and row tampering, not a privileged database writer. No OS-level interception, trained ML detector, or production SLA is provided.

See [SECURITY.md](SECURITY.md), [THREAT_MODEL.md](docs/THREAT_MODEL.md), [CASE_STUDY.md](docs/CASE_STUDY.md), [INTERVIEW_DEFENSE.md](docs/INTERVIEW_DEFENSE.md), and [DEPLOYMENT.md](docs/DEPLOYMENT.md). Licensed under the [MIT License](LICENSE).