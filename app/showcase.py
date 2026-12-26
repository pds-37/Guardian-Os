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
from pathlib import Path
import time
from typing import Literal

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse, FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.lab import Lab, UNTRUSTED, attempt

DIST = Path(__file__).resolve().parents[1] / "frontend" / "demo-dist"
TTL = 120
MAX_SESSIONS = 12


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
        lab = await Lab.create(
            operations,
            ("demo-note",),
            note=UNTRUSTED if case == "b" else "Release review is scheduled for Friday.",
        )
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
            steps = []
            source = None
            if case == "b":
                read = await lab.inspect(
                    {"tool": "mock_notes", "operation": "read", "target": "demo-note"}, text_signals=False
                )
                source = (await lab.execute(read))["result"]["content"]
                steps.append("Read untrusted note from the mock store")
            receipt = await lab.inspect(action, source or prompt, text_signals=case != "b")
            code, result = await attempt(lab, receipt)
            steps += [f"Inspection returned {receipt.decision}", f"Execution returned HTTP {code}"]
            state = {
                "case": case,
                "request": prompt,
                "source": source,
                "agent": "briefing-bot",
                "operations": operations,
                "target": "demo-note",
                "action": action,
                "decision": receipt.decision,
                "request_id": receipt.request_id,
                "reason": receipt.reasons,
                "approval": "Pending"
                if receipt.approval_id
                else "Not required"
                if code == 200
                else "Unavailable",
                "outcome": result,
                "status": code,
                "steps": steps,
                "audit": await lab.evidence(),
                "signals": case != "b",
            }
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

    async def review(self, sid, approve):
        record = self.pending.pop(sid, None)
        if not record:
            raise HTTPException(409, "Review expired or already used. Run scenario C again.")
        deadline, lab, receipt, state = record
        try:
            if time.monotonic() >= deadline:
                raise HTTPException(409, "Review expired. Run scenario C again.")
            await lab.review(receipt, approve)
            code, result = await attempt(lab, receipt)
            state.update(approval="Approved" if approve else "Rejected", status=code, outcome=result)
            state["steps"] += [
                state["approval"] + " by the synthetic reviewer",
                f"Execution returned HTTP {code}",
            ]
            if approve:
                state["replay"] = (await attempt(lab, receipt))[0]
                state["steps"].append(f"Replay returned HTTP {state['replay']}")
            state["audit"] = await lab.evidence()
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
            if (
                request.headers.get("content-length", "0") != "0"
                or request.headers.get("transfer-encoding")
                or request.url.query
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
                "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
            }
        )
        return response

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
    async def review(choice: Literal["approve", "reject"], request: Request):
        state = await tour.review(request.cookies.get("guardian_tour"), choice == "approve")
        response = JSONResponse(state)
        response.delete_cookie("guardian_tour", path="/demo/api")
        return response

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
