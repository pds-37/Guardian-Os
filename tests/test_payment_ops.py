"""Reproducible tests for synthetic Payment Operations Intelligence and approval-gated reversals."""

import io
import uuid
import xml.etree.ElementTree as ET
import zipfile

from sqlalchemy import select

from app.core.security import create_access_token
from app.models import OpsTransaction, User
from app.services.authorization import grants
from app.showcase import standalone
from httpx import ASGITransport, AsyncClient


async def test_simulation_is_deterministic_and_kpis_reconcile(client, world):
    headers = world["headers"]
    body = {"seed": 42, "batch_size": 60, "incident_profile": "issuer_timeout_spike"}
    first = await client.post("/v1/ops/simulate", headers=headers, json=body)
    assert first.status_code == 200
    assert first.json()["created_transactions"] == 60
    assert first.json()["created_api_logs"] == 180

    # Re-running the same seed is idempotent (no duplicate rows).
    replay = await client.post("/v1/ops/simulate", headers=headers, json=body)
    assert replay.status_code == 200 and replay.json()["created_transactions"] == 0

    kpis = (await client.get("/v1/ops/kpis", headers=headers)).json()
    assert kpis["total_transactions"] == 60
    assert kpis["succeeded"] + kpis["failed"] + kpis["reversed"] == 60
    assert kpis["by_error_code"].get("ISSUER_TIMEOUT", 0) >= 3
    assert len(kpis["trend"]) >= 1

    # Different operator with identical seed gets identical KPIs, isolated completely.
    other_id = uuid.uuid4()
    async with world["factory"]() as db:
        db.add(User(id=other_id, email="ops2@example.com", role="admin", hashed_password="!"))
        await db.commit()
    other_headers = {"Authorization": "Bearer " + create_access_token({"sub": str(other_id)})}
    assert (await client.get("/v1/ops/kpis", headers=other_headers)).json()["total_transactions"] == 0
    await client.post("/v1/ops/simulate", headers=other_headers, json=body)
    other_kpis = (await client.get("/v1/ops/kpis", headers=other_headers)).json()
    assert other_kpis == kpis


async def test_incident_correlation_uat_and_formula_safe_mis_exports(client, world):
    headers = world["headers"]
    await client.post(
        "/v1/ops/simulate",
        headers=headers,
        json={"seed": 42, "batch_size": 60, "incident_profile": "issuer_timeout_spike"},
    )
    detected = (await client.post("/v1/ops/incidents/detect", headers=headers)).json()
    issuer_inc = next(i for i in detected if i["error_code"] == "ISSUER_TIMEOUT")
    inv = (await client.get(f"/v1/ops/incidents/{issuer_inc['id']}/investigate", headers=headers)).json()
    assert inv["dominant_upstream"] == "issuer_adapter"
    assert inv["affected_transactions"] == issuer_inc["affected_count"]
    assert inv["failure_share_pct"] > 0
    assert all(log["http_status"] == 504 for log in inv["correlated_logs"])

    # DLP rejects secret content in incident resolution note; formula-like text neutralized on export.
    bad_note = await client.patch(
        f"/v1/ops/incidents/{issuer_inc['id']}",
        headers=headers,
        json={"resolution_note": "password=synthetic-secret-value"},
    )
    assert bad_note.status_code == 422
    ok_note = await client.patch(
        f"/v1/ops/incidents/{issuer_inc['id']}",
        headers=headers,
        json={"status": "investigating", "resolution_note": "=CMD|' /C calc'!A0"},
    )
    assert ok_note.status_code == 200 and ok_note.json()["status"] == "investigating"

    # UAT cases seeded and updatable.
    uat = (await client.get("/v1/ops/uat", headers=headers)).json()
    assert len(uat) == 5
    upd = await client.patch(
        f"/v1/ops/uat/{uat[0]['id']}",
        headers=headers,
        json={"status": "passed", "actual_result": "Matched deterministic seed"},
    )
    assert upd.status_code == 200 and upd.json()["status"] == "passed"

    # CSV export neutralizes leading formula character.
    csv_res = await client.get("/v1/ops/export/mis.csv", headers=headers)
    assert csv_res.status_code == 200 and "text/csv" in csv_res.headers["content-type"]
    assert "'=CMD|' /C calc'!A0" in csv_res.text

    # XLSX export is a valid 3-sheet OOXML zip with neutralized inline strings.
    xlsx_res = await client.get("/v1/ops/export/mis.xlsx", headers=headers)
    assert xlsx_res.status_code == 200
    assert "spreadsheetml.sheet" in xlsx_res.headers["content-type"]
    with zipfile.ZipFile(io.BytesIO(xlsx_res.content), "r") as zf:
        names = set(zf.namelist())
        assert {
            "xl/workbook.xml",
            "xl/worksheets/sheet1.xml",
            "xl/worksheets/sheet2.xml",
            "xl/worksheets/sheet3.xml",
        } <= names
        sheet2 = zf.read("xl/worksheets/sheet2.xml")
        root = ET.fromstring(sheet2)
        ns = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
        texts = [t.text or "" for t in root.findall(".//s:t", ns)]
        assert any(t.startswith("'=CMD|") for t in texts)


