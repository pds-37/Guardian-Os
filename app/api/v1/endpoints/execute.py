import uuid
import hmac
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import Principal, get_principal
from app.services.audit import record_denied_event
from app.services.authorization import authorize_action, binding
from app.core.config import settings
from app.db.session import get_db
from app.models import Approval, AuditLog, Execution, RiskEvent, User
from app.schemas import ToolAction
from app.services.firewall.dlp import detect_sensitive
from app.services.tools import REGISTERED_ACTIONS, is_registered, run_mock_tool
from app.services.policy.engine import policy_engine

router = APIRouter()


@router.post("/execute/{request_id}")
async def execute_action(
    request_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(get_principal),
    db: AsyncSession = Depends(get_db),
):
    if await request.body():
        raise HTTPException(422, "Execution takes no body; the inspected action is immutable")
    return await execute_stored(request_id, principal, db)


async def execute_stored(request_id: uuid.UUID, principal: Principal, db: AsyncSession):
    execution = await db.get(Execution, request_id)
    if execution is None or execution.principal_id != principal.id:
        raise HTTPException(404, "Executable request not found")
    action = ToolAction.model_validate(execution.action_payload)
    denial = await authorize_action(db, principal, execution.agent_id, action)
    if denial:
        await record_denied_event(
            db,
            actor_id=principal.id,
            actor_type=principal.kind,
            resource_type="execution",
            resource_id=str(request_id),
            risk_event_id=execution.risk_event_id,
            reason="execution_scope_denied",
        )
        raise HTTPException(403, denial)
    event = await db.get(RiskEvent, execution.risk_event_id)
    if event is None or event.request_id != request_id or event.agent_id != execution.agent_id:
        await record_denied_event(
            db,
            actor_id=principal.id,
            actor_type=principal.kind,
            resource_type="execution",
            resource_id=str(request_id),
            reason="inspection_record_mismatch",
        )
        raise HTTPException(403, "Inspection record mismatch")
    now = datetime.now(timezone.utc)
    if (now - execution.created_at).total_seconds() >= settings.APPROVAL_TTL_SECONDS:
        raise HTTPException(409, "Inspection has expired; inspect again")
    approval = None
    if event.decision == "HUMAN_APPROVAL":
        approval = await db.scalar(select(Approval).where(Approval.risk_event_id == event.id))
        if (
            approval is None
            or approval.status != "approved"
            or approval.assigned_to is None
            or approval.action_type != action.tool
            or approval.expires_at <= now
            or approval.action_payload != execution.action_payload
        ):
            raise HTTPException(403, "An unexpired human approval is required")
        reviewer = await db.get(User, approval.assigned_to)
        expected_owner = principal.owner_id if principal.kind == "agent_key" else principal.id
        if reviewer is None or reviewer.role != "admin" or reviewer.id != expected_owner:
            await record_denied_event(
                db,
                actor_id=principal.id,
                actor_type=principal.kind,
                resource_type="execution",
                resource_id=str(request_id),
                risk_event_id=event.id,
                reason="reviewer_unauthorized",
            )
            raise HTTPException(403, "Approving administrator is no longer authorized")
    elif event.decision not in ("ALLOW", "FLAG"):
        await record_denied_event(
            db,
            actor_id=principal.id,
            actor_type=principal.kind,
            resource_type="execution",
            resource_id=str(request_id),
            risk_event_id=event.id,
            reason="decision_not_executable",
        )
        raise HTTPException(403, "Action denied by policy")
    stored_binding = event.top_factors.get("binding") if isinstance(event.top_factors, dict) else None
    expected = binding(event, execution, principal, approval)
    if not isinstance(stored_binding, str) or not hmac.compare_digest(stored_binding, expected):
        await record_denied_event(
            db,
            actor_id=principal.id,
            actor_type=principal.kind,
            resource_type="execution",
            resource_id=str(request_id),
            risk_event_id=event.id,
            reason="binding_mismatch",
        )
        raise HTTPException(403, "Inspection binding mismatch")
    if not is_registered(action) or detect_sensitive(" ".join(action.model_dump().values())):
        await record_denied_event(
            db,
            actor_id=principal.id,
            actor_type=principal.kind,
            resource_type="execution",
            resource_id=str(request_id),
            risk_event_id=event.id,
            reason="tool_policy_or_dlp_denied",
        )
        raise HTTPException(403, "Action denied by current tool policy")
    current = policy_engine.evaluate(REGISTERED_ACTIONS[(action.tool, action.operation)])
    if current not in ("ALLOW", "FLAG") and not (current == event.decision == "HUMAN_APPROVAL"):
        await record_denied_event(
            db,
            actor_id=principal.id,
            actor_type=principal.kind,
            resource_type="execution",
            resource_id=str(request_id),
            risk_event_id=event.id,
            reason="tool_policy_changed",
        )
        raise HTTPException(403, "Tool policy changed. Inspect again.")
    # Conditional claim plus mock effect and audit in one transaction. Replay loses the claim.
    claimed = await db.execute(
        update(Execution)
        .where(Execution.request_id == request_id, Execution.status == "pending")
        .values(status="executed")
    )
    if claimed.rowcount != 1:
        raise HTTPException(409, "Request has already been executed")
    result = await run_mock_tool(db, execution.agent_id, action)
    execution.result = {k: v for k, v in result.items() if k != "content"}
    db.add(
        AuditLog(
            event_type="mock_tool_execution",
            actor_id=principal.id,
            actor_type=principal.kind,
            resource_type="execution",
            resource_id=str(request_id),
            outcome="EXECUTED",
            risk_event_id=event.id,
            payload={"tool": action.tool, "operation": action.operation},
        )
    )
    await db.commit()
    return {"request_id": str(request_id), "status": "executed", "result": result}
