# Verification record for 0.2.0-rc3

All application checks ran locally on Windows using synthetic data, isolated temporary databases (SQLite and a fresh disposable loopback PostgreSQL cluster), and the included `mock_notes` tool. Advisory checks queried package registries for `uv.lock` and `frontend/package-lock.json`; no external target, real account, or private service was contacted.

## Environment

- Python `3.14.3` (`.venv`) and clean temporary Python `3.12.10` venv (`uv sync --locked --extra dev --no-install-project`)
- `uv 0.12.13`, Node `24.14.0`, npm `11.9.0`, Vite `8.4.6`
- Lockfiles: [uv.lock](../uv.lock) and [package-lock.json](../frontend/package-lock.json) (unchanged since RC1)

## Commands executed and observed results (`0.2.0-rc3`)

| Command | Observed result |
| --- | --- |
| `.venv/Scripts/python.exe -m ruff check app tests scripts alembic` | All checks passed. |
| `.venv/Scripts/python.exe -m ruff format --check app tests scripts alembic` | `72 files already formatted`. |
| `.venv/Scripts/python.exe -m pytest -q --tb=short` (Python `3.14.3`) | **135 passed** in `52.49s` (`0` failed). |
| Clean Python `3.12.10` venv (`uv sync --locked --extra dev --no-install-project`) + `pytest -q --tb=short` | **135 passed** in `50.42s` (`0` failed). |
| Clean Python `3.12.10` venv + `python -m scripts.demo` | PASS — `4` decisions, `403`/`200`/`409`, `8` audit rows, SQLite reopen verified. |
| Clean Python `3.12.10` venv + `python -m scripts.evaluate` | PASS — `n=26`, `0` vs `11` unauthorized, `8/8` legitimate, `0%` false blocks, `12.028 ms` median / `20.529 ms` p95, `failures=[]`. |
| `npm.cmd --prefix frontend run typecheck` | TypeScript (`tsc --noEmit`) exited `0`. |
| `npm.cmd --prefix frontend run build` | Operator UI (`dist/`, `3,056` modules) and guided demo (`demo-dist/`, `1,377` modules) built cleanly. |
| `.venv/Scripts/python.exe -m scripts.demo` | PASS — `FLAG 40.0`, `ALLOW 10.0`, `BLOCK 100.0`, `HUMAN_APPROVAL 75.0`, pending `403`, approved `200`, replay `409`, `8` persisted audit records, SQLite reopen verified. |
| `.venv/Scripts/python.exe -m scripts.evaluate` | PASS — `n=26` (`8` legitimate, `18` negative), unenforced control `11` unauthorized vs gateway `0`, `100.0%` legitimate completion (`8/8`), `0.0%` false blocks, `4` pending denials, `2` approved completions, `1` rejected denial, `8` replay denials, `12.648 ms` median / `22.243 ms` p95 nearest-rank, `failures=[]`. Saved baseline JSON: [results-0.2.0.json](../evaluation/results-0.2.0.json) (dataset SHA-256 `c0640bc851756009ad310e85f83f6e9c0670c3c6d0ff3d3b3eefb18fb327f088`). |
| `.venv/Scripts/python.exe -m scripts.verify_local` | PASS — fresh SQLite `0001` migration, compiled UI, `/health`, `/`, `/v1/agents/` (`401`), `FLAG` -> `200` -> `409`, `BLOCK`, all admin endpoints `200`. |
| `.venv/Scripts/python.exe -m scripts.verify_postgres --bin pgsql/bin` | PASS — fresh password-protected loopback PostgreSQL cluster, double `init-db`, `alembic check`, `create-admin`, `seed-demo`, HTTP smoke test, concurrent execution (`200/409`, `1` effect, `1` audit), cross-owner isolation (`403`, `[]`, `[]`), key revocation after approval (`401`, stayed `pending`), and approval expiry (`409` approve, `409` execute), clean shutdown. |
| `docker compose config --quiet` (ephemeral placeholder `JWT_SECRET_KEY`) | Exited `0`. |
| `docker --context desktop-linux build --pull=false -t guardianos:rc3-check .` | PASS (`259.7s` cold build; `19.6s` rebuild after `.dockerignore` excluded `frontend/node_modules/` and `frontend/dist/`, shrinking context `/ctx` from `246.4M` to `896.0K`; image `e9601d803722`, `311MB`, `0` unwanted files in `/app`). |
| Default container smoke test (`--rm --cap-drop=ALL --security-opt=no-new-privileges:true`, loopback port) | PASS (Alembic `-> 0001`, `/health` `200`, `/` `200`, `/demo/` `200` with single strict `default-src 'none'` CSP, `/v1/agents/` unauth `401`, non-root `uid=10001(guardian)`, stopped & removed). |
| Isolated `/demo/` container smoke test (`--rm --read-only --tmpfs /tmp --cap-drop=ALL --security-opt=no-new-privileges:true`, loopback port, `python -m app.showcase --container`) | PASS (`/demo/` `200`, `/v1/auth/login` `404`, A `ALLOW/200`, B `BLOCK/404` with `signals=false` & `"Operation outside agent permissions"`, C `HUMAN_APPROVAL/403` -> approve `200` + replay `409`, D `BLOCK/404`, stopped & removed). |
| `.venv/Scripts/python.exe -m pip_audit --local` | RC `0` — `No known vulnerabilities found` (unpublished local `guardianos` skipped). |
| `npm.cmd --prefix frontend audit --json` | RC `0` — `0` vulnerabilities across `179` dependencies (`135` prod, `45` dev, `29` optional). |
| Node unit check on `csvCell` escaping/formula neutralization | PASS (`7/7` cases: `=`, `+`, `-`, `@`, `\t`, commas/quotes, `null`). |
| Browser check on isolated `/demo/` (`http://127.0.0.1:8767/demo/`) | PASS — heading, flow strip, Scenarios A–D, approve (`200` + replay `409`), reject (`403`), Reset, Tab focus outlines, `aria-pressed` updates, `390×844` mobile layout with zero overflow, `0` console errors, `0` CSP violations, `0` external requests (`19/19` same-origin). |

