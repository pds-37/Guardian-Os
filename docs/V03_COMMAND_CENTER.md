# GuardianOS v0.3 — AI Agent Security Command Center

> [!IMPORTANT]
> **Branch:** `feat/security-command-center` (branched from `main` @ `931f833`). **Not** pushed, tagged, or deployed to the live Render demo (`https://guardianos-demo.onrender.com/demo/`) — awaiting owner approval. **Synthetic `mock_notes` tools only; zero real credentials, external tool access, or live production telemetry.**

## 1. What Changed vs `v0.2.0-rc3`

The tested authorization engine (`app/services/inspection.py`, `app/services/authorization.py`, `app/services/tools.py`, `app/api/v1/*`, `app/models/*`) was **NOT rewritten or altered**. All v0.3 additions live strictly inside the isolated showcase surface:

- **Backend ([app/showcase.py](../app/showcase.py)):**
  - Real side-by-side **unenforced baseline control** executed in an isolated ephemeral in-memory `Lab` on every scenario (`a`–`d`) and playground run (matching `scripts/evaluate.py`).
  - **Server-enforced approval expiry simulation (`POST /demo/api/review/expire`):** Backdates `Approval.expires_at` inside the disposable SQLite DB and runs the real engine review/execute path (`HTTP 409`, `approval: "Expired"`), proving expiry fails closed at the database layer.
  - **Verified benchmark API (`GET /demo/api/benchmark`):** Loads `evaluation/results-0.2.0.json` + verifies `evaluation/cases.json` SHA-256 (`c0640bc8…`) directly from disk (never fabricated).
  - **Safe Policy Playground (`POST /demo/api/playground`):** Strictly bounded JSON (`<= 512` bytes, `extra="forbid"`, `Literal` enums only, zero freeform prompts/tools, fresh ephemeral in-memory DB per call, zero shared mutable state).
  - **Deterministic gate matrix & sanitized report builder (`build_sanitized_report`):** Strictly allowlisted export payload (`guardianos-demo-report/v0.3`) with zero cookies, tokens, emails, or PII.
  - **Security posture preserved:** Exact existing POST rate limits (`24/min` per IP, `90/min` global, concurrency semaphore `4`, `MAX_SESSIONS=12`), `X-Guardian-Demo: 1`, `Sec-Fetch-Site: same-origin`, bodyless/queryless enforcement on `/api/run/*`, `/api/review/*`, and `/api/reset`, single strict `default-src 'none'` CSP, and **zero** operator/admin/auth/Payment Ops/docs routes exposed.
- **Container ([Dockerfile](../Dockerfile), [.dockerignore](../.dockerignore)):** Added `COPY evaluation/ ./evaluation/` (`!evaluation/` allowlisted in `.dockerignore`) so the Render container reads the exact benchmark JSON from disk (`311 MB` image, zero extra dependencies).
- **Frontend ([frontend/demo/](../frontend/demo/)):** Zero new npm packages (`demo-dist/` is `56.36 kB` gzipped JS + `2.95 kB` gzipped CSS, built in `282 ms`). Includes 4 tabs (`Simulator`, `Benchmark`, `Playground`, `Architecture`), accessible pure-SVG charts & 6-stage architecture diagram, interactive timeline filters, copyable request IDs, JSON/Markdown sanitized report export, mobile layouts, `prefers-reduced-motion`, and a 6-step **90s Recruiter Tour**.

## 2. 90-Second Interview Walkthrough

