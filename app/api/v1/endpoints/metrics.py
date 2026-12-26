from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc
from datetime import datetime, timedelta, timezone

from app.api.deps import require_admin
from app.db.session import get_db
from app.models.agent import Agent
from app.models.risk_event import RiskEvent
from app.models.user import User
from app.services.authorization import owner_scope

router = APIRouter()


async def _compute_dashboard_metrics(db: AsyncSession, user_id):
    one_hour_ago = datetime.now(timezone.utc) - timedelta(hours=1)
    scope = owner_scope(user_id)

    active_threats_query = (
        select(func.count(RiskEvent.id))
        .join(Agent, Agent.id == RiskEvent.agent_id)
        .where(RiskEvent.decision == "BLOCK", scope)
    )
    inspections_query = (
        select(func.count(RiskEvent.id))
        .join(Agent, Agent.id == RiskEvent.agent_id)
        .where(RiskEvent.created_at >= one_hour_ago, scope)
    )
    active_agents_query = select(func.count(Agent.id)).where(Agent.status == "active", scope)
    frozen_agents_query = select(func.count(Agent.id)).where(Agent.status == "suspended", scope)

    active_threats = await db.scalar(active_threats_query)
    inspections_hr = await db.scalar(inspections_query)
    active_agents = await db.scalar(active_agents_query)
    frozen_agents = await db.scalar(frozen_agents_query)

    alerts_query = (
        select(RiskEvent)
        .join(Agent, Agent.id == RiskEvent.agent_id)
        .where(RiskEvent.decision == "BLOCK", scope)
        .order_by(desc(RiskEvent.created_at))
        .limit(5)
    )
    alerts_result = await db.execute(alerts_query)
    alerts = alerts_result.scalars().all()

    recent_alerts = []
    for a in alerts:
        recent_alerts.append(
            {
                "id": str(a.id),
                "threat_type": a.threat_types[0] if a.threat_types else "UNKNOWN",
                "description": f"Agent {str(a.agent_id)[:8]} · inspection blocked",
                "risk": float(a.composite_score),
                "time": a.created_at.isoformat(),
            }
        )

    chart_query = (
        select(RiskEvent.created_at, RiskEvent.composite_score)
        .join(Agent, Agent.id == RiskEvent.agent_id)
        .where(scope)
        .order_by(desc(RiskEvent.created_at))
        .limit(10)
    )
    chart_result = await db.execute(chart_query)
    chart_rows = chart_result.all()

    chart_data = []
    for row in reversed(chart_rows):
        chart_data.append({"time": row[0].strftime("%H:%M:%S"), "risk": float(row[1])})

    return {
        "kpis": {
            "active_threats": active_threats or 0,
            "inspections_hr": inspections_hr or 0,
            "active_agents": active_agents or 0,
            "frozen_agents": frozen_agents or 0,
        },
        "recent_alerts": recent_alerts,
        "chart_data": chart_data,
    }


@router.get("/dashboard")
async def get_dashboard_metrics(user: User = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    return await _compute_dashboard_metrics(db, user.id)
