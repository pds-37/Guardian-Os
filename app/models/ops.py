"""Synthetic payment operations models (zero real funds or customer data)."""

import uuid

from sqlalchemy import Column, Float, ForeignKey, Integer, String, Uuid, text

from app.models.base import Base, UTCDateTime, utc_now


class OpsTransaction(Base):
    __tablename__ = "ops_transactions"

    id = Column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_id = Column(Uuid(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    batch_id = Column(String(64), nullable=False, index=True)
    tx_ref = Column(String(64), nullable=False, unique=True, index=True)
    correlation_id = Column(String(64), nullable=False, index=True)
    merchant_id = Column(String(64), nullable=False)
    rail = Column(String(32), nullable=False)
    currency = Column(String(8), nullable=False, server_default="INR")
    amount_cents = Column(Integer, nullable=False)
    status = Column(String(24), nullable=False, index=True)
    error_code = Column(String(64), nullable=True)
    latency_ms = Column(Float, nullable=False)
    reversal_request_id = Column(Uuid(as_uuid=True), nullable=True)
    created_at = Column(
        UTCDateTime(timezone=True), nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )


class OpsApiLog(Base):
    __tablename__ = "ops_api_logs"

    id = Column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_id = Column(Uuid(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    correlation_id = Column(String(64), nullable=False, index=True)
    tx_ref = Column(String(64), nullable=False, index=True)
    endpoint = Column(String(128), nullable=False)
    upstream_component = Column(String(64), nullable=False, index=True)
    http_status = Column(Integer, nullable=False)
    latency_ms = Column(Float, nullable=False)
    error_code = Column(String(64), nullable=True)
    created_at = Column(
        UTCDateTime(timezone=True), nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )


class OpsIncident(Base):
    __tablename__ = "ops_incidents"

    id = Column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_id = Column(Uuid(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    incident_key = Column(String(128), nullable=False, unique=True)
    title = Column(String(200), nullable=False)
    status = Column(String(24), nullable=False, server_default="open")
    severity = Column(String(16), nullable=False)
    error_code = Column(String(64), nullable=False)
    upstream_component = Column(String(64), nullable=False)
    affected_count = Column(Integer, nullable=False)
    root_cause_summary = Column(String(1024), nullable=False)
    resolution_note = Column(String(1024), nullable=True)
    created_at = Column(
        UTCDateTime(timezone=True), nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at = Column(
        UTCDateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        server_default=text("CURRENT_TIMESTAMP"),
    )


class OpsUatCase(Base):
    __tablename__ = "ops_uat_cases"

    id = Column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_id = Column(Uuid(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    case_key = Column(String(64), nullable=False, unique=True)
    title = Column(String(200), nullable=False)
    status = Column(String(24), nullable=False, server_default="pending")
    expected_behavior = Column(String(512), nullable=False)
    actual_result = Column(String(512), nullable=True)
    linked_incident_id = Column(Uuid(as_uuid=True), nullable=True)
    updated_at = Column(
        UTCDateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        server_default=text("CURRENT_TIMESTAMP"),
    )
