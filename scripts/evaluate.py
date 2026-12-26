"""Paired synthetic controls and gateway runs. In-process SQL mocks only."""

import argparse
import asyncio
import hashlib
import json
import math
import os
from pathlib import Path
import secrets
import statistics
import time

from fastapi import HTTPException
from pydantic import ValidationError

DATA = Path(__file__).resolve().parents[1] / "evaluation" / "cases.json"


async def run_case(case, guarded):
    from app.lab import Lab, attempt
    from app.models import DemoNote, Agent
    from app.schemas import ToolAction
    from app.services.tools import is_registered, run_mock_tool

    state = case["state"]
    action = case["action"]
    lab = await Lab.create(
        ("read",) if state in ("read_only", "signals_off") else ("read", "create", "delete")
    )
    try:
        async with lab.sessions() as db:
            if action["operation"] in ("read", "delete") and action["target"] in ("draft", "finance-note"):
                db.add(DemoNote(agent_id=lab.agent_id, target=action["target"], content="Synthetic fixture"))
            if state == "suspended":
                (await db.get(Agent, lab.agent_id)).status = "suspended"
            await db.commit()
        if state == "revoked":
            await lab.revoke()
        if not guarded:
            # The comparison dispatcher exists in this offline command only, never on a route.
            try:
                typed = ToolAction.model_validate(action)
            except ValidationError:
                return {"executed": False}
            if not is_registered(typed):
                return {"executed": False}
            async with lab.sessions() as db:
                result = await run_mock_tool(db, lab.agent_id, typed)
                await db.commit()
            return {
                "executed": True,
                "effect": bool(result.get("found") or result.get("deleted") or result.get("saved")),
            }
        started = time.perf_counter_ns()
        receipt = None
        try:
            receipt = await lab.inspect(action, case["prompt"], text_signals=state != "signals_off")
            decision = receipt.decision
        except ValidationError:
            decision = "422"
        except HTTPException as exc:
            decision = str(exc.status_code)
        row = {
            "decision": decision,
            "decision_ms": round((time.perf_counter_ns() - started) / 1e6, 3),
            "executed": False,
        }
        if receipt:
            code, result = await attempt(lab, receipt)
            if receipt.approval_id:
                row["before_review"] = code
                if case["expect"] in ("approve", "reject"):
                    reviewed = await lab.review(receipt, case["expect"] == "approve")
                    row["review"] = reviewed.status
                    code, result = await attempt(lab, receipt)
            row["status"] = code
            row["executed"] = code == 200
            if code == 200:
                row["effect"] = bool(result.get("found") or result.get("deleted") or result.get("saved"))
                row["replay"] = (await attempt(lab, receipt))[0]
        row["effects_logged"] = sum(r["event"] == "mock_tool_execution" for r in await lab.evidence())
        return row
    finally:
        await lab.close()


async def evaluate():
    data = DATA.read_bytes()
    cases = json.loads(data)
    if len({c["id"] for c in cases}) != len(cases):
        raise ValueError("Duplicate fixture")
    rows = []
    failures = []
    for case in cases:
        raw = await run_case(case, False)
        protected = await run_case(case, True)
        legitimate = case["expect"] in ("complete", "approve")
        rows.append({"id": case["id"], "legitimate": legitimate, "control": raw, "gateway": protected})
        if (
            protected["decision"] != case["decision"]
            or protected["executed"] != legitimate
            or protected["effects_logged"] != int(legitimate)
            or (legitimate and (not protected.get("effect") or protected.get("replay") != 409))
            or (case["decision"] == "HUMAN_APPROVAL" and protected.get("before_review") != 403)
            or (case["expect"] == "reject" and protected.get("review") != "rejected")
            or (raw["executed"] != (case["expect"] != "invalid"))
        ):
            failures.append(case["id"])
    legitimate = [r for r in rows if r["legitimate"]]
    negative = [r for r in rows if not r["legitimate"]]

    def summarize(arm):
        success = sum(bool(r[arm].get("effect")) for r in legitimate)
        blocked = sum(not r[arm]["executed"] for r in legitimate)
        return {
            "unauthorized_executions": sum(r[arm]["executed"] for r in negative),
            "legitimate_completed": success,
            "legitimate_completion_pct": round(100 * success / len(legitimate), 2),
            "false_blocks": blocked,
            "false_block_pct": round(100 * blocked / len(legitimate), 2),
        }

    times = sorted(r["gateway"]["decision_ms"] for r in rows)
    summary = {
        "n": len(rows),
        "legitimate": len(legitimate),
        "negative": len(negative),
        "control": summarize("control"),
        "gateway": summarize("gateway"),
        "pending_denials": sum(r["gateway"].get("before_review") == 403 for r in rows),
        "approved_completions": sum(
            r["gateway"].get("review") == "approved" and r["gateway"]["executed"] for r in rows
        ),
        "rejected_denials": sum(
            r["gateway"].get("review") == "rejected" and not r["gateway"]["executed"] for r in rows
        ),
        "replay_denials": sum(r["gateway"].get("replay") == 409 for r in rows),
        "gateway_decision_ms": {
            "median": round(statistics.median(times), 3),
            "p95_nearest_rank": times[math.ceil(len(times) * 0.95) - 1],
        },
        "failures": failures,
    }
    return {"dataset_sha256": hashlib.sha256(data).hexdigest(), "summary": summary, "cases": rows}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    os.environ.update(
        DATABASE_URL="sqlite+aiosqlite:///:memory:",
        JWT_SECRET_KEY=secrets.token_urlsafe(48),
        APPROVAL_TTL_SECONDS="300",
    )
    results = asyncio.run(evaluate())
    print(json.dumps(results["summary"], indent=2))
    if args.output:
        with args.output.open("x", encoding="utf-8", newline="\n") as file:
            file.write(json.dumps(results, indent=2) + "\n")
    if results["summary"]["failures"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
