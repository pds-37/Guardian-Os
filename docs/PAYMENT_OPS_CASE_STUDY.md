# Payment Operations Intelligence — End-to-End Case Study (Synthetic)

> [!IMPORTANT]
> **Branch & data scope:** This module lives on the separate feature branch `feat/payment-ops-intelligence` (branched from `release/engineering-audit` at `5ccbf2c`). It is **not** part of the frozen `v0.2.0-rc3` release archive (`GuardianOS-0.2.0-rc3-final.zip`) and is **not** exposed on the public `/demo/` playground. Every transaction, merchant, rail, API log, and reversal uses **100% synthetic data** — zero real payment networks, cards, customer identities, bank accounts, or external HTTP calls.

## 1. Objective & Architecture

The case study demonstrates how a payments operations workflow can combine deterministic telemetry, SQL-backed KPI reconciliation, correlated root-cause investigation, UAT tracking, formula-safe MIS reporting, and **approval-gated action execution** through the existing GuardianOS authorization boundary (`app/services/inspection.py` + `app/services/execute.py`).

- **Models & migration:** `app/models/ops.py` and `alembic/versions/0002_payment_ops.py` (`OpsTransaction`, `OpsApiLog`, `OpsIncident`, `OpsUatCase`), all owner-scoped via `owner_id`.
- **Simulator:** `app/services/ops/simulator.py` uses Python's `random.Random(seed)` anchored to `2026-12-01T10:00:00Z`, generating `3` correlated API log hops per transaction (`/payments/authorize` at `api_gateway`, `/risk/score` at `risk_engine`, and `/{upstream}/charge`). Re-running the same seed is idempotent (`created_transactions = 0`).
- **Analytics & investigation:** `app/services/ops/analytics.py` computes KPIs, rail/error breakdowns, 10-minute UTC trend buckets, incident clusters, and correlation-ID root-cause traces directly from SQL rows.
- **MIS exporters:** `app/services/ops/exporter.py` builds formula-safe RFC-4180 CSV and dependency-free OOXML `.xlsx` workbooks (`KPI Summary`, `Incidents`, `UAT Cases`) using inline strings, XML escaping, and leading-character neutralization (`=`, `+`, `-`, `@`, `\t`, `\r`).
- **Authorization boundary:** `POST /v1/ops/transactions/{tx_ref}/request-reversal` delegates directly to `inspect_request()` for `mock_payments:reverse` (`risk_score = 75.0`, `HUMAN_APPROVAL`). Existing agents default to `["read"]` only; reversal executes atomically inside `run_mock_tool()` only after explicit approval, claiming the single-use execution row so replays return HTTP `409`.
- **Admin-only API & UI:** `/v1/ops/*` (`app/api/v1/endpoints/ops.py`) and `frontend/src/pages/PaymentOps.tsx` require an authenticated `admin` principal. `tests/test_payment_ops.py` confirms `/demo/` returns `404` for `/v1/ops/kpis` and `/demo/v1/ops/kpis`, and viewers receive `403`.

## 2. Measured Incident Investigation (`seed=42`, `batch_size=60`, `issuer_timeout_spike`)

Raw measurement artifact: `release/logs-rc3-final/20_ops_measured_incident.json` (captured on a fresh disposable SQLite database against the full FastAPI app via `ASGITransport`).

### Simulation & Baseline KPIs (Before Reversal)

- **Batch:** `batch-53d3ea-42-60-issuer_timeout_spike` (`53D3EA` is the 6-character prefix of the ephemeral test admin UUID)
- **Generated rows:** `60` synthetic transactions, `180` correlated API logs, `5` default UAT cases

| Metric | Measured Value |
| --- | --- |
| Total transactions | `60` |
| Succeeded | `48` (`80.0%`) |
| Failed | `12` (`20.0%`) |
| Reversed | `0` |
| Succeeded amount (synthetic INR minor units) | `5,959,148` (₹59,591.48) |
| Latency `p50` / `p95` | `261.7 ms` / `4846.5 ms` |
| By rail (`succeeded / failed`) | `card`: `17 / 2`, `netbanking`: `17 / 5`, `upi`: `14 / 5` |
| Dominant error code | `ISSUER_TIMEOUT` (`12`) |

**10-minute UTC trend buckets (before reversal):**

