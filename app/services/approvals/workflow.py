from datetime import datetime, timezone
from sqlalchemy import update
from app.models import Approval, AuditLog


class ApprovalWorkflowService:
    async def decide_approval(self, db, approval_id, decision, decision_note=None, reviewer_id=None):
        if decision not in ("approved", "rejected") or reviewer_id is None:
            raise ValueError("A verified reviewer and valid decision are required")
        approval = await db.get(Approval, approval_id)
        if approval is None:
            return None
        now = datetime.now(timezone.utc)
        if approval.expires_at <= now:
            await db.execute(
                update(Approval)
                .where(Approval.id == approval_id, Approval.status == "pending")
                .values(status="expired")
            )
            await db.commit()
            raise ValueError("Approval request has expired")
        claimed = await db.execute(
            update(Approval)
            .where(Approval.id == approval_id, Approval.status == "pending", Approval.expires_at > now)
            .values(status=decision, decided_at=now, decision_note=decision_note, assigned_to=reviewer_id)
        )
        if claimed.rowcount != 1:
            raise ValueError("Approval has already been decided or expired")
        # Preserve the original risk decision; approval is a separate, auditable state.
        db.add(
            AuditLog(
                event_type="human_approval_decision",
                actor_id=reviewer_id,
                actor_type="admin",
                resource_type="approval",
                resource_id=str(approval_id),
                outcome=decision.upper(),
                risk_event_id=approval.risk_event_id,
                payload={"decision": decision},
            )
        )
        await db.commit()
        await db.refresh(approval)
        return approval

    async def expire(self, db):
        result = await db.execute(
            update(Approval)
            .where(Approval.status == "pending", Approval.expires_at <= datetime.now(timezone.utc))
            .values(status="expired")
        )
        await db.commit()
        return result.rowcount


approval_workflow = ApprovalWorkflowService()
