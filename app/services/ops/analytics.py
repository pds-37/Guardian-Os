"""SQL-backed transaction KPIs, incident detection, and correlated root-cause investigation."""

from collections import defaultdict
import math
import statistics
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import OpsApiLog, OpsIncident, OpsTransaction

REMEDIATION_HINTS = {
    "ISSUER_TIMEOUT": (
        "Inspect issuer_adapter timeout thresholds, enable bounded retries with circuit breaker, "
        "and reconcile pending authorizations before initiating manual reversals."
    ),
    "GATEWAY_BAD_GATEWAY": (
        "Verify acquirer_gateway health and upstream TLS/connection pool exhaustion; fail over "
        "affected rails and run UAT regression checks after recovery."
    ),
    "INSUFFICIENT_FUNDS": (
        "Expected customer-side decline; no infrastructure failover required. Surface clear decline guidance."
    ),
}


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = max(0, min(len(ordered) - 1, math.ceil(len(ordered) * pct) - 1))
    return round(ordered[idx], 2)


async def compute_kpis(db: AsyncSession, owner_id: uuid.UUID) -> dict:
    rows = (
        await db.scalars(
            select(OpsTransaction)
            .where(OpsTransaction.owner_id == owner_id)
            .order_by(OpsTransaction.created_at.asc())
        )
    ).all()

    total = len(rows)
    succeeded = sum(1 for r in rows if r.status == "succeeded")
    failed = sum(1 for r in rows if r.status == "failed")
    reversed_count = sum(1 for r in rows if r.status == "reversed")
    succeeded_amount = sum(r.amount_cents for r in rows if r.status == "succeeded")
    reversed_amount = sum(r.amount_cents for r in rows if r.status == "reversed")
    latencies = [float(r.latency_ms) for r in rows]

    by_rail: dict[str, dict[str, int]] = defaultdict(lambda: {"succeeded": 0, "failed": 0, "reversed": 0})
    by_error: dict[str, int] = defaultdict(int)
    buckets: dict[str, dict[str, int]] = defaultdict(lambda: {"succeeded": 0, "failed": 0, "reversed": 0})

    for r in rows:
        by_rail[r.rail][r.status] += 1
        if r.error_code:
            by_error[r.error_code] += 1
        minute_bucket = (r.created_at.minute // 10) * 10
        label = f"{r.created_at.strftime('%H')}:{minute_bucket:02d}"
        buckets[label][r.status] += 1

    trend = [{"bucket": k, **v} for k, v in sorted(buckets.items())]
    return {
        "synthetic": True,
        "total_transactions": total,
        "succeeded": succeeded,
        "failed": failed,
        "reversed": reversed_count,
        "success_rate_pct": round(100.0 * succeeded / total, 2) if total else 0.0,
        "failure_rate_pct": round(100.0 * failed / total, 2) if total else 0.0,
        "succeeded_amount_cents": succeeded_amount,
        "reversed_amount_cents": reversed_amount,
        "latency_p50_ms": round(statistics.median(latencies), 2) if latencies else 0.0,
        "latency_p95_ms": _percentile(latencies, 0.95),
        "by_rail": dict(sorted(by_rail.items())),
        "by_error_code": dict(sorted(by_error.items(), key=lambda kv: (-kv[1], kv[0]))),
        "trend": trend,
    }


async def detect_incidents(db: AsyncSession, owner_id: uuid.UUID, min_failures: int = 3) -> list[OpsIncident]:
    failed_logs = (
        await db.execute(
            select(
                OpsApiLog.error_code,
                OpsApiLog.upstream_component,
                func.count(func.distinct(OpsApiLog.tx_ref)).label("affected"),
                func.avg(OpsApiLog.latency_ms).label("avg_latency"),
            )
            .where(
                OpsApiLog.owner_id == owner_id,
                OpsApiLog.error_code.is_not(None),
                OpsApiLog.upstream_component != "api_gateway",
            )
            .group_by(OpsApiLog.error_code, OpsApiLog.upstream_component)
        )
    ).all()

    tag = str(owner_id)[:6].upper()
    detected = []
    for error_code, upstream, affected, avg_latency in failed_logs:
        if affected < min_failures:
            continue
        severity = "high" if affected >= 10 else "medium" if affected >= 5 else "low"
        key = f"INC-{tag}-{error_code}-{upstream}"
        summary = (
            f"{affected} synthetic transactions failed with {error_code} at {upstream} "
            f"(avg upstream latency {round(float(avg_latency or 0.0), 1)} ms)."
        )
        inc = await db.scalar(
            select(OpsIncident).where(OpsIncident.incident_key == key, OpsIncident.owner_id == owner_id)
        )
        if inc is None:
            inc = OpsIncident(
                owner_id=owner_id,
                incident_key=key,
                title=f"{error_code} spike on {upstream}",
                status="open",
                severity=severity,
                error_code=error_code,
                upstream_component=upstream,
                affected_count=int(affected),
                root_cause_summary=summary,
            )
            db.add(inc)
        else:
            inc.severity = severity
            inc.affected_count = int(affected)
            inc.root_cause_summary = summary
        detected.append(inc)
    await db.commit()
    for inc in detected:
        await db.refresh(inc)
    return detected


async def investigate_incident(db: AsyncSession, owner_id: uuid.UUID, incident: OpsIncident) -> dict:
    total_failed = (
        await db.scalar(
            select(func.count(OpsTransaction.id)).where(
                OpsTransaction.owner_id == owner_id, OpsTransaction.status == "failed"
            )
        )
        or 0
    )
    error_logs = (
        await db.scalars(
            select(OpsApiLog)
            .where(
                OpsApiLog.owner_id == owner_id,
                OpsApiLog.error_code == incident.error_code,
                OpsApiLog.upstream_component == incident.upstream_component,
            )
            .order_by(OpsApiLog.created_at.asc())
        )
    ).all()
    corr_ids = sorted({log.correlation_id for log in error_logs})
    affected_txs = (
        (
            await db.scalars(
                select(OpsTransaction)
                .where(
                    OpsTransaction.owner_id == owner_id,
                    OpsTransaction.correlation_id.in_(corr_ids[:200]),
                )
                .order_by(OpsTransaction.created_at.asc())
            )
        ).all()
        if corr_ids
        else []
    )
    latencies = [float(log.latency_ms) for log in error_logs]
    share = round(100.0 * len(affected_txs) / total_failed, 2) if total_failed else 0.0
    sample_logs = [
        {
            "correlation_id": log.correlation_id,
            "tx_ref": log.tx_ref,
            "endpoint": log.endpoint,
            "upstream_component": log.upstream_component,
            "http_status": log.http_status,
            "latency_ms": log.latency_ms,
            "error_code": log.error_code,
            "created_at": log.created_at.isoformat(),
        }
        for log in error_logs[:15]
    ]
    return {
        "incident_id": str(incident.id),
        "incident_key": incident.incident_key,
        "status": incident.status,
        "severity": incident.severity,
        "error_code": incident.error_code,
        "dominant_upstream": incident.upstream_component,
        "affected_transactions": len(affected_txs),
        "total_failed_transactions": total_failed,
        "failure_share_pct": share,
        "avg_upstream_latency_ms": round(statistics.mean(latencies), 2) if latencies else 0.0,
        "max_upstream_latency_ms": round(max(latencies), 2) if latencies else 0.0,
        "sample_correlation_ids": corr_ids[:10],
        "correlated_logs": sample_logs,
        "root_cause_summary": incident.root_cause_summary,
        "recommended_action": REMEDIATION_HINTS.get(
            incident.error_code, "Inspect correlated upstream logs before taking remediation action."
        ),
        "synthetic": True,
    }