| Time | Tab / Action | What to Highlight |
| --- | --- | --- |
| `0:00–0:15` | **90s Tour → Step 1 (Scenario A)** | Permitted `read` on `demo-note`: both Unenforced Baseline and GuardianOS execute (`HTTP 200`). Legitimate work is unimpeded. |
| `0:15–0:30` | **Step 2 (Scenario B)** | Untrusted note asks to delete `demo-note` with **text heuristics deliberately OFF**. Baseline deletes it (`HTTP 200`); GuardianOS still returns `BLOCK` (`HTTP 404`) via operation grants. |
| `0:30–0:55` | **Step 3 (Scenario C)** | Sensitive delete requires `HUMAN_APPROVAL` (`HTTP 403` pending). Click **Approve once** (`200` + **`Replay denied · HTTP 409`**), or re-run C and click **Simulate expiry (409)** to show DB-layer expiry rejection. |
| `0:55–1:10` | **Step 4 (Scenario D)** | Even with delete grant on `demo-note`, targeting `finance-note` is stopped by the resource scope gate (`BLOCK / 404`) while baseline deletes it. |
| `1:10–1:20` | **Step 5 (Benchmark)** | Real `evaluation/results-0.2.0.json` (`SHA-256 verified`): `26` fixtures, **`11 → 0` unauthorized executions**, `8/8` legitimate completed, `0%` false blocks, `8/8` replay denials (`409`). |
| `1:20–1:30` | **Step 6 (Playground)** | Switch to `Operator` + `Unknown operation (rename)` → fail-closed `BLOCK`; or `Revoked key` → `401`; or `Suspended reader` → `403`. Point to the Architecture tab & honest limitations. |

## 3. Deployment Guide (Render Free 512 MB Instance — Ready After Approval)

> [!WARNING]
> **Do NOT deploy `app.main:app` or `feat/payment-ops-intelligence` publicly.** Deploy **`app.showcase:standalone` ONLY**, with **1 instance / 1 worker** (required for in-memory `Tour.pending` session state across Scenario C).

- **Host:** Render Free Web Service (`$0/mo` Hobby workspace, no credit card required; `512 MB` RAM, ~`0.1` CPU, `750` instance hrs/mo, `5 GB` shared outbound bandwidth/mo, `15`-min idle spin-down with ~`50–60s` cold start).
- **Zero extra dependencies or services:** In-memory SQLite per run (no persistent disk, no free Postgres expiring in 30 days). `demo-dist/` gzipped footprint is under `60 kB`.
- **Render settings when you approve deploying `feat/security-command-center` (or after merging into `main`):**
  - **Runtime:** Docker (`Dockerfile`)
  - **Start Command:** `python -m app.showcase --container`
  - **Port:** `8766`
  - **Env:** `TOUR_HTTPS=1` *(no `JWT_SECRET_KEY` or `DATABASE_URL` needed)*
  - **Health Check Path:** `/demo/`
  - **Instances:** `1`

**Exact commands once approved (do NOT run yet):**

```powershell
# 1. Push the feature branch separately (does not disturb main or live service)
git push -u origin feat/security-command-center

# 2. Wait for hosted GitHub Actions CI (backend 3.12/3.14, frontend, container) to pass.
# 3. Preview on a separate Render service OR merge via PR into main when ready,
#    then trigger Render redeploy on the existing guardianos-demo service.
# 4. Post-deploy smoke check:
#    - GET https://guardianos-demo.onrender.com/demo/ -> 200 (strict default-src 'none' CSP)
#    - GET /demo/api/benchmark -> 200 (cases_sha256_match: true)
#    - GET /health, /docs, /openapi.json, /v1/auth/login, /v1/agents/, /v1/ops/kpis -> 404
```

## 4. Three Truthful Resume Bullets

1. **AI Agent Security Gateway & Command Center:** Built **GuardianOS v0.3**, an isolated interactive security showcase and server-side FastAPI authorization gateway featuring side-by-side baseline-vs-enforced attack simulation, DB-verified approval expiry (`409`), atomic single-use replay protection (`409`), and a bounded stateless policy playground — cutting unauthorized mock executions from `11/26` to `0/26` with `100%` legitimate completion and `0%` false blocks (`140` passing tests, `56.4 kB` gzipped demo bundle). *(Synthetic `mock_notes` tools only; v0.3 branch tested locally, live Render upgrade awaiting approval.)*
2. **Defense-in-Depth & Container Hardening:** Hardened a standalone Docker demo (`311 MB`, non-root, `--read-only`, `--cap-drop=ALL`, strict single `default-src 'none'` CSP) with zero external JS/font requests, strict `<= 512 B` enum-validated playground input bounds, rate limits (`24/min` per IP), and verified `404` isolation across all operator, auth, OpenAPI, and Payment Ops endpoints.
3. **Reproducible Security Evaluation:** Automated paired synthetic benchmarking (`evaluation/cases.json` + SHA-256-verified `results-0.2.0.json`) wired directly into the live dashboard alongside copyable request IDs, UTC audit rows, and sanitized JSON/Markdown demonstration reports (`0` PII, cookies, or tokens).

