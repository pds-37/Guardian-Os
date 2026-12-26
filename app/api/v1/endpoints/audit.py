from fastapi import APIRouter, Depends
from typing import List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import and_, desc, or_, select
import uuid
from datetime import datetime, timezone
from app.api.deps import require_admin
from app.core.config import settings
from pydantic import BaseModel
from app.db.session import get_db
from app.models.agent import Agent
from app.models.risk_event import RiskEvent
from app.models.approval import Approval
from app.models.audit_log import AuditLog
from app.models.execution import Execution
from app.models.user import User
from app.services.authorization import owner_scope

router = APIRouter()


@router.get("/records")
async def get_operation_records(user: User = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    query = (
        select(AuditLog)
        .outerjoin(RiskEvent, RiskEvent.id == AuditLog.risk_event_id)
        .outerjoin(Agent, Agent.id == RiskEvent.agent_id)
        .where(
            or_(
                and_(AuditLog.risk_event_id.is_not(None), owner_scope(user.id)),
                and_(AuditLog.risk_event_id.is_(None), AuditLog.actor_id == user.id),
            )
        )
        .order_by(AuditLog.created_at.desc())
        .limit(500)
    )
    records = (await db.scalars(query)).all()
    return [
        {
            "id": str(r.id),
            "event_type": r.event_type,
            "actor_id": str(r.actor_id),
            "resource_id": r.resource_id,
            "outcome": r.outcome,
            "created_at": r.created_at,
            "payload": r.payload,
        }
        for r in records
    ]


class AuditEvent(BaseModel):
    id: uuid.UUID
    agent_id: uuid.UUID
    created_at: datetime
    threat_types: List[str]
    composite_score: float
    decision: str
    request_id: uuid.UUID
    execution_status: str | None = None
    approval_status: Optional[str] = None
    approval_decided_at: Optional[datetime] = None


@router.get("/", response_model=List[AuditEvent])
async def get_audit_logs(user: User = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    query = (
        select(
            RiskEvent,
            Approval.status.label("approval_status"),
            Approval.expires_at,
            Execution.status.label("execution_status"),
            Execution.created_at.label("execution_created_at"),
            Approval.decided_at.label("approval_decided_at"),
        )
        .join(Agent, Agent.id == RiskEvent.agent_id)
        .outerjoin(Execution, Execution.risk_event_id == RiskEvent.id)
        .outerjoin(Approval, Approval.risk_event_id == RiskEvent.id)
        .where(owner_scope(user.id))
        .order_by(desc(RiskEvent.created_at))
        .limit(500)
    )
    result = await db.execute(query)
    rows = result.all()

    now = datetime.now(timezone.utc)
    events = []
    for row in rows:
        re = row.RiskEvent
        execution_status = row.execution_status
        if execution_status == "pending":
            if row.approval_status == "rejected":
                execution_status = "denied"
            elif (now - row.execution_created_at).total_seconds() >= settings.APPROVAL_TTL_SECONDS or (
                row.expires_at and row.expires_at <= now
            ):
                execution_status = "expired"
        events.append(
            AuditEvent(
                id=re.id,
                agent_id=re.agent_id,
                created_at=re.created_at,
                threat_types=re.threat_types,
                composite_score=float(re.composite_score),
                decision=re.decision,
                request_id=re.request_id,
                execution_status=execution_status,
                approval_status="expired"
                if row.approval_status == "pending" and row.expires_at <= now
                else row.approval_status,
                approval_decided_at=row.approval_decided_at,
            )
        )
    return events