| Bucket (UTC) | Succeeded | Failed | Reversed |
| --- | --- | --- | --- |
| `10:00` | `10` | `0` | `0` |
| `10:10` | `8` | `2` | `0` |
| `10:20` | `4` | `6` | `0` |
| `10:30` | `6` | `4` | `0` |
| `10:40` | `10` | `0` | `0` |
| `10:50` | `10` | `0` | `0` |

### Automated Detection & Correlated Root Cause

`POST /v1/ops/incidents/detect` grouped non-gateway error logs by `(error_code, upstream_component)` and opened **1 high-severity incident**:

- **Incident key:** `INC-53D3EA-ISSUER_TIMEOUT-issuer_adapter`
- **Affected transactions:** `12` of `12` failed transactions (`failure_share_pct = 100.0%`)
- **Dominant upstream:** `issuer_adapter` (`/issuer_adapter/charge`, HTTP `504`)
- **Upstream latency:** avg `4362.17 ms` (`4362.2 ms` rounded in summary), max `5164.8 ms`
- **Recommended remediation hint:** Inspect `issuer_adapter` timeout thresholds, enable bounded retries with a circuit breaker, and reconcile pending authorizations before initiating manual reversals.

**Sample correlated HTTP `504` log traces** (subset of the `12` traces in `20_ops_measured_incident.json`):

| `correlation_id` | `tx_ref` | HTTP | Latency (ms) | Timestamp (UTC) |
| --- | --- | --- | --- | --- |
| `corr-53d3ea-42-0017` | `TX-53D3EA-42-0017` | `504` | `5089.2` | `2026-12-01T10:16:41.060000+00:00` |
| `corr-53d3ea-42-0020` | `TX-53D3EA-42-0020` | `504` | `5164.8` | `2026-12-01T10:19:38.060000+00:00` |
| `corr-53d3ea-42-0025` | `TX-53D3EA-42-0025` | `504` | `3593.0` | `2026-12-01T10:24:45.060000+00:00` |
| `corr-53d3ea-42-0033` | `TX-53D3EA-42-0033` | `504` | `5124.9` | `2026-12-01T10:32:35.060000+00:00` |
| `corr-53d3ea-42-0036` | `TX-53D3EA-42-0036` | `504` | `4377.7` | `2026-12-01T10:35:36.060000+00:00` |

## 3. Approval-Gated Mock Reversal Through GuardianOS

Target transaction selected from `status=succeeded`: `TX-53D3EA-42-0060` (`netbanking`, `164,032` minor units / ₹1,640.32 synthetic INR).

| Step | Actor / Scope | Gateway Result | HTTP Status |
| --- | --- | --- | --- |
| Request reversal (unscoped agent) | `operations=["read"]`, `targets=[tx_ref]` | `BLOCK` (`100.0/100`) | `200` (inspect) / `404` (execute denied) |
| Request reversal (scoped agent) | `operations=["reverse"]`, `targets=[tx_ref]` | `HUMAN_APPROVAL` (`75.0/100`) | `200` (inspect) |
| Execute while pending | Admin | Denied (not approved) | `403` |
| Approve in `/v1/approvals/` | Admin | Approved | `200` |
| Execute once approved | Admin | Executed (`tx.status = "reversed"`) | `200` |
| Replay same `request_id` | Admin | Replay denied (atomic single-use claim) | `409` |
| Request duplicate reversal on same `tx_ref` | Scoped agent | Rejected (already reversed) | `409` |

**Post-reversal KPI reconciliation:** `succeeded = 47` (`78.33%`), `failed = 12` (`20.0%`), `reversed = 1`, `succeeded_amount_cents = 5,795,116`, `reversed_amount_cents = 164,032` (`5,795,116 + 164,032 = 5,959,148`), `netbanking` bucket updated to `16 succeeded / 5 failed / 1 reversed`, and the `10:50` UTC bucket moved from `10 / 0 / 0` to `9 / 0 / 1`.

## 4. UAT Tracking & Formula-Safe MIS Exports

