"""Topology derived from actual SQL audit records; no fabricated fallback nodes."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.deps import require_admin
from app.db.session import get_db
from app.models import Agent, RiskEvent, User
from app.services.authorization import owner_scope

router = APIRouter()


@router.get("/topology")
async def get_graph_topology(user: User = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    scope = owner_scope(user.id)
    agents = (await db.scalars(select(Agent).where(scope).limit(200))).all()
    events = (
        await db.scalars(
            select(RiskEvent)
            .join(Agent, Agent.id == RiskEvent.agent_id)
            .where(scope)
            .order_by(RiskEvent.created_at.desc())
            .limit(100)
        )
    ).all()
    elements = [{"data": {"id": str(a.id), "label": a.name, "type": "Agent"}} for a in agents]
    seen = {str(a.id) for a in agents}
    for event in events:
        if str(event.agent_id) not in seen:
            continue
        tool = "tool:" + event.top_factors.get("tool", "chat")
        if tool not in seen:
            elements.append({"data": {"id": tool, "label": tool[5:], "type": "Tool"}})
            seen.add(tool)
        elements.append(
            {
                "data": {
                    "id": str(event.id),
                    "source": str(event.agent_id),
                    "target": tool,
                    "label": event.decision,
                }
            }
        )
    return elements
