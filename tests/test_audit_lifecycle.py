"""Regression tests for sanitized lifecycle and failed-authorization audit logging."""

import uuid

from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.models import Agent, Approval, AuditLog, Execution, User
from app.services.tools import REGISTERED_ACTIONS
from tests.conftest import inspection


async def test_agent_and_key_lifecycle_audit_events_exclude_secrets(client, world):
    headers = world["headers"]
    created = await client.post(
        "/v1/agents/",
        headers=headers,
        json={
            "tenant_id": "audit",
            "name": "lifecycle-bot",
            "operations": ["read", "read"],
            "targets": ["demo-note", "demo-note"],
        },
    )
    assert created.status_code == 201
    agent_id = created.json()["id"]

    # Reject secret content in resume reason and key name without persisting it.
    secret = "sk-" + "Q" * 28
    assert (await client.post(f"/v1/agents/{agent_id}/freeze", headers=headers)).status_code == 200
    assert (
        await client.post(f"/v1/agents/{agent_id}/resume", params={"reason": secret}, headers=headers)
    ).status_code == 422
    assert (
        await client.post(
            f"/v1/agents/{agent_id}/resume", params={"reason": "approved-check"}, headers=headers
        )
    ).status_code == 200
    assert (
        await client.post("/v1/keys", headers=headers, json={"name": secret, "agent_id": agent_id})
    ).status_code == 422
    assert (
        await client.post("/v1/keys", headers=headers, json={"name": "   ", "agent_id": agent_id})
    ).status_code == 422

    key_resp = await client.post("/v1/keys", headers=headers, json={"name": "demo-key", "agent_id": agent_id})
    assert key_resp.status_code == 201
    key_id = key_resp.json()["id"]
    raw_key = key_resp.json()["raw_key"]

    assert (await client.delete(f"/v1/keys/{key_id}", headers=headers)).status_code == 204
    assert (await client.delete(f"/v1/agents/{agent_id}", headers=headers)).status_code == 204

    async with world["factory"]() as db:
        rows = (await db.scalars(select(AuditLog))).all()
        types = {r.event_type for r in rows}
        blob = str([(r.event_type, r.resource_id, r.payload) for r in rows])
        assert {
            "agent_created",
            "agent_suspended",
            "agent_resumed",
            "agent_revoked",
            "api_key_created",
            "api_key_revoked",
        } <= types
        assert secret not in blob
        assert raw_key not in blob
        assert "approved-check" not in blob


async def test_failed_login_and_authz_denials_are_audited_without_secrets(client, world):
    bad_pw = "wrong-synthetic-password"
    assert (
        await client.post(
            "/v1/auth/login",
            data={"username": "operator@example.test", "password": bad_pw},
        )
    ).status_code == 401

    bad_key = "sk-gos-" + "x" * 32
    assert (
        await client.post(
            "/v1/inspect",
            headers={"Authorization": "Bearer " + bad_key},
            json=inspection(world),
        )
    ).status_code == 401

    # Cross-owner approval and memory denials emit authz_denied.
    other_admin = uuid.uuid4()
    async with world["factory"]() as db:
        db.add(User(id=other_admin, email="other-audit@example.test", role="admin", hashed_password="!"))
        await db.commit()
    other_headers = {"Authorization": "Bearer " + create_access_token({"sub": str(other_admin)})}
    receipt = (
        await client.post("/v1/inspect", headers=world["headers"], json=inspection(world, "delete"))
    ).json()
    assert (
        await client.post(f"/v1/approvals/{receipt['approval_id']}/approve", headers=other_headers, json={})
    ).status_code == 403
    assert (await client.get(f"/v1/memory/{world['agent'].id}", headers=other_headers)).status_code == 403

    # Viewer hitting principal endpoint logs authz_denied.
    assert (
        await client.post("/v1/inspect", headers=world["viewer_headers"], json=inspection(world))
    ).status_code == 403

    async with world["factory"]() as db:
        rows = (await db.scalars(select(AuditLog))).all()
        types = [r.event_type for r in rows]
        blob = str([(r.event_type, r.resource_id, r.payload) for r in rows])
        assert "auth_login_failed" in types
        assert "auth_key_denied" in types
        assert types.count("authz_denied") >= 3
        assert "operator@example.test" not in blob
        assert bad_pw not in blob
        assert bad_key not in blob


async def test_policy_change_and_denial_audit_failure_still_fail_closed(client, world, monkeypatch):
    client.headers.update(world["headers"])
    receipt = (await client.post("/v1/inspect", json=inspection(world, "delete"))).json()
    assert (await client.post(f"/v1/approvals/{receipt['approval_id']}/approve", json={})).status_code == 200
    monkeypatch.setitem(REGISTERED_ACTIONS, ("mock_notes", "delete"), 95.0)
    assert (await client.post(f"/v1/execute/{receipt['request_id']}")).status_code == 403

    # Even if persisting the denial audit fails, authorization must still deny with 403 (never 500/200).
    async def broken_commit(self):
        raise OperationalError("synthetic", {}, Exception("audit-down"))

    async with world["factory"]() as db:
        agent = await db.get(Agent, world["agent"].id)
        agent.metadata_ = {"owner": str(uuid.uuid4()), "operations": ["read"], "targets": ["demo-note"]}
        await db.commit()
    with monkeypatch.context() as patch:
        patch.setattr(AsyncSession, "commit", broken_commit)
        assert (await client.get(f"/v1/agents/{world['agent'].id}")).status_code == 403

    # Ensure unexecuted delete stayed pending.
    async with world["factory"]() as db:
        assert (await db.get(Execution, uuid.UUID(receipt["request_id"]))).status == "pending"
        assert (await db.get(Approval, uuid.UUID(receipt["approval_id"]))).status == "approved"
