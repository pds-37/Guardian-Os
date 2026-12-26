"""Regression tests for reviewer revalidation, approval gating, memory chain integrity and headers."""

from datetime import datetime, timedelta, timezone
import uuid

import pytest

from app.models import Approval, Execution, MemoryObject, RiskEvent, User
from app.services.tools import REGISTERED_ACTIONS
from tests.conftest import inspection


async def test_demoted_reviewer_cannot_back_pending_execution(client, world):
    key = (
        await client.post(
            "/v1/keys",
            headers=world["headers"],
            json={"name": "scoped", "agent_id": str(world["agent"].id)},
        )
    ).json()
    caller = {"Authorization": "Bearer " + key["raw_key"]}
    receipt = (await client.post("/v1/inspect", headers=caller, json=inspection(world, "delete"))).json()
    assert (
        await client.post(
            f"/v1/approvals/{receipt['approval_id']}/approve", headers=world["headers"], json={}
        )
    ).status_code == 200
    async with world["factory"]() as db:
        reviewer = await db.get(User, world["admin"].id)
        reviewer.role = "viewer"
        await db.commit()
    assert (await client.post(f"/v1/execute/{receipt['request_id']}", headers=caller)).status_code == 403
    async with world["factory"]() as db:
        assert (await db.get(Execution, uuid.UUID(receipt["request_id"]))).status == "pending"


async def test_deleted_reviewer_cannot_back_pending_execution(client, world):
    key = (
        await client.post(
            "/v1/keys",
            headers=world["headers"],
            json={"name": "scoped", "agent_id": str(world["agent"].id)},
        )
    ).json()
    caller = {"Authorization": "Bearer " + key["raw_key"]}
    receipt = (await client.post("/v1/inspect", headers=caller, json=inspection(world, "delete"))).json()
    assert (
        await client.post(
            f"/v1/approvals/{receipt['approval_id']}/approve", headers=world["headers"], json={}
        )
    ).status_code == 200
    async with world["factory"]() as db:
        await db.delete(await db.get(User, world["admin"].id))
        await db.commit()
    assert (await client.post(f"/v1/execute/{receipt['request_id']}", headers=caller)).status_code == 403


async def test_execute_independently_rejects_unauthorized_reviewer_record(client, world):
    client.headers.update(world["headers"])
    receipt = (await client.post("/v1/inspect", json=inspection(world, "delete"))).json()
    assert (await client.post(f"/v1/approvals/{receipt['approval_id']}/approve", json={})).status_code == 200
    for reviewer_id in (world["viewer"].id, uuid.uuid4()):
        async with world["factory"]() as db:
            approval = await db.get(Approval, uuid.UUID(receipt["approval_id"]))
            approval.assigned_to = reviewer_id
            await db.commit()
        res = await client.post(f"/v1/execute/{receipt['request_id']}")
        assert res.status_code == 403 and "Approving administrator" in res.json()["detail"]


async def test_malformed_binding_fails_closed_with_403(client, world):
    client.headers.update(world["headers"])
    receipt = (await client.post("/v1/inspect", json=inspection(world))).json()
    async with world["factory"]() as db:
        execution = await db.get(Execution, uuid.UUID(receipt["request_id"]))
        event = await db.get(RiskEvent, execution.risk_event_id)
        event.top_factors = "corrupted"
        await db.commit()
    assert (await client.post(f"/v1/execute/{receipt['request_id']}")).status_code == 403

    receipt2 = (await client.post("/v1/inspect", json=inspection(world))).json()
    async with world["factory"]() as db:
        execution2 = await db.get(Execution, uuid.UUID(receipt2["request_id"]))
        event2 = await db.get(RiskEvent, execution2.risk_event_id)
        event2.top_factors = {**event2.top_factors, "binding": 12345}
        await db.commit()
    assert (await client.post(f"/v1/execute/{receipt2['request_id']}")).status_code == 403


