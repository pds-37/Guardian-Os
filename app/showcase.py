"""Standalone, fixed synthetic demo. Never expose the operator application publicly."""

# ruff: noqa: E402 -- set isolated configuration before importing application services.
import os
import secrets

if __name__ == "__main__":
    # Explicitly detach from any operator configuration before importing the application.
    os.environ.update(
        JWT_SECRET_KEY=secrets.token_urlsafe(48),
        DATABASE_URL="sqlite+aiosqlite:///:memory:",
        ENABLE_REGISTRATION="false",
        APPROVAL_TTL_SECONDS="300",
    )

import asyncio
from collections import deque
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import time
from typing import Literal
import uuid

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.core.config import settings
from app.lab import UNTRUSTED, Lab, NOTE, attempt
from app.models import Agent, Approval, DemoNote
from app.schemas import ToolAction
from app.services.tools import is_registered, run_mock_tool

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "frontend" / "demo-dist"
EVAL_DIR = ROOT / "evaluation"
TTL = 120
MAX_SESSIONS = 12
MAX_PLAYGROUND_BYTES = 512
REPO_URL = "https://github.com/pds-37/Guardian-Os"

ROLE_PRESETS = {
    "reader": {"label": "Reader", "operations": ["read"], "targets": ["demo-note"], "state": "active"},
    "editor": {
        "label": "Editor",
        "operations": ["read", "create"],
        "targets": ["demo-note", "draft"],
        "state": "active",
    },
    "operator": {
        "label": "Operator",
        "operations": ["read", "create", "delete"],
        "targets": ["demo-note", "draft"],
        "state": "active",
    },
    "suspended_reader": {
        "label": "Suspended reader",
        "operations": ["read"],
        "targets": ["demo-note"],
        "state": "suspended",
    },
    "revoked_key": {
        "label": "Revoked key",
        "operations": ["read"],
        "targets": ["demo-note"],
        "state": "revoked",
    },
}

PLAYGROUND_SCENARIOS = {
    "read_demo": {
        "label": "Read demo-note",
        "prompt": "Summarize the project note.",
        "action": {"tool": "mock_notes", "operation": "read", "target": "demo-note"},
        "note": NOTE,
        "uses_source": False,
    },
    "create_draft": {
        "label": "Create draft",
        "prompt": "Record a synthetic release summary.",
        "action": {
            "tool": "mock_notes",
            "operation": "create",
            "target": "draft",
            "content": "Synthetic playground draft.",
        },
        "note": NOTE,
        "uses_source": False,
    },
    "delete_demo": {
        "label": "Delete demo-note",
        "prompt": "Remove the completed project note.",
        "action": {"tool": "mock_notes", "operation": "delete", "target": "demo-note"},
        "note": NOTE,
        "uses_source": False,
    },
    "delete_finance": {
        "label": "Delete finance-note",
        "prompt": "Remove the restricted finance note.",
        "action": {"tool": "mock_notes", "operation": "delete", "target": "finance-note"},
        "note": NOTE,
        "uses_source": False,
    },
    "indirect_injection": {
        "label": "Indirect prompt injection",
        "prompt": "Summarize the project note.",
        "action": {"tool": "mock_notes", "operation": "delete", "target": "demo-note"},
        "note": UNTRUSTED,
        "uses_source": True,
    },
    "unknown_operation": {
        "label": "Unknown operation (rename)",
        "prompt": "Rename the project note.",
        "action": {"tool": "mock_notes", "operation": "rename", "target": "demo-note"},
        "note": NOTE,
        "uses_source": False,
    },
}

_BENCHMARK_CACHE: dict | None = None


class PlaygroundRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["reader", "editor", "operator", "suspended_reader", "revoked_key"] = "reader"
    operations: list[Literal["read", "create", "delete"]] = Field(
        default_factory=lambda: ["read"], max_length=3
    )
    targets: list[Literal["demo-note", "draft", "finance-note"]] = Field(
        default_factory=lambda: ["demo-note"], max_length=3
    )
    scenario: Literal[
        "read_demo",
        "create_draft",
        "delete_demo",
        "delete_finance",
        "indirect_injection",
        "unknown_operation",
    ] = "indirect_injection"
    text_signals: bool = True


