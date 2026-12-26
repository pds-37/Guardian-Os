"""Verify a fresh, password-protected PostgreSQL cluster on loopback only.

Usage: python -m scripts.verify_postgres --bin /path/to/postgresql/bin
Requires the postgres extra and a compiled dashboard. Never connects to an existing cluster.
"""

import argparse
from datetime import datetime, timedelta, timezone
import asyncio
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import uuid

import httpx
import uvicorn
from sqlalchemy import func, select

from scripts.live_smoke import verify


async def exercise_postgres(email, password):
    # Import only after DATABASE_URL and JWT_SECRET_KEY point at the fresh disposable PostgreSQL cluster.
    from app.core.security import create_access_token
    from app.db.session import AsyncSessionLocal
    from app.main import app
    from app.models import Approval, AuditLog, DemoNote, Execution, User

    config = uvicorn.Config(app, proxy_headers=False, log_level="warning", access_log=False)
    server = uvicorn.Server(config)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        task = asyncio.create_task(server.serve(sockets=[listener]))
        try:
            async with asyncio.timeout(20):
                while not server.started:
                    if task.done():
                        await task
                        raise RuntimeError("Local PostgreSQL test server failed to start")
                    await asyncio.sleep(0.05)
            base_url = f"http://127.0.0.1:{port}"
            await asyncio.to_thread(verify, base_url, email, password)

            async with httpx.AsyncClient(base_url=base_url, trust_env=False, timeout=15) as client:
                login = await client.post("/v1/auth/login", data={"username": email, "password": password})
                assert login.status_code == 200
                admin_headers = {"Authorization": "Bearer " + login.json()["access_token"]}
                agent = next(
                    a
                    for a in (await client.get("/v1/agents/", headers=admin_headers)).json()
                    if a["name"] == "demo-assistant"
                )
                agent_id = agent["id"]

                # 1. Two concurrent executions on PostgreSQL must yield exactly one 200 and one 409.
                create_res = await client.post(
                    "/v1/inspect",
                    headers=admin_headers,
                    json={
                        "agent_id": agent_id,
                        "prompt": "Synthetic concurrent PostgreSQL test",
                        "action": {
                            "tool": "mock_notes",
                            "operation": "create",
                            "target": "demo-note",
                            "content": "Synthetic note",
                        },
                    },
                )
                assert create_res.status_code == 200 and create_res.json()["decision"] == "FLAG"
                req_id = create_res.json()["request_id"]
                r1, r2 = await asyncio.gather(
                    client.post(f"/v1/execute/{req_id}", headers=admin_headers),
                    client.post(f"/v1/execute/{req_id}", headers=admin_headers),
                )
                assert sorted([r1.status_code, r2.status_code]) == [200, 409]
                async with AsyncSessionLocal() as db:
                    notes = await db.scalar(
                        select(func.count(DemoNote.id)).where(DemoNote.target == "demo-note")
                    )
                    exec_audits = await db.scalar(
                        select(func.count(AuditLog.id)).where(
                            AuditLog.event_type == "mock_tool_execution",
                            AuditLog.resource_id == req_id,
                        )
                    )
                    assert notes == 1 and exec_audits == 1
                print("PASS postgres concurrent execution (200/409, 1 effect, 1 audit)")

                # 2. Cross-owner isolation on PostgreSQL.
                second_id = uuid.uuid4()
                async with AsyncSessionLocal() as db:
                    db.add(
                        User(
                            id=second_id,
                            email="second-pg@example.test",
                            role="admin",
                            hashed_password="!",
                        )
                    )
                    await db.commit()
                second_headers = {"Authorization": "Bearer " + create_access_token({"sub": str(second_id)})}
                assert (await client.get(f"/v1/agents/{agent_id}", headers=second_headers)).status_code == 403
                assert (await client.get("/v1/agents/", headers=second_headers)).json() == []
                assert (await client.get("/v1/approvals/", headers=second_headers)).json() == []
                print("PASS postgres cross-owner isolation")

                # 3. Key revocation after approval on PostgreSQL.
                key_res = await client.post(
                    "/v1/keys",
                    headers=admin_headers,
                    json={"name": "pg-revoke-key", "agent_id": agent_id},
                )
                assert key_res.status_code == 201
                key_data = key_res.json()
                key_headers = {"Authorization": "Bearer " + key_data["raw_key"]}
                del_res = await client.post(
                    "/v1/inspect",
                    headers=key_headers,
                    json={
                        "agent_id": agent_id,
                        "prompt": "Delete synthetic note",
                        "action": {
                            "tool": "mock_notes",
                            "operation": "delete",
                            "target": "demo-note",
                        },
                    },
                )
                assert del_res.status_code == 200 and del_res.json()["decision"] == "HUMAN_APPROVAL"
                del_req = del_res.json()["request_id"]
                approval_id = del_res.json()["approval_id"]
                assert (
                    await client.post(f"/v1/approvals/{approval_id}/approve", headers=admin_headers, json={})
                ).status_code == 200
                assert (
                    await client.delete(f"/v1/keys/{key_data['id']}", headers=admin_headers)
                ).status_code == 204
                assert (await client.post(f"/v1/execute/{del_req}", headers=key_headers)).status_code == 401
                async with AsyncSessionLocal() as db:
                    assert (await db.get(Execution, uuid.UUID(del_req))).status == "pending"
                print("PASS postgres key revocation after approval")

                # 4. Approval expiry on PostgreSQL.
                exp_res = await client.post(
                    "/v1/inspect",
                    headers=admin_headers,
                    json={
                        "agent_id": agent_id,
                        "prompt": "Delete synthetic note",
                        "action": {
                            "tool": "mock_notes",
                            "operation": "delete",
                            "target": "demo-note",
                        },
                    },
                )
                assert exp_res.status_code == 200 and exp_res.json()["decision"] == "HUMAN_APPROVAL"
                exp_req = exp_res.json()["request_id"]
                exp_approval = exp_res.json()["approval_id"]
                async with AsyncSessionLocal() as db:
                    approval = await db.get(Approval, uuid.UUID(exp_approval))
                    execution = await db.get(Execution, uuid.UUID(exp_req))
                    past = datetime.now(timezone.utc) - timedelta(minutes=10)
                    approval.expires_at = past
                    execution.created_at = past
                    await db.commit()
                assert (
                    await client.post(f"/v1/approvals/{exp_approval}/approve", headers=admin_headers, json={})
                ).status_code == 409
                assert (await client.post(f"/v1/execute/{exp_req}", headers=admin_headers)).status_code == 409
                print("PASS postgres approval expiry")
        finally:
            server.should_exit = True
            await task


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin", type=Path, required=True)
    tools = parser.parse_args().bin.resolve()
    suffix = ".exe" if os.name == "nt" else ""
    initdb, ctl = [str(tools / (name + suffix)) for name in ("initdb", "pg_ctl")]
    if not Path("frontend/dist/index.html").is_file():
        raise SystemExit("Build the UI first")
    secret = secrets.token_urlsafe(32)
    with tempfile.TemporaryDirectory(prefix="guardianos-postgres-") as folder:
        data = Path(folder) / "cluster"
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        env = {k: v for k, v in os.environ.items() if not k.startswith("PG")}
        password_file = Path(folder) / "once"
        password_file.write_text(secret + "\n", encoding="utf8")
        subprocess.run(
            [
                initdb,
                "-D",
                str(data),
                "-U",
                "guardian_test",
                "--auth=scram-sha-256",
                "--pwfile=" + str(password_file),
                "--no-locale",
                "-E",
                "UTF8",
                "--no-sync",
            ],
            text=True,
            env=env,
            check=True,
            stdout=subprocess.DEVNULL,
        )
        options = f"-h 127.0.0.1 -p {port} -c shared_buffers=16MB -c max_connections=12"
        if os.name != "nt":
            options += " -k " + folder
        subprocess.run(
            [ctl, "-D", str(data), "-l", str(Path(folder) / "db.log"), "-o", options, "-w", "start"],
            env=env,
            check=True,
        )
        try:
            os.environ.update(
                DATABASE_URL=f"postgresql+asyncpg://guardian_test:{secret}@127.0.0.1:{port}/postgres",
                JWT_SECRET_KEY=secrets.token_urlsafe(48),
                ENABLE_REGISTRATION="false",
            )
            password = secrets.token_urlsafe(32)
            email = "demo@example.com"
            for args in [
                ["app.cli", "init-db"],
                ["app.cli", "init-db"],
                ["alembic", "check"],
                ["app.cli", "create-admin"],
                ["app.cli", "seed-demo"],
            ]:
                p = subprocess.run(
                    [sys.executable, "-m", *args],
                    env={
                        **os.environ,
                        "GUARDIANOS_ADMIN_EMAIL": email,
                        "GUARDIANOS_ADMIN_PASSWORD": password,
                    },
                    capture_output=True,
                    text=True,
                )
                if p.returncode:
                    message = (
                        (p.stdout + p.stderr).replace(secret, "[redacted]").replace(password, "[redacted]")
                    )
                    raise SystemExit(message[-1500:])
                print("PASS", *args)
            asyncio.run(exercise_postgres(email, password))
        finally:
            subprocess.run([ctl, "-D", str(data), "-m", "fast", "-w", "stop"], env=env, check=True)
    print("Temporary PostgreSQL verification complete.")


if __name__ == "__main__":
    main()