async def test_approve_rejects_mismatched_expired_or_tightened_request(client, world, monkeypatch):
    client.headers.update(world["headers"])

    # Mismatched approval payload cannot be approved, but can still be rejected.
    r1 = (await client.post("/v1/inspect", json=inspection(world, "delete"))).json()
    async with world["factory"]() as db:
        row = await db.get(Approval, uuid.UUID(r1["approval_id"]))
        row.action_payload = {**row.action_payload, "target": "other-note"}
        await db.commit()
    assert (await client.post(f"/v1/approvals/{r1['approval_id']}/approve", json={})).status_code == 403
    assert (await client.post(f"/v1/approvals/{r1['approval_id']}/reject", json={})).status_code == 200

    # Execution already aged past APPROVAL_TTL_SECONDS cannot be approved.
    r2 = (await client.post("/v1/inspect", json=inspection(world, "delete"))).json()
    async with world["factory"]() as db:
        execution = await db.get(Execution, uuid.UUID(r2["request_id"]))
        execution.created_at = datetime.now(timezone.utc) - timedelta(minutes=10)
        await db.commit()
    assert (await client.post(f"/v1/approvals/{r2['approval_id']}/approve", json={})).status_code == 409

    # Policy tightened after inspection blocks approval.
    r3 = (await client.post("/v1/inspect", json=inspection(world, "delete"))).json()
    monkeypatch.setitem(REGISTERED_ACTIONS, ("mock_notes", "delete"), 95.0)
    assert (await client.post(f"/v1/approvals/{r3['approval_id']}/approve", json={})).status_code == 403


async def test_memory_chain_detects_gap_deleted_root_and_earlier_tamper(client, world):
    client.headers.update(world["headers"])
    path = f"/v1/memory/{world['agent'].id}"
    ids = []
    for idx in range(3):
        res = await client.post(
            path,
            json={"layer": "working", "fact": f"Fact {idx}", "source": "demo", "source_type": "user"},
        )
        assert res.status_code == 201
        ids.append(uuid.UUID(res.json()["id"]))

    assert (await client.post(f"{path}/verify")).json() == {"is_valid": True, "tampered_count": 0}

    # Tampering with the earliest (non-latest) row breaks verification and blocks new writes.
    async with world["factory"]() as db:
        first = await db.get(MemoryObject, ids[0])
        first.fact = "Tampered fact 0"
        await db.commit()
    check = (await client.post(f"{path}/verify")).json()
    assert check["is_valid"] is False and check["tampered_count"] == 3
    assert (
        await client.post(
            path, json={"layer": "working", "fact": "Fact 3", "source": "demo", "source_type": "user"}
        )
    ).status_code == 409

    # Restoring row 0 and deleting middle row creates a chain gap that must still be detected.
    async with world["factory"]() as db:
        first = await db.get(MemoryObject, ids[0])
        first.fact = "Fact 0"
        await db.delete(await db.get(MemoryObject, ids[1]))
        await db.commit()
    gap = (await client.post(f"{path}/verify")).json()
    assert gap["is_valid"] is False and gap["tampered_count"] == 1

    # Deleting the root row leaves an orphaned child with non-null parent_hash.
    async with world["factory"]() as db:
        await db.delete(await db.get(MemoryObject, ids[0]))
        await db.commit()
    orphan = (await client.post(f"{path}/verify")).json()
    assert orphan["is_valid"] is False and orphan["tampered_count"] == 1


@pytest.mark.parametrize("reason", ["", "   "])
async def test_resume_agent_rejects_blank_reason(client, world, reason):
    agent_path = f"/v1/agents/{world['agent'].id}"
    assert (await client.post(f"{agent_path}/freeze", headers=world["headers"])).status_code == 200
    assert (
        await client.post(f"{agent_path}/resume", params={"reason": reason}, headers=world["headers"])
    ).status_code == 422


async def test_demo_keeps_single_strict_csp_header(client):
    response = await client.post("/demo/api/reset", headers={"X-Guardian-Demo": "1"})
    assert response.status_code == 200
    csp_headers = response.headers.get_list("content-security-policy")
    assert len(csp_headers) == 1
    assert "default-src 'none'" in csp_headers[0]
