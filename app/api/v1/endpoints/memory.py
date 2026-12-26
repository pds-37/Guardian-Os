from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
import uuid
from datetime import datetime
from typing import List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.db.session import get_db
from app.models.memory_object import MemoryObject
from app.models.agent import Agent
from typing import Literal, Annotated
from app.api.deps import require_admin
from app.services.audit import record_denied_event
from app.services.authorization import check_owner
from app.models import AuditLog
from pydantic import AwareDatetime

from app.services.memory.guardian import memory_guardian

Operator = Annotated[object, Depends(require_admin)]

router = APIRouter()


class MemoryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    layer: Literal["working", "long_term"]
    fact: str = Field(min_length=1, max_length=8000)
    source: str = Field(min_length=1, max_length=128)
    source_type: str = Field(min_length=1, max_length=32)


class MemoryResponse(BaseModel):
    id: uuid.UUID
    agent_id: uuid.UUID
    layer: str
    fact: str
    source: str
    hash: str
    parent_hash: str | None
    validation_status: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class RollbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    to_timestamp: AwareDatetime


class RollbackResponse(BaseModel):
    agent_id: uuid.UUID
    rolled_back_count: int
    status: str


async def _ensure_agent_owner(db: AsyncSession, agent: Agent, user_id):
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


@router.get("/{agent_id}", response_model=List[MemoryResponse])
async def get_memories(agent_id: uuid.UUID, user: Operator, db: AsyncSession = Depends(get_db)):
    agent = await db.get(Agent, agent_id)
    if agent is None:
        raise HTTPException(404, "Agent not found")
    await _ensure_agent_owner(db, agent, user.id)

    result = await db.execute(
        select(MemoryObject)
        .where(MemoryObject.agent_id == agent_id)
        .where(MemoryObject.is_active.is_(True))
        .order_by(MemoryObject.created_at.desc())
    )
    return result.scalars().all()


@router.post("/{agent_id}", response_model=MemoryResponse, status_code=status.HTTP_201_CREATED)
async def create_memory(
    agent_id: uuid.UUID, memory_in: MemoryCreate, user: Operator, db: AsyncSession = Depends(get_db)
):
    agent = await db.get(Agent, agent_id)
    if agent is None:
        raise HTTPException(404, "Agent not found")
    await _ensure_agent_owner(db, agent, user.id)

    if agent.status != "active":
        raise HTTPException(403, "Agent is suspended or revoked")
    return await memory_guardian.write_memory(
        db=db,
        agent_id=agent_id,
        layer=memory_in.layer,
        fact=memory_in.fact,
        source=memory_in.source,
        source_type=memory_in.source_type,
    )


@router.post("/{agent_id}/rollback", response_model=RollbackResponse)
async def rollback_memory(
    agent_id: uuid.UUID, req: RollbackRequest, user: Operator, db: AsyncSession = Depends(get_db)
):
    agent = await db.get(Agent, agent_id)
    if agent is None:
        raise HTTPException(404, "Agent not found")
    await _ensure_agent_owner(db, agent, user.id)

    if agent.status != "active":
        raise HTTPException(403, "Inactive agent")
    count = await memory_guardian.rollback(db, agent_id, req.to_timestamp)
    db.add(
        AuditLog(
            event_type="memory_rollback",
            actor_id=user.id,
            actor_type="admin",
            resource_type="agent",
            resource_id=str(agent_id),
            outcome="ROLLED_BACK",
            payload={"count": count, "to_timestamp": req.to_timestamp.isoformat()},
        )
    )
    await db.commit()
    return RollbackResponse(agent_id=agent_id, rolled_back_count=count, status="success")


class VerifyResponse(BaseModel):
    is_valid: bool
    tampered_count: int


@router.post("/{agent_id}/verify", response_model=VerifyResponse)
async def verify_memory(agent_id: uuid.UUID, user: Operator, db: AsyncSession = Depends(get_db)):
    agent = await db.get(Agent, agent_id)
    if agent is None:
        raise HTTPException(404, "Agent not found")
    await _ensure_agent_owner(db, agent, user.id)

    result = await db.execute(
        select(MemoryObject)
        .where(MemoryObject.agent_id == agent_id)
        .where(MemoryObject.is_active.is_(True))
        .order_by(MemoryObject.created_at.asc(), MemoryObject.id.asc())
    )
    memories = result.scalars().all()

    violations = memory_guardian.verify_chain(memories)
    tampered_count = len(violations)
    for mem in violations:
        audit = AuditLog(
            event_type="memory_integrity_violation",
            actor_id=user.id,
            actor_type="admin",
            resource_type="memory",
            resource_id=str(mem.id),
            outcome="TAMPERED",
            payload={"integrity": "failed"},
        )
        db.add(audit)

    if tampered_count > 0:
        await db.commit()

    return VerifyResponse(is_valid=(tampered_count == 0), tampered_count=tampered_count)
