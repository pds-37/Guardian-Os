import hashlib
import secrets
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.services.audit import add_audit_event, record_denied_event
from app.services.authorization import check_owner
from app.services.firewall.dlp import detect_sensitive
from app.db.session import get_db
from app.models import Agent, ApiKey, User

router = APIRouter()


class ApiKeyCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=80, strict=True)
    agent_id: uuid.UUID


@router.get("")
async def list_keys(user: User = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    keys = (await db.scalars(select(ApiKey).where(ApiKey.user_id == user.id))).all()
    return [
        {
            "id": str(k.id),
            "agent_id": str(k.agent_id),
            "name": k.name,
            "prefix": k.prefix,
            "is_active": k.is_active,
        }
        for k in keys
    ]


@router.post("", status_code=201)
async def create_key(
    payload: ApiKeyCreate, user: User = Depends(require_admin), db: AsyncSession = Depends(get_db)
):
    if not payload.name.strip():
        raise HTTPException(422, "A nonempty key name is required")
    if detect_sensitive(payload.name):
        raise HTTPException(422, "Sensitive content rejected from key name")
    agent = await db.get(Agent, payload.agent_id)
    if agent is None or agent.status != "active":
        raise HTTPException(400, "Select an active registered agent")
    try:
        check_owner(agent, user.id)
    except HTTPException:
        await record_denied_event(
            db,
            actor_id=user.id,
            actor_type="admin",
            resource_type="agent",
            resource_id=str(agent.id),
            reason="owner_mismatch",
        )
        raise
    raw = "sk-gos-" + secrets.token_urlsafe(32)
    key = ApiKey(
        user_id=user.id,
        agent_id=agent.id,
        key_hash=hashlib.sha256(raw.encode()).hexdigest(),
        prefix=raw[:12],
        name=payload.name.strip(),
    )
    db.add(key)
    await db.flush()
    add_audit_event(
        db,
        event_type="api_key_created",
        actor_id=user.id,
        actor_type="admin",
        outcome="CREATED",
        resource_type="api_key",
        resource_id=str(key.id),
        payload={"agent_id": str(agent.id), "prefix": key.prefix},
    )
    await db.commit()
    return {"id": str(key.id), "name": key.name, "raw_key": raw}


@router.delete("/{key_id}", status_code=204)
async def revoke_key(
    key_id: uuid.UUID, user: User = Depends(require_admin), db: AsyncSession = Depends(get_db)
):
    key = await db.get(ApiKey, key_id)
    if key is None or key.user_id != user.id:
        await record_denied_event(
            db,
            actor_id=user.id,
            actor_type="admin",
            resource_type="api_key",
            resource_id=str(key_id),
            reason="key_not_owned_or_missing",
        )
        raise HTTPException(404, "Key not found")
    key.is_active = False
    add_audit_event(
        db,
        event_type="api_key_revoked",
        actor_id=user.id,
        actor_type="admin",
        outcome="REVOKED",
        resource_type="api_key",
        resource_id=str(key.id),
        payload={"agent_id": str(key.agent_id), "prefix": key.prefix},
    )
    await db.commit()
