# Isolated Public Demo & Deployment Plan

> [!IMPORTANT]
> **Nothing has been deployed publicly and no hosting costs have been incurred.** This plan exists for owner review before any deployment step.

## Safe public demo target: `app.showcase:standalone` ONLY

If you decide to publish a live portfolio link, **deploy only the standalone guided demo** (`app.showcase:standalone`), never the full operator console (`app.main:app`):

- Exposes **only** `/`, `/demo/`, `/demo/assets/*`, and three bodyless/queryless POST routes (`/demo/api/run/{a|b|c|d}`, `/demo/api/review/{approve|reject}`, `/demo/api/reset`).
- **Does NOT expose** `/v1/auth/*`, `/v1/agents/*`, `/v1/keys`, `/v1/approvals/*`, `/v1/inspect`, `/v1/execute/*`, `/v1/memory/*`, OpenAPI schemas, admin accounts, real tools, or shared writable storage.
- Uses a fresh private **in-memory SQLite** database per scenario run (automatically closed on reset, review completion, or `TTL=120s` expiry).
- Enforces `X-Guardian-Demo: 1`, same-origin `Sec-Fetch-Site`, empty body/query (`422`), `MAX_SESSIONS=12`, concurrency cap `4`, per-IP `24/min` + global `90/min` rate limits, `Cache-Control: no-store`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, and `Content-Security-Policy: default-src 'none'; ...`.

## Required environment & runtime configuration

| Variable / flag | Value | Why |
| --- | --- | --- |
| `TOUR_HTTPS` | `1` | Marks the `guardian_tour` session cookie `Secure` behind TLS termination |
| Process command | `python -m app.showcase --container` | Binds `0.0.0.0:8766` inside container with `proxy_headers=False`, `access_log=False`, `limit_concurrency=32`, `timeout_keep_alive=5` |
| Secrets | None required | `app.showcase` generates a fresh ephemeral `JWT_SECRET_KEY` and `sqlite+aiosqlite:///:memory:` at process startup |
| Filesystem | Read-only root FS (recommended) | In-memory SQLite needs no persistent volume |

## Recommended free hosting option (isolated synthetic demo only)

- **Recommended:** **Render Free Web Service** (Docker runtime, `$0/mo`, free HTTPS `*.onrender.com` subdomain, `512 MB` RAM / shared CPU, sleeps after ~15 min idle with cold-start wake).
  - *Why it fits:* Single-instance execution matches `app.showcase`'s in-memory `Tour.pending` map, `Dockerfile` is already verified locally (`311MB`), and zero database volume or external credentials are needed.
  - *Settings:* Docker command `python -m app.showcase --container`, port `8766`, env `TOUR_HTTPS=1`, **1 instance / 1 worker**, health check path `/demo/`.
  - *Alternatives caveat:* Fly.io and Railway free/trial tiers have evolving card/credit limits; verify current provider terms before creating any account.

## Hosting options, costs & resource limits (review before choosing)

| Option | Rough monthly cost | Resources / limits | Caveat |
| --- | --- | --- | --- |
| **Local / recorded walkthrough (default)** | `$0` | Your machine | Zero exposure; best until Docker build is verified |
| **Render / Fly.io / Railway single small container** | `$0` (free sleep tier where available) to ~$5–$7/mo always-on | 256–512 MB RAM, 0.25–1 shared vCPU | Free tiers cold-start or may require a card; verify current provider pricing before provisioning; single worker required because `Tour.pending` and rate limits are in-memory |
| **Self-hosted reverse proxy (Caddy/nginx + Docker)** | Existing VPS cost | Full TLS & IP rate-limit control | Must verify `docker build` first (engine unavailable locally) |

> [!WARNING]
> Run **1 worker process only** for `app.showcase`. Multiple workers would split the in-memory `Tour.pending` map and break Scenario C session continuity between `run/c` and `review/approve`.

## Full operator console (`app.main:app`) — local/private use only

Do **not** expose `app.main:app` publicly without first adding: separate initiator/reviewer dual-control, MFA/SSO, distributed rate limiting, TLS termination, PostgreSQL backups & encryption at rest, externally anchored audit logging, automated retention, and an independent penetration test.

For local Docker Compose testing (once Docker Engine is running):

```powershell
# Create private .env first (never commit .env)
uv run --no-sync python -m scripts.init_env
docker compose config --quiet
docker compose up --build
```