async def test_mock_reversal_goes_through_guardian_gateway_approval_and_replay(client, world):
    headers = world["headers"]
    await client.post(
        "/v1/ops/simulate",
        headers=headers,
        json={"seed": 7, "batch_size": 20, "incident_profile": "none"},
    )
    txs = (await client.get("/v1/ops/transactions?status=succeeded", headers=headers)).json()
    tx_ref = txs[0]["tx_ref"]

    # Existing default agent lacks mock_payments:reverse -> BLOCK.
    blocked = await client.post(
        f"/v1/ops/transactions/{tx_ref}/request-reversal",
        headers=headers,
        json={"agent_id": str(world["agent"].id), "reason": "Synthetic reversal check"},
    )
    assert blocked.status_code == 200 and blocked.json()["decision"] == "BLOCK"
    assert (
        await client.post(f"/v1/execute/{blocked.json()['request_id']}", headers=headers)
    ).status_code == 404

    # Register an agent explicitly granted reverse on tx_ref only.
    rev_agent = await client.post(
        "/v1/agents/",
        headers=headers,
        json={"tenant_id": "ops", "name": "reversal-bot", "operations": ["reverse"], "targets": [tx_ref]},
    )
    assert rev_agent.status_code == 201
    rev_agent_id = rev_agent.json()["id"]

    # Request reversal -> HUMAN_APPROVAL (75/100); pending execute denied (403).
    receipt = (
        await client.post(
            f"/v1/ops/transactions/{tx_ref}/request-reversal",
            headers=headers,
            json={"agent_id": rev_agent_id, "reason": "Approved mock reversal check"},
        )
    ).json()
    assert receipt["decision"] == "HUMAN_APPROVAL" and receipt["approval_id"]
    assert (await client.post(f"/v1/execute/{receipt['request_id']}", headers=headers)).status_code == 403

    # Approve via existing Approvals queue -> execute once (200) -> replay denied (409).
    assert (
        await client.post(f"/v1/approvals/{receipt['approval_id']}/approve", headers=headers, json={})
    ).status_code == 200
    exec_res = await client.post(f"/v1/execute/{receipt['request_id']}", headers=headers)
    assert exec_res.status_code == 200 and exec_res.json()["result"]["reversed"] is True
    assert (await client.post(f"/v1/execute/{receipt['request_id']}", headers=headers)).status_code == 409

    # Verify DB state and KPIs reflect the reversal; duplicate reversal request is 409.
    async with world["factory"]() as db:
        tx = await db.scalar(select(OpsTransaction).where(OpsTransaction.tx_ref == tx_ref))
        assert tx.status == "reversed"
    assert (await client.get("/v1/ops/kpis", headers=headers)).json()["reversed"] == 1
    assert (
        await client.post(
            f"/v1/ops/transactions/{tx_ref}/request-reversal",
            headers=headers,
            json={"agent_id": rev_agent_id, "reason": "Duplicate reversal check"},
        )
    ).status_code == 409


async def test_ops_routes_are_not_exposed_on_public_demo():
    async with AsyncClient(transport=ASGITransport(app=standalone()), base_url="http://demo") as c:
        assert (await c.get("/v1/ops/kpis")).status_code == 404
        assert (await c.get("/demo/v1/ops/kpis")).status_code == 404


async def test_ops_cross_owner_reversal_is_isolated(client, world):
    headers = world["headers"]
    await client.post(
        "/v1/ops/simulate",
        headers=headers,
        json={"seed": 9, "batch_size": 15, "incident_profile": "none"},
    )
    tx_ref = (await client.get("/v1/ops/transactions?status=succeeded", headers=headers)).json()[0]["tx_ref"]
    other_id = uuid.uuid4()
    async with world["factory"]() as db:
        db.add(User(id=other_id, email="ops-other@example.com", role="admin", hashed_password="!"))
        await db.commit()
    other_headers = {"Authorization": "Bearer " + create_access_token({"sub": str(other_id)})}
    other_agent = await client.post(
        "/v1/agents/",
        headers=other_headers,
        json={"tenant_id": "other", "name": "other-rev", "operations": ["reverse"], "targets": [tx_ref]},
    )
    assert other_agent.status_code == 201
    # Cannot see or request reversal on another operator's transaction.
    assert (
        await client.post(
            f"/v1/ops/transactions/{tx_ref}/request-reversal",
            headers=other_headers,
            json={"agent_id": other_agent.json()["id"], "reason": "Cross-owner test"},
        )
    ).status_code == 404
    # Viewer cannot access ops endpoints.
    assert (await client.get("/v1/ops/kpis", headers=world["viewer_headers"])).status_code == 403
    assert grants(other_id)["owner"] == str(other_id)
