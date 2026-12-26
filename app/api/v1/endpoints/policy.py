from app.services.policy.engine import policy_engine
from fastapi import APIRouter
from app.core.config import settings
from app.services.tools import REGISTERED_ACTIONS

router = APIRouter()


@router.get("")
async def effective_policy():
    return {
        "mode": "local_mock_demo",
        "detector": "regex_and_heuristics",
        "thresholds": policy_engine.describe(),
        "inspection_ttl_seconds": settings.APPROVAL_TTL_SECONDS,
        "registration_enabled": settings.ENABLE_REGISTRATION,
        "tools": [
            {"tool": tool, "operation": op, "risk": risk} for (tool, op), risk in REGISTERED_ACTIONS.items()
        ],
        "unknown_actions": "BLOCK",
        "failure_behavior": "deny",
        "raw_prompt_retention": False,
    }
