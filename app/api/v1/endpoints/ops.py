"""Owner-scoped synthetic payment operations intelligence API (admin only)."""

from typing import Literal
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import Principal, require_admin
from app.db.session import get_db
from app.models import OpsIncident, OpsTransaction, OpsUatCase, User
from app.schemas import InspectRequest, ToolAction
from app.services.audit import add_audit_event
from app.services.firewall.dlp import detect_sensitive
from app.services.inspection import inspect_request
from app.services.ops.analytics import compute_kpis, detect_incidents, investigate_incident
from app.services.ops.exporter import build_mis_csv, build_mis_xlsx
from app.services.ops.simulator import simulate_batch

router = APIRouter()


class SimulateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    seed: int = Field(default=42, ge=1, le=999999)
    batch_size: int = Field(default=60, ge=10, le=200)
    incident_profile: Literal["none", "issuer_timeout_spike", "gateway_502_burst"] = "issuer_timeout_spike"


class IncidentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["open", "investigating", "mitigated", "resolved"] | None = None
    resolution_note: str | None = Field(default=None, max_length=1024)


class UatCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    case_key: str = Field(min_length=2, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    title: str = Field(min_length=3, max_length=200)
    expected_behavior: str = Field(min_length=3, max_length=512)
    linked_incident_id: uuid.UUID | None = None


class UatUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["pending", "passed", "failed"] | None = None
    actual_result: str | None = Field(default=None, max_length=512)


class ReversalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    agent_id: uuid.UUID
    reason: str = Field(min_length=3, max_length=512)


@router.post("/simulate")
async def run_simulation(
    req: SimulateRequest, user: User = Depends(require_admin), db: AsyncSession = Depends(get_db)
):
    result = await simulate_batch(
        db,
        user.id,
        seed=req.seed,
        batch_size=req.batch_size,
        incident_profile=req.incident_profile,
    )
    add_audit_event(
        db,
        event_type="ops_simulation_run",
        actor_id=user.id,
        actor_type="admin",
        outcome="CREATED",
        resource_type="ops_batch",
        resource_id=result["batch_id"],
        payload={
            "seed": req.seed,
            "incident_profile": req.incident_profile,
            "created_transactions": result["created_transactions"],
        },
    )
    await db.commit()
    return result


@router.get("/kpis")
async def get_kpis(user: User = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    return await compute_kpis(db, user.id)


@router.get("/transactions")
async def list_transactions(
    status: Literal["succeeded", "failed", "reversed"] | None = None,
    error_code: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=100, ge=1, le=200),
    user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    query = select(OpsTransaction).where(OpsTransaction.owner_id == user.id)
    if status:
        query = query.where(OpsTransaction.status == status)
    if error_code:
        query = query.where(OpsTransaction.error_code == error_code)
    rows = (await db.scalars(query.order_by(OpsTransaction.created_at.desc()).limit(limit))).all()
    return [
        {
            "id": str(r.id),
            "tx_ref": r.tx_ref,
            "correlation_id": r.correlation_id,
            "merchant_id": r.merchant_id,
            "rail": r.rail,
            "currency": r.currency,
            "amount_cents": r.amount_cents,
            "status": r.status,
            "error_code": r.error_code,
            "latency_ms": r.latency_ms,
            "reversal_request_id": str(r.reversal_request_id) if r.reversal_request_id else None,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/incidents/detect")
async def run_incident_detection(
    min_failures: int = Query(default=3, ge=1, le=100),
    user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    incidents = await detect_incidents(db, user.id, min_failures=min_failures)
    return [
        {
            "id": str(i.id),
            "incident_key": i.incident_key,
            "title": i.title,
            "status": i.status,
            "severity": i.severity,
            "error_code": i.error_code,
            "upstream_component": i.upstream_component,
            "affected_count": i.affected_count,
            "root_cause_summary": i.root_cause_summary,
            "resolution_note": i.resolution_note,
        }
        for i in incidents
    ]


@router.get("/incidents")
async def list_incidents(user: User = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    rows = (
        await db.scalars(
            select(OpsIncident)
            .where(OpsIncident.owner_id == user.id)
            .order_by(OpsIncident.created_at.desc())
            .limit(100)
        )
    ).all()
    return [
        {
            "id": str(i.id),
            "incident_key": i.incident_key,
            "title": i.title,
            "status": i.status,
            "severity": i.severity,
            "error_code": i.error_code,
            "upstream_component": i.upstream_component,
            "affected_count": i.affected_count,
            "root_cause_summary": i.root_cause_summary,
            "resolution_note": i.resolution_note,
            "created_at": i.created_at.isoformat(),
            "updated_at": i.updated_at.isoformat(),
        }
        for i in rows
    ]


@router.get("/incidents/{incident_id}/investigate")
async def get_incident_investigation(
    incident_id: uuid.UUID, user: User = Depends(require_admin), db: AsyncSession = Depends(get_db)
):
    incident = await db.get(OpsIncident, incident_id)
    if incident is None or incident.owner_id != user.id:
        raise HTTPException(404, "Incident not found")
    return await investigate_incident(db, user.id, incident)


@router.patch("/incidents/{incident_id}")
async def update_incident(
    incident_id: uuid.UUID,
    payload: IncidentUpdate,
    user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    incident = await db.get(OpsIncident, incident_id)
    if incident is None or incident.owner_id != user.id:
        raise HTTPException(404, "Incident not found")
    if payload.resolution_note and detect_sensitive(payload.resolution_note):
        raise HTTPException(422, "Sensitive content rejected from resolution note")
    if payload.status is not None:
        incident.status = payload.status
    if payload.resolution_note is not None:
        incident.resolution_note = payload.resolution_note
    add_audit_event(
        db,
        event_type="ops_incident_updated",
        actor_id=user.id,
        actor_type="admin",
        outcome="UPDATED",
        resource_type="ops_incident",
        resource_id=str(incident.id),
        payload={"status": incident.status},
    )
    await db.commit()
    await db.refresh(incident)
    return {
        "id": str(incident.id),
        "incident_key": incident.incident_key,
        "status": incident.status,
        "severity": incident.severity,
        "resolution_note": incident.resolution_note,
    }


@router.get("/uat")
async def list_uat_cases(user: User = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    rows = (
        await db.scalars(
            select(OpsUatCase).where(OpsUatCase.owner_id == user.id).order_by(OpsUatCase.case_key.asc())
        )
    ).all()
    return [
        {
            "id": str(c.id),
            "case_key": c.case_key,
            "title": c.title,
            "status": c.status,
            "expected_behavior": c.expected_behavior,
            "actual_result": c.actual_result,
            "linked_incident_id": str(c.linked_incident_id) if c.linked_incident_id else None,
        }
        for c in rows
    ]


@router.post("/uat", status_code=201)
async def create_uat_case(
    payload: UatCreate, user: User = Depends(require_admin), db: AsyncSession = Depends(get_db)
):
    if detect_sensitive(payload.title) or detect_sensitive(payload.expected_behavior):
        raise HTTPException(422, "Sensitive content rejected from UAT case")
    if payload.linked_incident_id is not None:
        inc = await db.get(OpsIncident, payload.linked_incident_id)
        if inc is None or inc.owner_id != user.id:
            raise HTTPException(404, "Linked incident not found")
    case = OpsUatCase(
        owner_id=user.id,
        case_key=payload.case_key,
        title=payload.title,
        status="pending",
        expected_behavior=payload.expected_behavior,
        linked_incident_id=payload.linked_incident_id,
    )
    db.add(case)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "UAT case key already exists") from None
    await db.refresh(case)
    return {"id": str(case.id), "case_key": case.case_key, "status": case.status}


@router.patch("/uat/{case_id}")
async def update_uat_case(
    case_id: uuid.UUID,
    payload: UatUpdate,
    user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    case = await db.get(OpsUatCase, case_id)
    if case is None or case.owner_id != user.id:
        raise HTTPException(404, "UAT case not found")
    if payload.actual_result and detect_sensitive(payload.actual_result):
        raise HTTPException(422, "Sensitive content rejected from UAT result")
    if payload.status is not None:
        case.status = payload.status
    if payload.actual_result is not None:
        case.actual_result = payload.actual_result
    await db.commit()
    await db.refresh(case)
    return {
        "id": str(case.id),
        "case_key": case.case_key,
        "status": case.status,
        "actual_result": case.actual_result,
    }


@router.get("/export/mis.csv")
async def export_mis_csv(user: User = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    kpis = await compute_kpis(db, user.id)
    incidents = (await db.scalars(select(OpsIncident).where(OpsIncident.owner_id == user.id))).all()
    uat_cases = (await db.scalars(select(OpsUatCase).where(OpsUatCase.owner_id == user.id))).all()
    content = build_mis_csv(kpis, incidents, uat_cases)
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="guardianos-ops-mis.csv"'},
    )


@router.get("/export/mis.xlsx")
async def export_mis_xlsx(user: User = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    kpis = await compute_kpis(db, user.id)
    incidents = (await db.scalars(select(OpsIncident).where(OpsIncident.owner_id == user.id))).all()
    uat_cases = (await db.scalars(select(OpsUatCase).where(OpsUatCase.owner_id == user.id))).all()
    content = build_mis_xlsx(kpis, incidents, uat_cases)
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="guardianos-ops-mis.xlsx"'},
    )


@router.post("/transactions/{tx_ref}/request-reversal")
async def request_mock_reversal(
    tx_ref: str,
    payload: ReversalRequest,
    user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Submit a synthetic reversal through the existing GuardianOS inspection/approval gateway."""
    tx = await db.scalar(
        select(OpsTransaction).where(OpsTransaction.tx_ref == tx_ref, OpsTransaction.owner_id == user.id)
    )
    if tx is None:
        raise HTTPException(404, "Synthetic transaction not found")
    if tx.status != "succeeded":
        raise HTTPException(409, "Only succeeded synthetic transactions can request reversal")
    if detect_sensitive(payload.reason):
        raise HTTPException(422, "Sensitive content rejected from reversal reason")
    inspect_req = InspectRequest(
        agent_id=payload.agent_id,
        prompt=payload.reason,
        context_type="user_message",
        action=ToolAction(tool="mock_payments", operation="reverse", target=tx_ref),
    )
    receipt = await inspect_request(inspect_req, Principal(user.id, "admin"), db)
    if receipt.approval_id:
        tx.reversal_request_id = uuid.UUID(receipt.request_id)
        await db.commit()
    return receipt.model_dump()
