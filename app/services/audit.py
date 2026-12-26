"""Sanitized control-plane audit helper. Never persist raw secrets, prompts, or payloads."""

import logging
import uuid

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditLog

ANONYMOUS_ACTOR_ID = uuid.UUID(int=0)
logger = logging.getLogger("guardianos.audit")


def add_audit_event(
    db: AsyncSession,
    *,
    event_type: str,
    actor_id: uuid.UUID,
    actor_type: str,
    outcome: str,
    resource_type: str,
    resource_id: str | None = None,
    risk_event_id: uuid.UUID | None = None,
    payload: dict | None = None,
) -> None:
    db.add(
        AuditLog(
            event_type=event_type[:64],
            actor_id=actor_id,
            actor_type=actor_type[:16],
            resource_type=resource_type[:64],
            resource_id=str(resource_id)[:512] if resource_id is not None else None,
            outcome=outcome[:16],
            risk_event_id=risk_event_id,
            payload=payload or {},
        )
    )


async def record_denied_event(
    db: AsyncSession,
    *,
    event_type: str = "authz_denied",
    actor_id: uuid.UUID,
    actor_type: str,
    outcome: str = "DENIED",
    resource_type: str,
    resource_id: str | None = None,
    risk_event_id: uuid.UUID | None = None,
    reason: str,
) -> None:
    """Best-effort commit of a sanitized denial event; never masks the HTTP 401/403 denial."""
    try:
        await db.rollback()
        add_audit_event(
            db,
            event_type=event_type,
            actor_id=actor_id,
            actor_type=actor_type,
            outcome=outcome,
            resource_type=resource_type,
            resource_id=resource_id,
            risk_event_id=risk_event_id,
            payload={"reason": reason[:64]},
        )
        await db.commit()
    except SQLAlchemyError:
        await db.rollback()
        logger.warning("Failed to record audit denial event (%s)", event_type)
