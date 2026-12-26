"""Deterministic synthetic payment transaction and correlated API-log simulator.

No real payment networks, cards, customer identities, or external HTTP calls are used.
"""

from datetime import datetime, timedelta, timezone
import random
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import OpsApiLog, OpsTransaction, OpsUatCase

PROFILES = ("none", "issuer_timeout_spike", "gateway_502_burst")
MERCHANTS = ("merch-alpha", "merch-beta", "merch-gamma")
RAILS = ("upi", "card", "netbanking")

DEFAULT_UAT_CASES = [
    (
        1,
        "Deterministic replay produces identical KPIs",
        "Running simulation with the same seed yields identical transactions and success/failure totals.",
    ),
    (
        2,
        "KPI metrics reconcile with SQL transaction rows",
        "Succeeded + failed + reversed equals total_transactions and success_rate matches row ratio.",
    ),
    (
        3,
        "Incident root-cause correlates API logs by correlation_id",
        "Detected incident returns matching failed transactions and upstream HTTP 504/502 log traces.",
    ),
    (
        4,
        "MIS CSV/XLSX exports neutralize spreadsheet formulas",
        "Formula prefixes (=, +, -, @, tab, CR) are neutralized in both CSV and XLSX outputs.",
    ),
    (
        5,
        "Mock reversal requires human approval and denies replay",
        "Pending execute returns 403; approved execute marks tx reversed (200); replay returns 409.",
    ),
]


async def ensure_default_uat_cases(db: AsyncSession, owner_id: uuid.UUID) -> int:
    tag = str(owner_id)[:6].upper()
    existing = set(
        (await db.scalars(select(OpsUatCase.case_key).where(OpsUatCase.owner_id == owner_id))).all()
    )
    added = 0
    for num, title, expected in DEFAULT_UAT_CASES:
        key = f"UAT-{tag}-{num:02d}"
        if key not in existing:
            db.add(
                OpsUatCase(
                    owner_id=owner_id,
                    case_key=key,
                    title=title,
                    status="pending",
                    expected_behavior=expected,
                )
            )
            added += 1
    return added


async def simulate_batch(
    db: AsyncSession,
    owner_id: uuid.UUID,
    *,
    seed: int = 42,
    batch_size: int = 60,
    incident_profile: str = "issuer_timeout_spike",
) -> dict:
    if incident_profile not in PROFILES:
        raise ValueError(f"Unsupported incident profile: {incident_profile}")
    rng = random.Random(seed)
    tag = str(owner_id)[:6].upper()
    batch_id = f"batch-{tag.lower()}-{seed}-{batch_size}-{incident_profile}"
    # Anchor window deterministically to a fixed UTC reference hour for reproducible trends.
    base_time = datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc)

    created_tx = 0
    created_logs = 0
    existing_refs = set(
        (await db.scalars(select(OpsTransaction.tx_ref).where(OpsTransaction.owner_id == owner_id))).all()
    )

    for idx in range(1, batch_size + 1):
        tx_ref = f"TX-{tag}-{seed}-{idx:04d}"
        if tx_ref in existing_refs:
            continue
        minute_offset = int((idx - 1) * 60 / max(batch_size, 1))
        ts = base_time + timedelta(minutes=minute_offset, seconds=rng.randint(0, 50))
        corr_id = f"corr-{tag.lower()}-{seed}-{idx:04d}"
        merchant = rng.choice(MERCHANTS)
        rail = rng.choice(RAILS)
        amount_cents = rng.randint(5000, 250000)

        status = "succeeded"
        error_code = None
        upstream = "issuer_adapter" if rail == "card" else "psp_switch"
        http_status = 200
        latency_ms = round(rng.uniform(110.0, 340.0), 1)

        if incident_profile == "issuer_timeout_spike" and 15 <= minute_offset <= 35:
            if rng.random() < 0.55:
                status = "failed"
                error_code = "ISSUER_TIMEOUT"
                upstream = "issuer_adapter"
                http_status = 504
                latency_ms = round(rng.uniform(2800.0, 5200.0), 1)
        elif incident_profile == "gateway_502_burst" and 25 <= minute_offset <= 45:
            if rng.random() < 0.52:
                status = "failed"
                error_code = "GATEWAY_BAD_GATEWAY"
                upstream = "acquirer_gateway"
                http_status = 502
                latency_ms = round(rng.uniform(900.0, 1900.0), 1)
        elif rng.random() < 0.05:
            status = "failed"
            error_code = "INSUFFICIENT_FUNDS"
            upstream = "issuer_adapter"
            http_status = 402
            latency_ms = round(rng.uniform(150.0, 380.0), 1)

        db.add(
            OpsTransaction(
                owner_id=owner_id,
                batch_id=batch_id,
                tx_ref=tx_ref,
                correlation_id=corr_id,
                merchant_id=merchant,
                rail=rail,
                currency="INR",
                amount_cents=amount_cents,
                status=status,
                error_code=error_code,
                latency_ms=latency_ms,
                created_at=ts,
            )
        )
        created_tx += 1

        # Correlated multi-hop API logs for root-cause attribution.
        hop1_latency = round(rng.uniform(15.0, 45.0), 1)
        hop2_latency = round(rng.uniform(20.0, 60.0), 1)
        logs = [
            OpsApiLog(
                owner_id=owner_id,
                correlation_id=corr_id,
                tx_ref=tx_ref,
                endpoint="/payments/authorize",
                upstream_component="api_gateway",
                http_status=http_status,
                latency_ms=round(latency_ms + hop1_latency + hop2_latency, 1),
                error_code=error_code,
                created_at=ts,
            ),
            OpsApiLog(
                owner_id=owner_id,
                correlation_id=corr_id,
                tx_ref=tx_ref,
                endpoint="/risk/score",
                upstream_component="risk_engine",
                http_status=200,
                latency_ms=hop2_latency,
                error_code=None,
                created_at=ts + timedelta(milliseconds=25),
            ),
            OpsApiLog(
                owner_id=owner_id,
                correlation_id=corr_id,
                tx_ref=tx_ref,
                endpoint=f"/{upstream}/charge",
                upstream_component=upstream,
                http_status=http_status,
                latency_ms=latency_ms,
                error_code=error_code,
                created_at=ts + timedelta(milliseconds=60),
            ),
        ]
        db.add_all(logs)
        created_logs += len(logs)

    uat_added = await ensure_default_uat_cases(db, owner_id)
    await db.commit()
    return {
        "batch_id": batch_id,
        "seed": seed,
        "incident_profile": incident_profile,
        "created_transactions": created_tx,
        "created_api_logs": created_logs,
        "uat_cases_added": uat_added,
        "synthetic": True,
    }
