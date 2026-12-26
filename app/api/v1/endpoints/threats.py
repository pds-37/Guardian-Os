from fastapi import APIRouter, Depends
from typing import List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
import uuid
from datetime import datetime

from app.db.session import get_db
from app.api.deps import require_admin
from app.models.risk_event import RiskEvent
from app.services.authorization import owner_scope
from pydantic import BaseModel, ConfigDict

router = APIRouter()


class ThreatResponse(BaseModel):
    id: uuid.UUID
    agent_id: uuid.UUID
    request_id: uuid.UUID
    composite_score: float
    prompt_score: float
    tool_score: float
    memory_score: float
    identity_score: float
    behavior_score: float
    latency_ms: float
    decision: str
    threat_types: List[str]
    top_factors: dict
    created_at: datetime
    approval_id: uuid.UUID | None = None
    action_payload: dict | None = None

    model_config = ConfigDict(from_attributes=True)


@router.get("/", response_model=List[ThreatResponse])
async def get_threats(user=Depends(require_admin), db: AsyncSession = Depends(get_db)):
    from app.models.approval import Approval
    from app.models import Agent

    query = (
        select(
            RiskEvent,
            Approval.id.label("approval_id"),
            Approval.action_payload,
            Agent.metadata_.label("scope"),
        )
        .join(Agent, Agent.id == RiskEvent.agent_id)
        .outerjoin(Approval, Approval.risk_event_id == RiskEvent.id)
        .where(RiskEvent.decision.in_(["FLAG", "HUMAN_APPROVAL", "BLOCK"]), owner_scope(user.id))
        .order_by(desc(RiskEvent.created_at))
        .limit(100)
    )
    result = await db.execute(query)
    rows = result.all()

    threats = []
    for row in rows:
        re = row.RiskEvent
        threats.append(
            ThreatResponse(
                id=re.id,
                agent_id=re.agent_id,
                request_id=re.request_id,
                composite_score=float(re.composite_score),
                prompt_score=float(re.prompt_score),
                tool_score=float(re.tool_score),
                memory_score=float(re.memory_score),
                identity_score=float(re.identity_score),
                behavior_score=float(re.behavior_score),
                latency_ms=re.latency_ms,
                decision=re.decision,
                threat_types=re.threat_types,
                top_factors={k: v for k, v in re.top_factors.items() if k != "binding"},
                created_at=re.created_at,
                approval_id=row.approval_id,
                action_payload=row.action_payload if (row.scope or {}).get("owner") == str(user.id) else None,
            )
        )
    return threats
