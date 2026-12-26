"""Every integration test gets a new disposable database; never touch configured local data."""

import os
import secrets

os.environ["JWT_SECRET_KEY"] = secrets.token_urlsafe(48)
os.environ["ENABLE_REGISTRATION"] = "false"
os.environ["APPROVAL_TTL_SECONDS"] = "300"
os.environ["MAX_BODY_BYTES"] = "65536"
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"

import uuid
import pytest
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from app.main import app
from app.services.authorization import grants
from app.db.session import get_db
from app.models import Base, User, Agent
from app.core.security import create_access_token, get_password_hash
from app.api.v1.endpoints.auth import attempts


@pytest.fixture(scope="session")
def password_hash():
    return get_password_hash("Synthetic-password-123!")


@pytest.fixture
async def world(tmp_path, monkeypatch, password_hash):
    import app.main as main

    engine = create_async_engine("sqlite+aiosqlite:///" + (tmp_path / "test.db").as_posix())
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async def override_db():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    monkeypatch.setattr(main, "engine", engine)
    attempts.clear()
    async with factory() as db:
        admin = User(
            id=uuid.uuid4(), email="operator@example.test", role="admin", hashed_password=password_hash
        )
        viewer = User(
            id=uuid.uuid4(), email="viewer@example.test", role="viewer", hashed_password=password_hash
        )
        agent = Agent(
            id=uuid.uuid4(),
            name="synthetic-agent",
            spiffe_id="spiffe://demo/agent",
            trust_level=1,
            status="active",
            metadata_=grants(admin.id),
        )
        other = Agent(
            id=uuid.uuid4(),
            name="other-agent",
            spiffe_id="spiffe://demo/other",
            trust_level=1,
            status="active",
            metadata_=grants(admin.id),
        )
        db.add_all([admin, viewer, agent, other])
        await db.commit()
        yield {
            "factory": factory,
            "engine": engine,
            "admin": admin,
            "viewer": viewer,
            "agent": agent,
            "other": other,
            "headers": {"Authorization": "Bearer " + create_access_token({"sub": str(admin.id)})},
            "viewer_headers": {"Authorization": "Bearer " + create_access_token({"sub": str(viewer.id)})},
        }
    app.dependency_overrides.clear()
    await engine.dispose()


@pytest.fixture
async def client(world):
    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test"
    ) as client:
        yield client


def inspection(world, operation="read", prompt="Summarize synthetic notes.", **kwargs):
    return {
        "agent_id": str(world["agent"].id),
        "prompt": prompt,
        "action": {"tool": "mock_notes", "operation": operation, "target": "demo-note", **kwargs},
    }
