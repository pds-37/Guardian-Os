import time
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import Principal
from app.services.authorization import authorize_action, binding
from app.core.config import settings
from app.models import Approval, AuditLog, Execution, RiskEvent
from app.schemas import InspectRequest, InspectResponse
from app.services.firewall.classifier import classifier
from app.services.firewall.dlp import detect_sensitive
from app.services.firewall.normalization import normalize
from app.services.firewall.regex_engine import regex_engine
from app.services.policy.engine import policy_engine
from app.services.risk.action_analyzer import action_analyzer
from app.services.risk.engine import risk_engine


async def inspect_request(
    request: InspectRequest, principal: Principal, db: AsyncSession, *, text_signals=True
) -> InspectResponse:
    start = time.perf_counter()
    action = request.action
    denial = await authorize_action(db, principal, request.agent_id, action)
    # Inspect all parameters as well as untrusted text; a benign prompt cannot hide a malicious action.
    text = normalize(
        (request.prompt or request.raw_text or "")
        + " "
        + (" ".join(action.model_dump().values()) if action else "")
    )
    try:
        # Only the isolated, fixed demo can disable text signals. The HTTP schema has no such field.
        rules = (
            regex_engine.evaluate(text)
            if text_signals
            else {"max_severity": 0, "threat_categories": [], "matched_rules": []}
        )
        heuristic = classifier.predict(text) if text_signals else {"risk_score": 0, "label": "SAFE"}
        sensitive = detect_sensitive(text)
        tool = action_analyzer.analyze(action.model_dump() if action else None)
        registered = tool["registered"]
        risk = risk_engine.calculate_risk(
            prompt_risk=rules["max_severity"],
            semantic_risk=heuristic["risk_score"],
            tool_risk=tool["risk_score"],
            rule_severity=rules["max_severity"],
        )
        # Risk is a triage heuristic. Authorization and tool registration are independent hard gates.
        if denial or not registered or sensitive:
            risk["risk_score"], risk["risk_level"] = 100.0, "HIGH"
        decision = policy_engine.evaluate(risk["risk_score"])
        if decision not in {"ALLOW", "FLAG", "HUMAN_APPROVAL", "BLOCK"}:
            raise ValueError("Invalid policy result")
        if denial or not registered or sensitive:
            decision = "BLOCK"
    except Exception:
        # No allow response, approval or execution exists if detection fails.
        raise HTTPException(503, "Inspection unavailable; action denied") from None

    categories = list(rules["threat_categories"])
    reasons = list(risk["reasons"])
    reasons.extend(f"Rule: {r['name']}" for r in rules["matched_rules"])
    if sensitive:
        categories.append("SENSITIVE_DATA")
        reasons.extend(f"Sensitive data pattern: {name}" for name in sensitive)
    if not registered:
        categories.append("UNREGISTERED_TOOL")
        reasons.append("Tool and operation are not in the server allowlist")
    if denial and registered:
        categories.append("OUT_OF_SCOPE")
        reasons.append(denial)
    if heuristic["label"] != "SAFE":
        categories.append(heuristic["label"])
    if action:
        reasons.append(f"Tool action risk: {tool['risk_score']:g}/100")
    reasons = sorted(set(reasons))
    req_id, event_id = uuid.uuid4(), uuid.uuid4()
    event = RiskEvent(
        id=event_id,
        agent_id=request.agent_id,
        request_id=req_id,
        prompt_score=rules["max_severity"] / 100,
        tool_score=tool["risk_score"] / 100,
        memory_score=0,
        identity_score=0,
        behavior_score=0,
        composite_score=risk["risk_score"] / 100,
        decision=decision,
        threat_types=sorted(set(categories)),
        top_factors={
            "reasons": reasons,
            "tool": action.tool
            if action and registered and not sensitive
            else ("unregistered" if action else "chat"),
            "context_type": request.context_type,
            "detector_mode": "heuristic" if text_signals else "text_signals_off",
        },
        latency_ms=round((time.perf_counter() - start) * 1000, 2),
    )
    db.add(event)
    await db.flush()
    approval_id = None
    # Raw prompts and blocked action contents are never persisted.
    if action and decision in {"ALLOW", "FLAG", "HUMAN_APPROVAL"}:
        issued = datetime.now(timezone.utc)
        execution = Execution(
            request_id=req_id,
            risk_event_id=event_id,
            agent_id=request.agent_id,
            principal_id=principal.id,
            created_at=issued,
            action_payload=action.model_dump(),
        )
        db.add(execution)
        approval = None
    if decision == "HUMAN_APPROVAL" and action is not None:
        approval_id = uuid.uuid4()
        approval = Approval(
            id=approval_id,
            risk_event_id=event_id,
            action_type=action.tool,
            action_payload=action.model_dump(),
            status="pending",
            expires_at=issued + timedelta(seconds=settings.APPROVAL_TTL_SECONDS),
        )
        db.add(approval)
    if action and decision != "BLOCK":
        event.top_factors = {**event.top_factors, "binding": binding(event, execution, principal, approval)}
    db.add(
        AuditLog(
            event_type="security_inspection",
            actor_id=principal.id,
            actor_type=principal.kind,
            resource_type="inspection",
            resource_id=str(req_id),
            outcome=decision,
            risk_event_id=event_id,
            payload={"risk_score": risk["risk_score"], "reasons": reasons},
        )
    )
    await db.commit()  # Atomic decision, approval and audit BEFORE returning an actionable result.
    return InspectResponse(
        request_id=str(req_id),
        risk_score=risk["risk_score"],
        risk_level=risk["risk_level"],
        decision=decision,
        reasons=reasons,
        approval_id=str(approval_id) if approval_id else None,
        detector_mode="heuristic" if text_signals else "text_signals_off",
        executable=bool(action and decision in ("ALLOW", "FLAG")),
    )