*(Earlier run latency figures varied between `12.0 ms` and `77.8 ms` median depending on local host load; do not cite micro-timings as production throughput benchmarks.)*

### Additional release-freeze checks (2026-12-26)

| Check | Observed result |
| --- | --- |
| Docker Compose named-volume restart persistence (`restart` + `down`/`up -d`) | PASS — SQLite `demo_data` volume retained `demo_notes`, pending approval, `risk_events` (`3`), `audit_logs` (`4`), and `executions` (`2`); container & volume torn down after check. |
| Standalone `app.showcase:standalone` route-isolation probe (`24` routes) | PASS — only `GET /demo/` returned `200` (single strict `default-src 'none'` CSP); all `23` operator/admin/ops/docs routes returned `404` (including live `python -m app.showcase --container`). |
| Authenticated CSV export browser walkthrough (`/threats`, `/audit`) | PASS — HTTP `200`, `0` console/HTTP errors (`threats_export_*.csv`, `audit_export_*.csv`); escaping verified in Node (`7/7`). Headless sandbox returned `null` for local download path. |
| Secret & history scan (`release/engineering-audit` & `feat/payment-ops-intelligence`) | PASS — `0` excluded-path, tree-content, or diff-history findings across both branches. |

## Explicitly unverified / blockers

- **Hosted GitHub Actions CI:** [ci.yml](../.github/workflows/ci.yml) runs Python `3.12`/`3.14`, Node `24`, and Docker build checks; it does **not** currently include `scripts.verify_postgres` (verified locally via `pgsql/bin`).
- **Authenticated browser download file-content check:** Browser automation confirmed HTTP `200` downloads with zero errors but did not expose local disk paths (`null`); CSV formula neutralization was tested separately via Node (`7/7`) and `pytest`.
- **Formal accessibility conformance (WCAG audit / screen reader) & independent penetration test.**
- **Legacy root test scripts** (`test_api.py`, `test_auth.py`, `test_db.py`, `test_sec.py`): intentionally excluded and never executed (documented as able to drop database tables).

## Regression map

| Test file | Coverage |
| --- | --- |
| [test_firewall.py](../tests/test_firewall.py) | Benign/suspicious text, rules, risk calculation, action allowlist |
| [test_e2e.py](../tests/test_e2e.py) | Scoped key ownership, CRUD lifecycle, expiry, rejection, suspension, revocation, SQL dashboard records |
| [test_security.py](../tests/test_security.py) | Auth matrix, JWT validation, registration, malformed/oversized input, Unicode normalization, DLP, failures, concurrent execution, key-issuer demotion |
| [test_release.py](../tests/test_release.py) | Separate requester/reviewer credentials, missing rules, chronology, privacy, approval binding, tool policy change, overwrite prevention, initialization safety, score boundaries |
| [test_migrations.py](../tests/test_migrations.py) | Idempotent fresh migration, demo seed, `alembic check` |
| [test_boundary.py](../tests/test_boundary.py) | Grant enforcement, changed grant post-inspect, revoked key post-review, consistent DB row tampering, concurrent approval/execution, cross-admin mutation isolation, rollback atomicity, extra input rejection, read-only default |
| [test_showcase.py](../tests/test_showcase.py) | Guided `/demo/` Scenarios A–D (text signals off in B), private session & replay denial, forbidden operator paths, CSRF/query/raw-body/verb/rate/TTL limits, paired 26-case evaluation assertions |
| [test_operator_scope.py](../tests/test_operator_scope.py) | Fail-closed `owner_scope(None/"")`, two-admin & unowned/orphan isolation across `agents`, `threats`, `audit`, `audit/records` (including lifecycle/denial rows), `metrics`, and `graph` |
| [test_hardening.py](../tests/test_hardening.py) | Demoted/deleted reviewer rejection, independent reviewer check in `execute_stored`, malformed `binding` fail-closed `403`, pre-approval mismatch/TTL/policy checks, full memory hash-chain verification, non-blank `resume_agent` reason, single strict CSP on `/demo/` |
| [test_audit_lifecycle.py](../tests/test_audit_lifecycle.py) | Sanitized agent/key lifecycle audit events, DLP rejection on `resume` reason and key name, failed login/revoked key/cross-owner/viewer `authz_denied` events without secrets, fail-closed `403` when denial-audit commit fails |