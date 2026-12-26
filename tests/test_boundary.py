"""Synthetic controls for grant enforcement, receipt integrity and reviewer isolation."""

import asyncio
import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.models import Agent, ApiKey, AuditLog, Approval, Execution, MemoryObject, User
from app.services.authorization import grants
from tests.conftest import inspection


async def set_scope(world, operations=("read",), targets=("demo-note",)):
    async with world["factory"]() as db:
        agent = await db.get(Agent, world["agent"].id)
        agent.metadata_ = grants(world["admin"].id, operations, targets)
        await db.commit()


@pytest.mark.parametrize(
    "operation,target", [("create", "demo-note"), ("delete", "demo-note"), ("read", "other")]
)
async def test_scope_denial_is_audited_without_any_execution(world, client, operation, target):
    await set_scope(world)
    client.headers.update(world["headers"])
    receipt = (await client.post("/v1/inspect", json=inspection(world, operation, target=target))).json()
    assert receipt["decision"] == "BLOCK" and not receipt["approval_id"]
    assert (await client.post("/v1/execute/" + receipt["request_id"])).status_code == 404
    assert (await client.get("/v1/audit/records")).json()[0]["outcome"] == "BLOCK"


async def test_changed_grant_prevents_pending_effect(world, client):
    client.headers.update(world["headers"])
    receipt = (await client.post("/v1/inspect", json=inspection(world, "create"))).json()
    await set_scope(world)
    assert (await client.post("/v1/execute/" + receipt["request_id"])).status_code == 403


async def test_revoked_key_after_review(world, client):
    key = (
        await client.post(
            "/v1/keys", headers=world["headers"], json={"agent_id": str(world["agent"].id), "name": "demo"}
        )
    ).json()
    caller = {"Authorization": "Bearer " + key["raw_key"]}
    receipt = (await client.post("/v1/inspect", headers=caller, json=inspection(world, "delete"))).json()
    assert (
        await client.post(
            "/v1/approvals/" + receipt["approval_id"] + "/approve", headers=world["headers"], json={}
        )
    ).status_code == 200
    assert (await client.delete("/v1/keys/" + key["id"], headers=world["headers"])).status_code == 204
    assert (await client.post("/v1/execute/" + receipt["request_id"], headers=caller)).status_code == 401
    async with world["factory"]() as db:
        assert (await db.get(ApiKey, uuid.UUID(key["id"]))).is_active is False
        assert (await db.get(Execution, uuid.UUID(receipt["request_id"]))).status == "pending"


async def test_consistent_but_modified_rows_do_not_authorize(world, client):
    client.headers.update(world["headers"])
    receipt = (await client.post("/v1/inspect", json=inspection(world, "delete"))).json()
    await client.post("/v1/approvals/" + receipt["approval_id"] + "/approve", json={})
    async with world["factory"]() as db:
        execution = await db.get(Execution, uuid.UUID(receipt["request_id"]))
        approval = await db.get(Approval, uuid.UUID(receipt["approval_id"]))
        execution.action_payload = approval.action_payload = {
            **execution.action_payload,
            "target": "smoke-note",
        }
        await db.commit()
    assert (await client.post("/v1/execute/" + receipt["request_id"])).status_code == 403


async def test_concurrent_approval_and_consumption_are_single_use(world, client):
    client.headers.update(world["headers"])
    receipt = (await client.post("/v1/inspect", json=inspection(world, "delete"))).json()
    review = "/v1/approvals/" + receipt["approval_id"] + "/approve"
    a, b = await asyncio.gather(client.post(review, json={}), client.post(review, json={}))
    assert sorted([a.status_code, b.status_code]) == [200, 409]
    path = "/v1/execute/" + receipt["request_id"]
    a, b = await asyncio.gather(client.post(path), client.post(path))
    assert sorted([a.status_code, b.status_code]) == [200, 409]
    records = (await client.get("/v1/audit/records")).json()
    assert len(records) == 3


async def test_owner_cannot_be_replaced_by_another_administrator(world, client):
    uid = uuid.uuid4()
    async with world["factory"]() as db:
        db.add(User(id=uid, email="different@example.test", role="admin", hashed_password="!"))
        await db.commit()
    headers = {"Authorization": "Bearer " + create_access_token({"sub": str(uid)})}
    agent = str(world["agent"].id)
    receipt = (
        await client.post("/v1/inspect", headers=world["headers"], json=inspection(world, "delete"))
    ).json()
    client.headers.update(headers)
    assert (await client.post("/v1/inspect", json=inspection(world))).status_code == 403
    assert (await client.post("/v1/keys", json={"agent_id": agent, "name": "demo"})).status_code == 403
    assert (await client.post("/v1/agents/" + agent + "/freeze")).status_code == 403
    assert (await client.get("/v1/approvals/")).json() == []
    assert (
        await client.post("/v1/approvals/" + receipt["approval_id"] + "/approve", json={})
    ).status_code == 403
    assert (
        await client.post("/v1/memory/" + agent + "/rollback", json={"to_timestamp": "2000-01-01T00:00:00Z"})
    ).status_code == 403


async def test_rollback_integrity_and_failed_commit(world, client, monkeypatch):
    client.headers.update(world["headers"])
    path = "/v1/memory/" + str(world["agent"].id)
    body = {"layer": "working", "fact": "Synthetic data", "source": "demo", "source_type": "user"}
    assert (await client.post(path, json=body)).status_code == 201
    data = {"to_timestamp": "2000-01-01T00:00:00Z"}
    assert (await client.post(path + "/rollback", json={**data, "actor_id": "client"})).status_code == 422

    async def fail(self):
        raise OperationalError("synthetic", {}, Exception("fixture"))

    with monkeypatch.context() as patch:
        patch.setattr(AsyncSession, "commit", fail)
        assert (await client.post(path + "/rollback", json=data)).status_code == 503
    async with world["factory"]() as db:
        assert (await db.scalar(select(MemoryObject))).is_active
        assert await db.scalar(select(AuditLog).where(AuditLog.event_type == "memory_rollback")) is None
    assert (await client.post(path + "/rollback", json=data)).json()["rolled_back_count"] == 1
    async with world["factory"]() as db:
        event = await db.scalar(select(AuditLog).where(AuditLog.event_type == "memory_rollback"))
        assert event.actor_id == world["admin"].id and event.payload["count"] == 1
    await client.post("/v1/agents/" + str(world["agent"].id) + "/freeze")
    assert (await client.post(path + "/rollback", json=data)).status_code == 403


async def test_http_cannot_disable_signals_or_inject_arguments(world, client):
    client.headers.update(world["headers"])
    for extra in (
        {"text_signals": False},
        {"decision": "ALLOW"},
        {"executable": True},
        {"scope": ["delete"]},
    ):
        result = await client.post("/v1/inspect", json={**inspection(world), **extra})
        assert result.status_code == 422
    assert (await client.post("/v1/inspect", json=inspection(world, content="unused"))).status_code == 422
    assert (await client.post("/v1/execute/" + str(uuid.uuid4()))).status_code == 404


async def test_registered_agent_defaults_to_read_only(world, client):
    client.headers.update(world["headers"])
    response = await client.post("/v1/agents/", json={"name": "scoped", "tenant_id": "demo"})
    assert response.status_code == 201
    for op, decision in [("read", "ALLOW"), ("create", "BLOCK"), ("delete", "BLOCK")]:
        payload = {**inspection(world, op), "agent_id": response.json()["id"]}
        assert (await client.post("/v1/inspect", json=payload)).json()["decision"] == decision
