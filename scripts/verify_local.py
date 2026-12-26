"""Serve the compiled app on a private loopback port and verify a disposable installation."""

import asyncio
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile

import uvicorn

from scripts.live_smoke import verify


async def exercise(email, password):
    # Import only after isolating configuration from the operator's database.
    from app.main import app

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
                        raise RuntimeError("Local server failed to start")
                    await asyncio.sleep(0.05)
            await asyncio.to_thread(verify, f"http://127.0.0.1:{port}", email, password)
        finally:
            server.should_exit = True
            await task


def main():
    if not Path("frontend/dist/index.html").is_file():
        raise SystemExit("Build the frontend first with npm --prefix frontend run build.")
    with tempfile.TemporaryDirectory(prefix="guardianos-http-") as temp:
        email = "demo@example.com"
        password = secrets.token_urlsafe(24)
        os.environ.update(
            DATABASE_URL="sqlite+aiosqlite:///" + (Path(temp) / "demo.db").as_posix(),
            JWT_SECRET_KEY=secrets.token_urlsafe(48),
            ENABLE_REGISTRATION="false",
            APPROVAL_TTL_SECONDS="300",
        )
        env = {**os.environ, "GUARDIANOS_ADMIN_EMAIL": email, "GUARDIANOS_ADMIN_PASSWORD": password}
        for command in ("init-db", "create-admin", "seed-demo"):
            subprocess.run([sys.executable, "-m", "app.cli", command], env=env, check=True)
        asyncio.run(exercise(email, password))
    print("Server stopped and disposable database removed.")


if __name__ == "__main__":
    main()