- **Seeded UAT cases:** `5` cases (`UAT-<TAG>-01` through `UAT-<TAG>-05`), supporting `pending`/`passed`/`failed` updates and DLP checks on `title`, `expected_behavior`, and `actual_result`.
- **CSV export (`GET /v1/ops/export/mis.csv`):** `1,198` bytes in the measured snapshot; strictly rectangular 6-column format (`Section`, `Key`, `Status/Severity`, `Value/Detail`, `Extra`, `Note`). Leading formula triggers (`=`, `+`, `-`, `@`, `\t`, `\r`) are prefixed with `'`.
- **XLSX export (`GET /v1/ops/export/mis.xlsx`):** `3,748` bytes in the measured snapshot; valid 3-sheet OOXML zip (`KPI Summary`, `Incidents`, `UAT Cases`) writing XML-escaped inline strings (`t="inlineStr"`) so spreadsheets never auto-evaluate formulas.
- **Measured test coverage:** `tests/test_payment_ops.py` asserts determinism, KPI reconciliation, HTTP `504` correlation, DLP rejection (`password=...` -> `422`), formula neutralization (`=CMD|' /C calc'!A0` -> `'=CMD|' /C calc'!A0`) in **both** CSV and XLSX, the full reversal approval/replay lifecycle, `/demo/` non-exposure, cross-owner isolation, and viewer `403`.

## 5. Verification Results (Branch `feat/payment-ops-intelligence`)

| Check | Result |
| --- | --- |
| `ruff check app tests scripts alembic` | PASS (`All checks passed!`) |
| `ruff format --check app tests scripts alembic` | PASS (`80 files already formatted`) |
| `pytest -q --tb=short` | PASS (`140 passed in 83.31s`, includes Alembic `0001 -> 0002` + `alembic check`) |
| `npm.cmd --prefix frontend run typecheck` | PASS (`tsc --noEmit`) |
| `npm.cmd --prefix frontend run build` | PASS (`dist/` + `demo-dist/`) |
| `python -m scripts.demo` | PASS (`8` audit rows, SQLite reopen verified) |
| `python -m scripts.evaluate` | PASS (`n=26`, `0` vs `11` unauthorized, `12.936 ms` median / `25.823 ms` p95, `failures=[]`) |
| `python -m scripts.verify_local` | PASS (`0001 -> 0002` SQLite migration + loopback HTTP smoke test) |
| `python -m scripts.verify_postgres --bin pgsql/bin` | PASS (double `init-db`, `alembic check`, concurrent `200/409`, isolation, revocation, expiry) |
| Secret/path/email scan on Phase 3 files | PASS (`12` changed entries scanned, `0` findings) |

## 6. Defects Caught During Verification & Fixed

1. **`alembic/versions/0002_payment_ops.py` index mismatch:** `test_migrations.py` (`alembic check`) caught a redundant unnamed `sa.UniqueConstraint("tx_ref")` paired with a non-unique `ix_ops_transactions_tx_ref`, whereas `app/models/ops.py` declared `unique=True, index=True`. Removed the redundant constraint and set `unique=True` on `ix_ops_transactions_tx_ref`.
2. **CSV/XLSX column parity (`app/services/ops/exporter.py`):** `test_payment_ops.py` caught that `build_mis_xlsx` exported `inc.resolution_note`, whereas `build_mis_csv` omitted it. Added a 6th `Note` column across all CSV rows with formula neutralization.

## 7. Trade-offs & Honest Limitations

- **Dependency-free OOXML writer:** Using Python's stdlib `zipfile` + XML escaping avoids third-party spreadsheet library CVEs and keeps the container small, at the cost of no charts, conditional formatting, formulas, or column-width styling.
- **Synthetic spike simplification:** During `issuer_timeout_spike` (minutes `15`–`35`), the simulator forces `upstream_component = "issuer_adapter"` even on randomly selected `upi` and `netbanking` rows so the spike surfaces as one focused incident; real multi-rail routing maps those rails to distinct switches/issuers.
- **Gateway governance limits still apply:** Single-admin self-review (no dual-control initiator/reviewer split), operator ownership scoping (not full multi-tenancy), unkeyed SHA-256 checksums on memory records, and no external immutable log sink.
- **UI click-through note:** `frontend/src/pages/PaymentOps.tsx` passed strict `tsc --noEmit` and Vite bundling, but an interactive authenticated browser walk-through of `/payment-ops` was **not** performed in this session (only `/demo/` was exercised interactively via browser automation).
