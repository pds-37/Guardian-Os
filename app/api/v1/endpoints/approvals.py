import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.deps import require_admin
from app.core.config import settings
from app.db.session import get_db
from app.models import Approval, User, Execution, Agent, RiskEvent
from app.schemas import ToolAction
from app.services.audit import record_denied_event
from app.services.authorization import check_owner
from app.services.firewall.dlp import detect_sensitive
from app.services.approvals.workflow import approval_workflow
from app.services.policy.engine import policy_engine
from app.services.tools import REGISTERED_ACTIONS, is_registered

router = APIRouter()


class ApprovalAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision_note: str | None = Field(default=None, max_length=1024)


class ApprovalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    risk_event_id: uuid.UUID
    action_type: str
    action_payload: dict
    status: str
    decided_at: datetime | None
    decision_note: str | None
    expires_at: datetime
    created_at: datetime
    agent_id: uuid.UUID | None = None
    request_id: uuid.UUID | None = None


@router.get("/", response_model=list[ApprovalResponse])
async def list_approvals(user: User = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    await approval_workflow.expire(db)
    rows = await db.execute(
        select(Approval, Execution.agent_id, Execution.request_id)
        .join(Execution, Execution.risk_event_id == Approval.risk_event_id)
        .join(Agent, Agent.id == Execution.agent_id)
        .where(Agent.metadata_["owner"].as_string() == str(user.id))
        .order_by((Approval.status == "pending").desc(), Approval.created_at.desc())
        .limit(500)
    )
    return [
        ApprovalResponse.model_validate(item).model_copy(
            update={"agent_id": agent_id, "request_id": request_id}
        )
        for item, agent_id, request_id in rows
    ]


async def decide(approval_id, action_in, decision, user, db):
    if action_in.decision_note and detect_sensitive(action_in.decision_note):
        raise HTTPException(422, "Sensitive content rejected from decision note")
    agent = await db.scalar(
        select(Agent)
        .join(Execution, Execution.agent_id == Agent.id)
        .join(Approval, Approval.risk_event_id == Execution.risk_event_id)
        .where(Approval.id == approval_id)
    )
    if agent is None:
        raise HTTPException(404, "Approval not found")
    try:
        check_owner(agent, user.id)
    except HTTPException:
        await record_denied_event(
            db,
            actor_id=user.id,
            actor_type="admin",
            resource_type="approval",
            resource_id=str(approval_id),
            reason="owner_mismatch",
        )
        raise
    if agent.status != "active":
        await record_denied_event(
            db,
            actor_id=user.id,
            actor_type="admin",
            resource_type="approval",
            resource_id=str(approval_id),
            reason=f"agent_{agent.status}",
        )
        raise HTTPException(403, "Inactive agent")
    if decision == "approved":
        approval = await db.get(Approval, approval_id)
        execution = await db.scalar(
            select(Execution).where(Execution.risk_event_id == approval.risk_event_id)
        )
        event = await db.get(RiskEvent, approval.risk_event_id)
        now = datetime.now(timezone.utc)
        if execution is None or event is None or event.decision != "HUMAN_APPROVAL":
            await record_denied_event(
                db,
                actor_id=user.id,
                actor_type="admin",
                resource_type="approval",
                resource_id=str(approval_id),
                risk_event_id=approval.risk_event_id,
                reason="approval_record_mismatch",
            )
            raise HTTPException(403, "Approval record does not match a reviewable inspection")
        if (
            execution.status != "pending"
            or (now - execution.created_at).total_seconds() >= settings.APPROVAL_TTL_SECONDS
        ):
            raise HTTPException(409, "Inspection is no longer pending or has expired")
        if (
            event.request_id != execution.request_id
            or event.agent_id != execution.agent_id
            or approval.action_payload != execution.action_payload
        ):
            await record_denied_event(
                db,
                actor_id=user.id,
                actor_type="admin",
                resource_type="approval",
                resource_id=str(approval_id),
                risk_event_id=approval.risk_event_id,
                reason="approval_payload_mismatch",
            )
            raise HTTPException(403, "Approval payload mismatch")
        try:
            action = ToolAction.model_validate(execution.action_payload)
        except Exception:
            await record_denied_event(
                db,
                actor_id=user.id,
                actor_type="admin",
                resource_type="approval",
                resource_id=str(approval_id),
                risk_event_id=approval.risk_event_id,
                reason="approval_payload_invalid",
            )
            raise HTTPException(403, "Approval payload failed validation") from None
        if (
            approval.action_type != action.tool
            or not is_registered(action)
            or detect_sensitive(" ".join(action.model_dump().values()))
            or policy_engine.evaluate(REGISTERED_ACTIONS[(action.tool, action.operation)]) != "HUMAN_APPROVAL"
        ):
            await record_denied_event(
                db,
                actor_id=user.id,
                actor_type="admin",
                resource_type="approval",
                resource_id=str(approval_id),
                risk_event_id=approval.risk_event_id,
                reason="approval_policy_changed",
            )
            raise HTTPException(403, "Action is no longer eligible for approval under current policy")
    try:
        result = await approval_workflow.decide_approval(
            db, approval_id, decision, action_in.decision_note, user.id
        )
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None
    if result is None:
        raise HTTPException(404, "Approval not found")
    return result


@router.post("/{approval_id}/approve", response_model=ApprovalResponse)
async def approve_action(
    approval_id: uuid.UUID,
    action_in: ApprovalAction,
    user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    return await decide(approval_id, action_in, "approved", user, db)


@router.post("/{approval_id}/reject", response_model=ApprovalResponse)
async def reject_action(
    approval_id: uuid.UUID,
    action_in: ApprovalAction,
    user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    return await decide(approval_id, action_in, "rejected", user, db)