## 5. Five Technical Interview Questions & Answers

1. **Why disable prompt-injection heuristics in Scenario B?**  
   *Answer:* To prove heuristics are defense-in-depth rather than the authorization boundary. Attackers can paraphrase or encode injections to evade regex/ML detectors; denying `mock_notes.delete` when the agent only holds `read` stops the effect deterministically even if text classification fails completely (`test_showcase.py` monkeypatches `classifier.predict` and `regex_engine.evaluate` to raise if called).
2. **How do you prevent race conditions and replay attacks on approved actions?**  
   *Answer:* Approvals bind the exact agent, operation, target, and canonical payload with HMAC and a TTL. Execution validates status, owner, reviewer, expiry, and binding, then atomically claims the single-use execution row inside the same DB transaction as the mock tool effect and audit row — concurrent PostgreSQL attempts return `200` once and `409` for the loser (`scripts/verify_postgres.py`).
3. **Why embed `export_report` server-side instead of exposing a stateful `/export/{id}` endpoint?**  
   *Answer:* Keeping Scenarios A/B/D and the Playground stateless minimizes memory on a `512 MB` single-worker instance and eliminates cross-session IDOR risk. Building `export_report` through an explicit server-side allowlist strips cookies, tokens, emails, and internal fields before returning JSON, while Markdown export renders directly from that sanitized structure.
4. **How did you keep the Safe Policy Playground safe from arbitrary input or DoS?**  
   *Answer:* `boundary` middleware caps Playground bodies at `512` bytes, requires `application/json`, rejects query strings/chunked encoding/`Sec-Fetch-Site` mismatches/missing `X-Guardian-Demo: 1`, and shares the `24/min` per-IP / `90/min` global rate limit and concurrency semaphore (`4`). Pydantic `extra="forbid"` restricts all inputs to `Literal` enums backed by fixed synthetic fixtures in disposable in-memory SQLite DBs.
5. **What would break first in real production, and what isn't solved yet?**  
   *Answer:* Single-admin self-review lacks dual-control initiator/reviewer separation; in-memory `Tour.pending` and rate limits require single-worker deployment (production needs Redis/DB-backed coordination); operator ownership scoping is not full multi-tenancy; unkeyed SHA-256 memory checksums cannot resist a DBA rewriting the whole chain; and GuardianOS cannot govern agents holding bypass credentials outside the gateway.

## 6. Release-Readiness Checklist (`feat/security-command-center`)

- [x] Authorization engine untouched (`app/services/*`, `app/api/v1/*`, `app/models/*`).
- [x] `ruff check` + `ruff format --check` (`73` files) pass.
- [x] `tsc --noEmit` + Vite `dist/` & `demo-dist/` builds pass (`56.36 kB` gzipped JS, `2.95 kB` CSS, zero new deps).
- [x] `pytest -q --tb=short` passes (`140 passed in 37.60s`, includes `tests/test_showcase_v3.py`).
- [x] `scripts.demo` (`8` audit rows) and `scripts.evaluate` (`n=26`, `11 → 0`, `8/8`, `failures=[]`) pass.
- [x] Hardened Docker build (`311 MB`, `/app` clean, `evaluation/` included) and live `python -m app.showcase --container` probe pass (CSP strict, all 11 operator/auth/ops/docs routes `404`).
- [x] Existing `main` (`931f833`), `release/engineering-audit` (`39b58ba`), `feat/payment-ops-intelligence` (`205eb34`), and live Render service untouched.
- [x] Post-fix rebuild verified (`demo-dist/` `56.36 kB` gzipped JS, Docker image rebuilt, `test_showcase*.py` `10 passed`); final clean-checkout suite, Docker startup probes, and desktop/mobile QA recorded in `release/RELEASE_REPORT-v03.md`.
- [ ] Owner approval to merge into `main` or change the live Render service (`guardianos-demo`).
