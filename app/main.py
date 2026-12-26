import asyncio
from contextlib import asynccontextmanager
import logging
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import require_admin
from app.core.config import settings
from app.db.session import engine
from app.models import User

from app.api.v1.endpoints import (
    agent,
    agents,
    approvals,
    audit,
    auth,
    execute,
    graph,
    inspect,
    keys,
    memory,
    metrics,
    ops,
    policy,
    threats,
)

from app.showcase import create_showcase

showcase = create_showcase()

logger = logging.getLogger("guardianos")


@asynccontextmanager
async def lifespan(app):
    async with engine.connect() as connection:
        await connection.execute(select(User.id).limit(1))
    async with showcase.router.lifespan_context(showcase):
        yield
    await engine.dispose()


app = FastAPI(
    title="GuardianOS",
    version="0.2.0",
    docs_url=None,
    redoc_url=None,
    description="AI agent policy gateway with a controlled mock tool demo",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    # Pydantic's default errors can echo passwords, tokens and original prompts.
    return JSONResponse(
        status_code=422,
        content={"detail": "Invalid request. Check the required fields, types and limits."},
    )


@app.exception_handler(SQLAlchemyError)
async def database_error(request, exc):
    logger.error("Database operation failed (%s)", type(exc).__name__)
    return JSONResponse(status_code=503, content={"detail": "Persistence unavailable; action denied"})


@app.exception_handler(Exception)
async def unexpected_error(request, exc):
    logger.error("Request failed (%s)", type(exc).__name__)
    return JSONResponse(status_code=500, content={"detail": "Unexpected failure; action denied"})


class RequestBoundary:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        body = bytearray()
        deadline = asyncio.get_running_loop().time() + 10
        while True:
            try:
                message = await asyncio.wait_for(
                    receive(), timeout=max(0, deadline - asyncio.get_running_loop().time())
                )
            except TimeoutError:
                return await JSONResponse({"detail": "Request body timed out"}, 408)(scope, receive, send)
            if message["type"] == "http.disconnect":
                return
            body.extend(message.get("body", b""))
            if len(body) > settings.MAX_BODY_BYTES:
                return await JSONResponse({"detail": "Request body too large"}, 413)(scope, receive, send)
            if not message.get("more_body", False):
                break
        received = False

        async def replay():
            nonlocal received
            if not received:
                received = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()

        async def secure_send(message):
            if message["type"] == "http.response.start":
                headers = message.setdefault("headers", [])
                existing = {name.lower() for name, _ in headers}
                defaults = [
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"DENY"),
                    (b"referrer-policy", b"no-referrer"),
                    (b"cache-control", b"no-store"),
                    (
                        b"content-security-policy",
                        b"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'",
                    ),
                ]
                headers.extend((k, v) for k, v in defaults if k not in existing)
            await send(message)

        await self.app(scope, replay, secure_send)


app.add_middleware(RequestBoundary)


@app.get("/health")
async def health_check():
    async with engine.connect() as connection:
        await connection.execute(text("SELECT 1"))
    return {"status": "ok", "detector_mode": "heuristic", "tools": "mock_only"}


app.include_router(auth.router, prefix="/v1/auth", tags=["auth"])
app.include_router(inspect.router, prefix="/v1", tags=["inspection"])
app.include_router(execute.router, prefix="/v1", tags=["execution"])
app.include_router(agent.router, prefix="/v1/agent", tags=["legacy"])
for name, module in [
    ("keys", keys),
    ("agents", agents),
    ("memory", memory),
    ("approvals", approvals),
    ("metrics", metrics),
    ("ops", ops),
    ("graph", graph),
    ("threats", threats),
    ("audit", audit),
    ("policy", policy),
]:
    app.include_router(
        module.router, prefix=f"/v1/{name}", tags=[name], dependencies=[Depends(require_admin)]
    )

app.mount("/demo", showcase)

DIST = (Path(__file__).resolve().parents[1] / "frontend" / "dist").resolve()
if (DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")


@app.get("/{full_path:path}", include_in_schema=False)
async def serve_frontend(full_path: str):
    if full_path == "v1" or full_path.startswith("v1/"):
        raise HTTPException(404, "API route not found")
    candidate = (DIST / full_path).resolve()
    if not candidate.is_relative_to(DIST):
        raise HTTPException(404, "Not found")
    if candidate.is_file():
        return FileResponse(candidate)
    if (DIST / "index.html").is_file():
        return FileResponse(DIST / "index.html")
    raise HTTPException(404, "Build the dashboard with npm ci && npm run build in frontend/")