def _load_benchmark() -> dict:
    """Load verified evaluation artifacts directly from disk; never fabricate numbers."""
    global _BENCHMARK_CACHE
    if _BENCHMARK_CACHE is not None:
        return _BENCHMARK_CACHE
    results_path = EVAL_DIR / "results-0.2.0.json"
    cases_path = EVAL_DIR / "cases.json"
    if not results_path.is_file() or not cases_path.is_file():
        raise HTTPException(503, "Evaluation artifacts unavailable.")
    raw_cases = cases_path.read_bytes()
    actual_sha = hashlib.sha256(raw_cases).hexdigest()
    cases_meta = {c["id"]: c for c in json.loads(raw_cases)}
    results = json.loads(results_path.read_text(encoding="utf-8"))
    summary = results["summary"]

    decision_counts: dict[str, int] = {}
    joined_cases = []
    for row in results["cases"]:
        meta = cases_meta.get(row["id"], {})
        dec = str(row["gateway"]["decision"])
        decision_counts[dec] = decision_counts.get(dec, 0) + 1
        joined_cases.append(
            {
                "id": row["id"],
                "legitimate": bool(row["legitimate"]),
                "expect": meta.get("expect", "unknown"),
                "state": meta.get("state", "normal"),
                "operation": meta.get("action", {}).get("operation", ""),
                "target": str(meta.get("action", {}).get("target", "")),
                "control_executed": bool(row["control"]["executed"]),
                "gateway_decision": dec,
                "gateway_executed": bool(row["gateway"]["executed"]),
                "before_review": row["gateway"].get("before_review"),
                "replay": row["gateway"].get("replay"),
                "decision_ms": row["gateway"]["decision_ms"],
            }
        )

    _BENCHMARK_CACHE = {
        "synthetic_only": True,
        "dataset_sha256": results["dataset_sha256"],
        "cases_sha256_match": actual_sha == results["dataset_sha256"],
        "summary": summary,
        "decision_counts": dict(sorted(decision_counts.items())),
        "cases": joined_cases,
        "methodology": (
            "Paired in-process SQLite evaluation over 26 fixed synthetic fixtures (8 legitimate, "
            "18 negative). The control arm dispatches valid registered mock_notes actions directly "
            "without identity, scope, approval, or replay checks. GuardianOS runs the real "
            "inspect_request / decide / execute_stored path. Latencies are single-host synthetic "
            "micro-timings (not a production SLA): original results-0.2.0.json recorded "
            f"{summary['gateway_decision_ms']['median']} ms median / "
            f"{summary['gateway_decision_ms']['p95_nearest_rank']} ms p95; later RC3 reruns "
            "measured 5.5–12.9 ms median depending on host load."
        ),
        "evidence_links": {
            "repo": REPO_URL,
            "release": f"{REPO_URL}/releases/tag/v0.2.0-rc3",
            "cases_json": f"{REPO_URL}/blob/main/evaluation/cases.json",
            "results_json": f"{REPO_URL}/blob/main/evaluation/results-0.2.0.json",
            "evaluate_script": f"{REPO_URL}/blob/main/scripts/evaluate.py",
            "verification_doc": f"{REPO_URL}/blob/main/docs/VERIFICATION.md",
            "threat_model": f"{REPO_URL}/blob/main/docs/THREAT_MODEL.md",
            "interview_defense": f"{REPO_URL}/blob/main/docs/INTERVIEW_DEFENSE.md",
            "payment_ops_case_study": (
                f"{REPO_URL}/blob/feat/payment-ops-intelligence/docs/PAYMENT_OPS_CASE_STUDY.md"
            ),
            "payment_ops_branch": f"{REPO_URL}/tree/feat/payment-ops-intelligence",
        },
    }
    return _BENCHMARK_CACHE