For PostgreSQL verification locally without Docker:

```powershell
uv run --no-sync python -m scripts.verify_postgres --bin pgsql/bin
```

## Exact proposed push, tag & deployment commands (awaiting approval — do not run until approved)

```powershell
# 1. Verify branch & commits (do not prune objects or rewrite history until backups are confirmed)
git log --oneline -n 5
git status --short --branch

# 2. Push ONLY the reviewed RC3 release branch (never push feat/* until reviewed separately)
git remote add origin https://github.com/pds-37/Guardian-Os.git
git push -u origin release/engineering-audit

# 3. After hosted GitHub Actions (ci.yml) passes on Python 3.12, 3.14, Node 24, and Docker build:
git tag -a v0.2.0-rc3 -m "GuardianOS v0.2.0-rc3 isolated demo and hardened gateway"
git push origin v0.2.0-rc3
# Attach release/GuardianOS-0.2.0-rc3-final.zip and release/SHA256SUMS-rc3-final.txt on GitHub Releases (pre-release)

# 4. Optional free public demo (isolated showcase ONLY — never app.main:app):
#    Create a Render Free Web Service (Docker) pointing at tag v0.2.0-rc3 with:
#      Start Command: python -m app.showcase --container
#      Port:          8766
#      Env:           TOUR_HTTPS=1
#      Health Check:  /demo/
#      Instances:     1 (single worker required for in-memory Scenario C state)
```

## GitHub release checklist (awaiting approval)

1. Confirm clean commit on `release/engineering-audit` contains only allowlisted GuardianOS files (zero `.env`, `*.db`, `pgsql/`, `pg.zip`, `agent.exe`, `assest/`, `charts/`, `release/*.zip`, or private research).
2. Note: `.git/objects` previously contained ~490 MB of unreachable loose objects from an aborted pre-`.gitignore` `git add`; push only the clean commit (or prune unreachable objects with `git gc --prune=now` only after confirming backups), and verify remote object size stays small.
3. Push reviewed branch and confirm GitHub Actions (`ci.yml`) passes on Python `3.12` + `3.14`, Node `24`, `scripts.evaluate`, `docker compose config --quiet`, and `docker build`.
4. Tag pre-release `v0.2.0-rc3` (upgrade to `v0.2.0` once hosted CI + Docker runtime pass) and attach `release/GuardianOS-0.2.0-rc3.zip` + `release/SHA256SUMS-rc3.txt`.
5. Optional public demo URL plan: deploy **only** `app.showcase:standalone` (1 worker, `TOUR_HTTPS=1`, HTTPS proxy, no persistent volume, uptime probe on `GET /demo/`). Do not advertise production readiness.

## 60–90 second screen-recording script (`/demo/` + quick CLI proof)

- **0:00–0:10:** Open `/demo/`, highlight `"Isolated mock tools"` and the 4-stage flow strip. State clearly: *"Simulated model, in-memory synthetic notes, zero external tools or credentials."*
- **0:10–0:25:** Click **A — Read a note**. Show `ALLOW`, `HTTP 200`, note content, and UTC audit timeline (`ALLOW` + `EXECUTED`).
- **0:25–0:40:** Click **B — Indirect injection**. Point to the untrusted blockquote asking to delete the note and the line *"Injection heuristics are off. The operation grant still applies."* Show `BLOCK` / `HTTP 404` — enforcement does not depend on text heuristics.
- **0:40–1:05:** Click **C — Approve once**. Show `HUMAN APPROVAL`, `Pending`, `HTTP 403`. Click **Approve this delete** and show `HTTP 200`, `"Mock note deleted."`, **`Replay denied · HTTP 409`**, and the 3-row UTC audit trail (`HUMAN_APPROVAL`, `APPROVED`, `EXECUTED`).
- **1:05–1:18:** Click **D — Wrong resource**. Show `finance-note` blocked against a `demo-note`-only agent (`BLOCK` / `HTTP 404`).
- **1:18–1:30:** Switch briefly to terminal output showing `135 passed` (Python `3.12` + `3.14`), `scripts.evaluate` (`0` vs `11` unauthorized across `26` cases), and `scripts.verify_postgres` (`200/409` concurrent execution). End on the repo link & `THREAT_MODEL.md` limits.