from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from typing import List
import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db.session import get_db
from app.models.agent import Agent
from app.api.deps import require_admin
from app.services.audit import add_audit_event, record_denied_event
from app.services.authorization import check_owner, grants, owner_scope
from app.services.firewall.dlp import detect_sensitive
from typing import Literal, Annotated
from app.services.identity.spiffe import spiffe_service

router = APIRouter()


Operator = Annotated[object, Depends(require_admin)]
Resource = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]+$", min_length=1, max_length=80)]


class AgentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tenant_id: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    name: str = Field(min_length=1, max_length=80, pattern=r"^[a-zA-Z0-9_-]+$")
    trust_level: int = Field(default=1, ge=1, le=5, strict=True)
    operations: list[Literal["read", "create", "delete", "reverse"]] = Field(
        default_factory=lambda: ["read"], min_length=1, max_length=4
    )
    targets: list[Resource] = Field(default_factory=lambda: ["demo-note"], min_length=1, max_length=32)


class AgentResponse(BaseModel):
    id: uuid.UUID
    name: str
    spiffe_id: str
    trust_level: int
    status: str

    model_config = ConfigDict(from_attributes=True)


@router.get("/", response_model=List[AgentResponse])
async def get_agents(user: Operator, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Agent).where(owner_scope(user.id)))
    agents = result.scalars().all()
    return agents


@router.post("/", response_model=AgentResponse, status_code=status.HTTP_201_CREATED)
async def create_agent(agent_in: AgentCreate, user: Operator, db: AsyncSession = Depends(get_db)):
    spiffe_id = spiffe_service.generate_spiffe_id(agent_in.tenant_id, agent_in.name)

    # Check if agent exists
    result = await db.execute(select(Agent).where(Agent.spiffe_id == spiffe_id))
    if result.scalars().first():
        raise HTTPException(status_code=400, detail="Agent with this SPIFFE ID already exists")

    operations = list(dict.fromkeys(agent_in.operations))
    targets = list(dict.fromkeys(agent_in.targets))
    new_agent = Agent(
        name=agent_in.name,
        spiffe_id=spiffe_id,
        trust_level=agent_in.trust_level,
        metadata_=grants(user.id, operations, targets),
    )
    db.add(new_agent)
    try:
        await db.flush()
        add_audit_event(
            db,
            event_type="agent_created",
            actor_id=user.id,
            actor_type="admin",
            outcome="CREATED",
            resource_type="agent",
            resource_id=str(new_agent.id),
            payload={
                "operations": operations,
                "target_count": len(targets),
                "trust_level": agent_in.trust_level,
            },
        )
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "Agent name or identifier already in use") from None
    await db.refresh(new_agent)
    return new_agent


async def _ensure_owner(db: AsyncSession, agent: Agent, user_id):
    try:
        check_owner(agent, user_id)
    except HTTPException:
        await record_denied_event(
            db,
            actor_id=user_id,
            actor_type="admin",
            resource_type="agent",
            resource_id=str(agent.id),
            reason="owner_mismatch",
        )
        raise


@router.get("/{agent_id}", response_model=AgentResponse)
async def get_agent(agent_id: uuid.UUID, user: Operator, db: AsyncSession = Depends(get_db)):
    agent = await db.get(Agent, agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    await _ensure_owner(db, agent, user.id)
    return agent


@router.delete("/{agent_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_agent(agent_id: uuid.UUID, user: Operator, db: AsyncSession = Depends(get_db)):
    agent = await db.get(Agent, agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")

    await _ensure_owner(db, agent, user.id)
    # Revocation applies to the gateway; no certificate is issued or revoked.
    agent.status = "revoked"
    add_audit_event(
        db,
        event_type="agent_revoked",
        actor_id=user.id,
        actor_type="admin",
        outcome="REVOKED",
        resource_type="agent",
        resource_id=str(agent.id),
    )
    await db.commit()


@router.post("/{agent_id}/freeze", response_model=AgentResponse)
async def freeze_agent(agent_id: uuid.UUID, user: Operator, db: AsyncSession = Depends(get_db)):
    agent = await db.get(Agent, agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")

    await _ensure_owner(db, agent, user.id)
    if agent.status == "revoked":
        raise HTTPException(409, "Agent is permanently revoked")
    agent.status = "suspended"
    add_audit_event(
        db,
        event_type="agent_suspended",
        actor_id=user.id,
        actor_type="admin",
        outcome="SUSPENDED",
        resource_type="agent",
        resource_id=str(agent.id),
    )
    await db.commit()
    await db.refresh(agent)
    return agent


@router.post("/{agent_id}/resume", response_model=AgentResponse)
async def resume_agent(
    agent_id: uuid.UUID,
    user: Operator,
    reason: str = Query(min_length=1, max_length=256),
    db: AsyncSession = Depends(get_db),
):
    if not reason.strip():
        raise HTTPException(422, "A nonempty reason is required")
    if detect_sensitive(reason):
        raise HTTPException(422, "Sensitive content rejected from reason")
    agent = await db.get(Agent, agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")

    await _ensure_owner(db, agent, user.id)
    if agent.status == "revoked":
        raise HTTPException(409, "Revocation is permanent; register a new agent")
    agent.status = "active"
    add_audit_event(
        db,
        event_type="agent_resumed",
        actor_id=user.id,
        actor_type="admin",
        outcome="RESUMED",
        resource_type="agent",
        resource_id=str(agent.id),
        payload={"reason_length": len(reason.strip())},
    )
    await db.commit()
    await db.refresh(agent)
    return agent