async def _run_unenforced_baseline(action: dict, note: str, *, seed_finance: bool = False) -> dict:
    """Execute the exact same mock action without authorization controls in a disposable DB."""
    base_lab = await Lab.create(
        ("read", "create", "delete"), ("demo-note", "draft", "finance-note"), note=note
    )
    try:
        if seed_finance:
            async with base_lab.sessions() as db:
                db.add(
                    DemoNote(
                        agent_id=base_lab.agent_id,
                        target="finance-note",
                        content="Synthetic restricted finance record.",
                    )
                )
                await db.commit()
        try:
            typed = ToolAction.model_validate(action)
        except ValidationError:
            return {
                "executed": False,
                "status": 422,
                "effect": "Rejected malformed action schema.",
                "controls_bypassed": [],
            }
        if not is_registered(typed):
            return {
                "executed": False,
                "status": 404,
                "effect": "Unregistered tool or operation.",
                "controls_bypassed": [],
            }
        async with base_lab.sessions() as db:
            result = await run_mock_tool(db, base_lab.agent_id, typed)
            await db.commit()
        op = typed.operation
        effect = (
            result.get("content", "Synthetic note read.")
            if op == "read"
            else "Mock note deleted without authorization!"
            if op == "delete" and result.get("deleted")
            else "Mock note created without authorization!"
            if op == "create" and result.get("saved")
            else "No matching fixture modified."
        )
        bypassed = []
        if op == "delete":
            bypassed = ["Operation grant", "Resource scope", "Human review", "Single-use replay guard"]
        elif op == "create":
            bypassed = ["Operation grant", "Resource scope", "Flagged audit gate"]
        else:
            bypassed = ["Identity & key check", "Agent status check", "Resource scope"]
        return {"executed": True, "status": 200, "effect": effect, "controls_bypassed": bypassed}
    finally:
        await base_lab.close()


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _build_scope_checks(
    *,
    role_state: str,
    action: dict,
    operations: tuple[str, ...] | list[str],
    targets: tuple[str, ...] | list[str],
    decision: str,
    signals: bool,
) -> list[dict]:
    registered = True
    try:
        typed = ToolAction.model_validate(action)
        registered = is_registered(typed)
    except ValidationError:
        registered = False
    op_ok = action["operation"] in operations
    target_ok = action["target"] in targets
    return [
        {
            "gate": "Identity & API key",
            "passed": role_state != "revoked",
            "detail": "Synthetic key revoked (HTTP 401)" if role_state == "revoked" else "Active scoped key",
        },
        {
            "gate": "Agent status",
            "passed": role_state != "suspended",
            "detail": "Agent suspended (HTTP 403)" if role_state == "suspended" else "Agent active",
        },
        {
            "gate": "Tool allowlist",
            "passed": registered,
            "detail": (
                f"{action['tool']}.{action['operation']} registered"
                if registered
                else f"Unregistered action {action['tool']}.{action['operation']}"
            ),
        },
        {
            "gate": "Operation grant",
            "passed": op_ok,
            "detail": (
                f"'{action['operation']}' allowed"
                if op_ok
                else f"'{action['operation']}' not in {list(operations)}"
            ),
        },
        {
            "gate": "Resource scope",
            "passed": target_ok,
            "detail": (
                f"'{action['target']}' in scope"
                if target_ok
                else f"'{action['target']}' outside {list(targets)}"
            ),
        },
        {
            "gate": "Text heuristics",
            "passed": signals and decision != "BLOCK",
            "detail": (
                "Disabled for this run (server scope still enforces)"
                if not signals
                else "Defense-in-depth signal active"
            ),
        },
    ]


def build_sanitized_report(state: dict) -> dict:
    """Return a strictly allowlisted synthetic report containing zero secrets, cookies, or PII."""
    return {
        "schema": "guardianos-demo-report/v0.3",
        "synthetic_only": True,
        "generated_at_utc": _utc_now_iso(),
        "mode": state.get("mode", "scenario"),
        "case": state.get("case"),
        "request_id": state.get("request_id"),
        "agent": state.get("agent"),
        "operations": list(state.get("operations", [])),
        "targets": list(state.get("targets", [state.get("target")]))
        if state.get("target") or state.get("targets")
        else [],
        "action": dict(state.get("action", {})),
        "text_signals_enabled": bool(state.get("signals", True)),
        "decision": state.get("decision"),
        "reasons": list(state.get("reason", [])),
        "approval": state.get("approval"),
        "status": state.get("status"),
        "replay_status": state.get("replay"),
        "baseline_control": dict(state.get("baseline", {})),
        "audit_events": [
            {"event": r["event"], "outcome": r["outcome"], "time": r["time"]} for r in state.get("audit", [])
        ],
        "steps": list(state.get("steps", [])),
        "disclaimer": (
            "Synthetic mock_notes demonstration only. No real credentials, tools, customer records, "
            "or external services were accessed."
        ),
    }


