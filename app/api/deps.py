import hashlib
import uuid
from dataclasses import dataclass

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_access_token
from app.db.session import get_db
from app.models import Agent, ApiKey, User
from app.services.audit import ANONYMOUS_ACTOR_ID, record_denied_event

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/v1/auth/login")


async def get_current_user(token: str = Depends(oauth2_scheme), db: AsyncSession = Depends(get_db)):
    try:
        user_id = decode_access_token(token)
    except (jwt.InvalidTokenError, ValueError, TypeError, KeyError):
        raise HTTPException(401, "Invalid or expired session", headers={"WWW-Authenticate": "Bearer"})
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(401, "Invalid or expired session")
    return user


async def require_admin(user: User = Depends(get_current_user)):
    if user.role != "admin":
        raise HTTPException(403, "Administrator access required")
    return user


@dataclass
class Principal:
    id: uuid.UUID
    kind: str
    agent_id: uuid.UUID | None = None
    owner_id: uuid.UUID | None = None


async def get_principal(token: str = Depends(oauth2_scheme), db: AsyncSession = Depends(get_db)):
    if token.startswith("sk-gos-"):
        key = await db.scalar(
            select(ApiKey).where(
                ApiKey.key_hash == hashlib.sha256(token.encode()).hexdigest(), ApiKey.is_active.is_(True)
            )
        )
        if key is None or key.agent_id is None:
            await record_denied_event(
                db,
                event_type="auth_key_denied",
                actor_id=ANONYMOUS_ACTOR_ID,
                actor_type="agent_key",
                resource_type="api_key",
                reason="invalid_or_revoked_key",
            )
            raise HTTPException(401, "Invalid agent key")
        owner = await db.get(User, key.user_id)
        if owner is None or owner.role != "admin":
            await record_denied_event(
                db,
                actor_id=key.id,
                actor_type="agent_key",
                resource_type="api_key",
                resource_id=str(key.id),
                reason="issuer_unauthorized",
            )
            raise HTTPException(403, "Key issuer is no longer authorized")
        return Principal(key.id, "agent_key", key.agent_id, key.user_id)
    user = await get_current_user(token, db)
    if user.role != "admin":
        await record_denied_event(
            db,
            actor_id=user.id,
            actor_type=user.role,
            resource_type="session",
            reason="admin_required",
        )
        raise HTTPException(403, "Administrator access required")
    return Principal(user.id, "admin")


async def authorize_agent(db: AsyncSession, principal: Principal, agent_id: uuid.UUID) -> Agent:
    if principal.agent_id is not None and principal.agent_id != agent_id:
        await record_denied_event(
            db,
            actor_id=principal.id,
            actor_type=principal.kind,
            resource_type="agent",
            resource_id=str(agent_id),
            reason="agent_scope_mismatch",
        )
        raise HTTPException(403, "Key is scoped to another agent")
    agent = await db.get(Agent, agent_id)
    if agent is None:
        raise HTTPException(404, "Agent not found")
    if agent.status != "active":
        await record_denied_event(
            db,
            actor_id=principal.id,
            actor_type=principal.kind,
            resource_type="agent",
            resource_id=str(agent_id),
            reason=f"agent_{agent.status}",
        )
        raise HTTPException(403, "Agent is suspended or revoked")
    return agent
