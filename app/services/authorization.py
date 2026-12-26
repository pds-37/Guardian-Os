"""One authorization check for both inspection and execution. No detector inputs."""

import hashlib
import hmac
import json
from datetime import timezone

from fastapi import HTTPException
from sqlalchemy import false

from app.api.deps import Principal, authorize_agent
from app.core.config import settings
from app.models import Agent
from app.services.tools import is_registered

OPERATIONS = ("read", "create", "delete")


def grants(owner_id, operations=OPERATIONS, targets=("demo-note", "smoke-note")):
    return {"owner": str(owner_id), "operations": list(operations), "targets": list(targets)}


def check_owner(agent, user_id):
    if not user_id or not isinstance(agent.metadata_, dict) or agent.metadata_.get("owner") != str(user_id):
        raise HTTPException(403, "Agent outside operator scope")


def owner_scope(user_id):
    """SQLAlchemy filter restricting agent-backed queries to the owning operator."""
    if not user_id:
        return false()
    return Agent.metadata_["owner"].as_string() == str(user_id)


async def authorize_action(db, principal: Principal, agent_id, action):
    agent = await authorize_agent(db, principal, agent_id)
    check_owner(agent, principal.owner_id if principal.kind == "agent_key" else principal.id)
    if action is None:
        return None
    if not is_registered(action):
        return "Tool and operation are not in the server allowlist"
    scope = agent.metadata_
    operations, targets = scope.get("operations"), scope.get("targets")
    if not isinstance(operations, list) or action.operation not in operations:
        return "Operation outside agent permissions"
    if not isinstance(targets, list) or action.target not in targets:
        return "Resource outside agent scope"
    return None


def binding(event, execution, principal, approval=None):
    """Bind the action and its authorization context to one server-issued receipt."""
    payload = [
        "guardianos/action/v1",
        str(event.id),
        str(event.request_id),
        str(event.agent_id),
        str(principal.id),
        principal.kind,
        str(principal.owner_id),
        event.decision,
        execution.action_payload,
        execution.created_at.astimezone(timezone.utc).isoformat(),
        str(approval.id) if approval else None,
        approval.expires_at.astimezone(timezone.utc).isoformat() if approval else None,
        settings.APPROVAL_TTL_SECONDS,
    ]
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    return hmac.new(settings.JWT_SECRET_KEY.encode(), canonical, hashlib.sha256).hexdigest()