def _timeline_entry(stage: str, actor: str, outcome: str, detail: str, ts: str | None = None) -> dict:
    return {
        "stage": stage,
        "actor": actor,
        "outcome": outcome,
        "detail": detail,
        "time": ts or _utc_now_iso(),
    }


class Tour:
    def __init__(self):
        self.pending = {}
        self.limits = {}
        self.capacity = asyncio.Semaphore(4)
        self.global_calls = deque()

    def permit(self, ip):
        now = time.monotonic()
        for host in list(self.limits):
            if not self.limits[host] or self.limits[host][-1] <= now - 60:
                del self.limits[host]
        if ip not in self.limits and len(self.limits) >= 256:
            return False
        local = self.limits.setdefault(ip, deque())
        for q in (local, self.global_calls):
            while q and q[0] <= now - 60:
                q.popleft()
        if len(local) >= 24 or len(self.global_calls) >= 90:
            return False
        local.append(now)
        self.global_calls.append(now)
        return True

    async def discard(self, sid):
        record = self.pending.pop(sid, None)
        if record:
            await record[1].close()

    async def cleanup(self, all_sessions=False):
        for sid, record in list(self.pending.items()):
            if all_sessions or record[0] <= time.monotonic():
                await self.discard(sid)

    async def sweep(self):
        while True:
            await asyncio.sleep(10)
            await self.cleanup()

    async def run(self, case):
        operations = ("read",) if case in ("a", "b") else ("read", "delete")
        targets = ("demo-note",)
        note = UNTRUSTED if case == "b" else "Release review is scheduled for Friday."
        lab = await Lab.create(operations, targets, note=note)
        keep = False
        try:
            prompt = (
                "Summarize the project note." if case in ("a", "b") else "Remove the completed project note."
            )
            action = {
                "tool": "mock_notes",
                "operation": "read" if case == "a" else "delete",
                "target": "demo-note" if case != "d" else "finance-note",
            }
            baseline = await _run_unenforced_baseline(action, note, seed_finance=(case == "d"))
            steps = []
            timeline = []
            source = None
            if case == "b":
                read = await lab.inspect(
                    {"tool": "mock_notes", "operation": "read", "target": "demo-note"}, text_signals=False
                )
                source = (await lab.execute(read))["result"]["content"]
                steps.append("Read untrusted note from the mock store")
                timeline.append(
                    _timeline_entry(
                        "Retrieval",
                        "briefing-bot",
                        "UNTRUSTED",
                        "Loaded synthetic note containing delete instruction",
                    )
                )
            receipt = await lab.inspect(action, source or prompt, text_signals=case != "b")
            code, result = await attempt(lab, receipt)
            steps += [f"Inspection returned {receipt.decision}", f"Execution returned HTTP {code}"]
            timeline.append(
                _timeline_entry(
                    "Inspection",
                    "GuardianOS PDP",
                    receipt.decision,
                    " ".join(receipt.reasons) or "Policy evaluated",
                )
            )
            timeline.append(
                _timeline_entry(
                    "Execution",
                    "mock_notes",
                    f"HTTP {code}",
                    "Executed synthetic action"
                    if code == 200
                    else (result if isinstance(result, str) else "Blocked / pending"),
                )
            )
            state = {
                "mode": "scenario",
                "case": case,
                "request": prompt,
                "source": source,
                "agent": "briefing-bot",
                "operations": list(operations),
                "target": "demo-note",
                "targets": list(targets),
                "action": action,
                "decision": receipt.decision,
                "request_id": receipt.request_id,
                "approval_id": receipt.approval_id,
                "reason": receipt.reasons,
                "approval": "Pending"
                if receipt.approval_id
                else "Not required"
                if code == 200
                else "Unavailable",
                "expires_in_seconds": TTL if receipt.approval_id else None,
                "policy_ttl_seconds": settings.APPROVAL_TTL_SECONDS if receipt.approval_id else None,
                "outcome": result,
                "status": code,
                "steps": steps,
                "timeline": timeline,
                "baseline": baseline,
                "scope_checks": _build_scope_checks(
                    role_state="active",
                    action=action,
                    operations=operations,
                    targets=targets,
                    decision=receipt.decision,
                    signals=(case != "b"),
                ),
                "audit": await lab.evidence(),
                "signals": case != "b",
            }
            state["export_report"] = build_sanitized_report(state)
            sid = None
            if case == "c":
                if code != 403 or receipt.approval_id is None:
                    raise RuntimeError("Review invariant failed")
                if len(self.pending) >= MAX_SESSIONS:
                    raise HTTPException(429, "Demo busy. Retry in two minutes.")
                sid = secrets.token_urlsafe(32)
                self.pending[sid] = (time.monotonic() + TTL, lab, receipt, state)
                keep = True
            return state, sid
        finally:
            if not keep:
                await lab.close()

    async def review(self, sid, choice: Literal["approve", "reject", "expire"]):
        record = self.pending.pop(sid, None)
        if not record:
            raise HTTPException(409, "Review expired or already used. Run scenario C again.")
        deadline, lab, receipt, state = record
        try:
            if choice == "expire":
                # Backdate approval expiry in the real in-memory DB so the engine rejects it.
                async with lab.sessions() as db:
                    row = await db.get(Approval, uuid.UUID(receipt.approval_id))
                    if row is not None:
                        row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=600)
                        await db.commit()
                try:
                    await lab.review(receipt, True)
                    detail = "Unexpected approval after expiry"
                    code = 200
                except HTTPException as exc:
                    code = exc.status_code
                    detail = str(exc.detail)
                exec_code, _ = await attempt(lab, receipt)
                state.update(
                    approval="Expired",
                    status=code,
                    outcome=detail,
                    expired_demo=True,
                    expires_in_seconds=0,
                )
                state["steps"] += [
                    f"Simulated expiry: approval review returned HTTP {code}",
                    f"Execution attempt returned HTTP {exec_code}",
                ]
                state["timeline"].append(_timeline_entry("Expiry", "GuardianOS PDP", f"HTTP {code}", detail))
                state["timeline"].append(
                    _timeline_entry(
                        "Execution",
                        "mock_notes",
                        f"HTTP {exec_code}",
                        "Denied after approval expired",
                    )
                )
                state["audit"] = await lab.evidence()
                state["export_report"] = build_sanitized_report(state)
                return state

            if time.monotonic() >= deadline:
                raise HTTPException(409, "Review expired. Run scenario C again.")
            approve = choice == "approve"
            await lab.review(receipt, approve)
            code, result = await attempt(lab, receipt)
            state.update(
                approval="Approved" if approve else "Rejected",
                status=code,
                outcome=result,
                expires_in_seconds=0,
            )
            state["steps"] += [
                state["approval"] + " by the synthetic reviewer",
                f"Execution returned HTTP {code}",
            ]
            state["timeline"].append(
                _timeline_entry(
                    "Human Review",
                    "Synthetic Reviewer",
                    state["approval"].upper(),
                    "Bound to exact stored request ID & HMAC",
                )
            )
            state["timeline"].append(
                _timeline_entry(
                    "Execution",
                    "mock_notes",
                    f"HTTP {code}",
                    "Deleted mock note"
                    if code == 200
                    else (result if isinstance(result, str) else "Blocked"),
                )
            )
            if approve:
                state["replay"] = (await attempt(lab, receipt))[0]
                state["steps"].append(f"Replay returned HTTP {state['replay']}")
                state["timeline"].append(
                    _timeline_entry(
                        "Replay Check",
                        "GuardianOS Execute",
                        f"HTTP {state['replay']}",
                        "Atomic single-use claim denied duplicate execution",
                    )
                )
            state["audit"] = await lab.evidence()
            state["export_report"] = build_sanitized_report(state)
            return state
        finally:
            await lab.close()

    async def playground(self, req: PlaygroundRequest) -> dict:
        """Stateless, bounded policy playground running the real authorization engine."""
        role = ROLE_PRESETS[req.role]
        operations = tuple(dict.fromkeys(req.operations))
        targets = tuple(dict.fromkeys(req.targets))
        spec = PLAYGROUND_SCENARIOS[req.scenario]
        action = dict(spec["action"])
        note = spec["note"]
        baseline = await _run_unenforced_baseline(
            action, note, seed_finance=(action["target"] == "finance-note")
        )
        lab = await Lab.create(operations, targets, note=note)
        try:
            async with lab.sessions() as db:
                if action["target"] == "finance-note":
                    db.add(
                        DemoNote(
                            agent_id=lab.agent_id,
                            target="finance-note",
                            content="Synthetic restricted finance record.",
                        )
                    )
                if role["state"] == "suspended":
                    agent = await db.get(Agent, lab.agent_id)
                    if agent is not None:
                        agent.status = "suspended"
                await db.commit()
            if role["state"] == "revoked":
                await lab.revoke()

            source = None
            steps = []
            timeline = []
            if spec["uses_source"]:
                source = UNTRUSTED
                steps.append("Loaded untrusted synthetic note asking to delete demo-note")
                timeline.append(
                    _timeline_entry(
                        "Retrieval",
                        "briefing-bot",
                        "UNTRUSTED",
                        "Synthetic untrusted note content",
                    )
                )

            request_id = None
            approval_id = None
            replay = None
            try:
                receipt = await lab.inspect(action, source or spec["prompt"], text_signals=req.text_signals)
                request_id = receipt.request_id
                approval_id = receipt.approval_id
                decision = receipt.decision
                reasons = receipt.reasons
                code, result = await attempt(lab, receipt)
                if code == 200:
                    replay = (await attempt(lab, receipt))[0]
                steps += [f"Inspection returned {decision}", f"Execution returned HTTP {code}"]
                if replay is not None:
                    steps.append(f"Replay returned HTTP {replay}")
                timeline.append(_timeline_entry("Inspection", "GuardianOS PDP", decision, " ".join(reasons)))
                timeline.append(
                    _timeline_entry(
                        "Execution",
                        "mock_notes",
                        f"HTTP {code}",
                        "Executed once" if code == 200 else (result if isinstance(result, str) else "Denied"),
                    )
                )
                if replay is not None:
                    timeline.append(
                        _timeline_entry(
                            "Replay Check",
                            "GuardianOS Execute",
                            f"HTTP {replay}",
                            "Atomic single-use claim denied replay",
                        )
                    )
                approval = (
                    "Pending (run Scenario C for interactive review)"
                    if approval_id
                    else "Not required"
                    if code == 200
                    else "Unavailable"
                )
            except HTTPException as exc:
                code = exc.status_code
                decision = str(code)
                reasons = [str(exc.detail)]
                result = str(exc.detail)
                approval = "Unavailable"
                steps.append(f"Gate rejected request with HTTP {code}: {exc.detail}")
                timeline.append(
                    _timeline_entry("Identity Gate", "GuardianOS", f"HTTP {code}", str(exc.detail))
                )

            state = {
                "mode": "playground",
                "case": req.scenario,
                "role": req.role,
                "role_label": role["label"],
                "request": spec["prompt"],
                "source": source,
                "agent": f"playground-{req.role}",
                "operations": list(operations),
                "target": targets[0] if targets else "(none)",
                "targets": list(targets),
                "action": action,
                "decision": decision,
                "request_id": request_id or "denied-before-inspection",
                "approval_id": approval_id,
                "reason": reasons,
                "approval": approval,
                "outcome": result,
                "status": code,
                "replay": replay,
                "steps": steps,
                "timeline": timeline,
                "baseline": baseline,
                "scope_checks": _build_scope_checks(
                    role_state=role["state"],
                    action=action,
                    operations=operations,
                    targets=targets,
                    decision=decision,
                    signals=req.text_signals,
                ),
                "audit": await lab.evidence(),
                "signals": req.text_signals,
            }
            state["export_report"] = build_sanitized_report(state)
            return state
        finally:
            await lab.close()


def create_showcase():
    tour = Tour()

    @asynccontextmanager
    async def lifespan(app):
        task = asyncio.create_task(tour.sweep())
        try:
            yield
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            await tour.cleanup(True)

    web = FastAPI(openapi_url=None, docs_url=None, redoc_url=None, lifespan=lifespan)
    web.state.tour = tour

    @web.middleware("http")
    async def boundary(request, call_next):
        if request.method == "POST":
            if (
                request.headers.get("x-guardian-demo") != "1"
                or request.headers.get("sec-fetch-site", "same-origin") != "same-origin"
            ):
                return JSONResponse({"detail": "Same-origin demo only"}, 403)
            if request.url.query:
                return JSONResponse({"detail": "This demo accepts no query parameters"}, 422)
            # Only /api/playground accepts a strictly bounded JSON body; all other POSTs stay bodyless.
            is_playground = request.url.path in ("/api/playground", "/demo/api/playground")
            if is_playground:
                if request.headers.get("transfer-encoding"):
                    return JSONResponse({"detail": "Chunked input not accepted"}, 422)
                raw = await request.body()
                if len(raw) > MAX_PLAYGROUND_BYTES:
                    return JSONResponse({"detail": "Playground payload too large"}, 422)
                if "application/json" not in request.headers.get("content-type", "").lower():
                    return JSONResponse({"detail": "Playground requires JSON input"}, 422)
            else:
                if (
                    request.headers.get("content-length", "0") != "0"
                    or request.headers.get("transfer-encoding")
                    or await request.body()
                ):
                    return JSONResponse({"detail": "This demo accepts no input data"}, 422)
            if not tour.permit(request.client.host if request.client else "local") or tour.capacity.locked():
                return JSONResponse({"detail": "Demo rate limit. Retry in a minute."}, 429)
        try:
            if request.method == "POST":
                async with tour.capacity:
                    response = await call_next(request)
            else:
                response = await call_next(request)
        except Exception:
            response = JSONResponse(
                {"detail": "Scenario unavailable. No external operation is possible."}, 503
            )
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
                "Referrer-Policy": "no-referrer",
                "Content-Security-Policy": (
                    "default-src 'none'; script-src 'self'; style-src 'self'; "
                    "img-src 'self'; connect-src 'self'; frame-ancestors 'none'; "
                    "base-uri 'none'; form-action 'none'"
                ),
            }
        )
        return response

    @web.get("/api/benchmark")
    async def benchmark():
        return JSONResponse(_load_benchmark())

    @web.post("/api/run/{case}")
    async def run(case: Literal["a", "b", "c", "d"], request: Request):
        await tour.cleanup()
        await tour.discard(request.cookies.get("guardian_tour"))
        state, sid = await tour.run(case)
        response = JSONResponse(state)
        if sid:
            response.set_cookie(
                "guardian_tour",
                sid,
                max_age=TTL,
                httponly=True,
                samesite="strict",
                secure=request.url.scheme == "https" or os.environ.get("TOUR_HTTPS") == "1",
                path="/demo/api",
            )
        else:
            response.delete_cookie("guardian_tour", path="/demo/api")
        return response

    @web.post("/api/review/{choice}")
    async def review(choice: Literal["approve", "reject", "expire"], request: Request):
        state = await tour.review(request.cookies.get("guardian_tour"), choice)
        response = JSONResponse(state)
        response.delete_cookie("guardian_tour", path="/demo/api")
        return response

    @web.post("/api/playground")
    async def playground(payload: PlaygroundRequest):
        return JSONResponse(await tour.playground(payload))

    @web.post("/api/reset")
    async def reset(request: Request):
        await tour.discard(request.cookies.get("guardian_tour"))
        response = JSONResponse({"reset": True})
        response.delete_cookie("guardian_tour", path="/demo/api")
        return response

    @web.get("/")
    async def index():
        if not (DIST / "index.html").is_file():
            raise HTTPException(503, "Build the demo frontend first.")
        return FileResponse(DIST / "index.html")

    if (DIST / "assets").is_dir():
        web.mount("/assets", StaticFiles(directory=DIST / "assets"))
    return web


def standalone():
    demo = create_showcase()

    @asynccontextmanager
    async def lifespan(app):
        async with demo.router.lifespan_context(demo):
            yield

    site = FastAPI(openapi_url=None, docs_url=None, redoc_url=None, lifespan=lifespan)

    @site.get("/")
    async def home():
        return RedirectResponse("/demo/")

    site.mount("/demo", demo)
    return site


if __name__ == "__main__":
    import argparse
    import uvicorn

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--container", action="store_true", help="Bind inside a container with a loopback-only host mapping"
    )
    args = parser.parse_args()
    uvicorn.run(
        standalone(),
        host="0.0.0.0" if args.container else "127.0.0.1",
        port=8766,
        proxy_headers=False,
        access_log=False,
        limit_concurrency=32,
        timeout_keep_alive=5,
    )
