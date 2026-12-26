import uuid
from sqlalchemy import Column, String, text, Uuid, JSON
from app.models.base import Base, UTCDateTime, utc_now


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    event_type = Column(String(64), nullable=False)
    actor_id = Column(Uuid(as_uuid=True), nullable=False)
    actor_type = Column(String(16), nullable=False)
    resource_type = Column(String(64))
    resource_id = Column(String(512))
    outcome = Column(String(16), nullable=False)
    risk_event_id = Column(Uuid(as_uuid=True))  # no FK to avoid constraint issues during tests
    payload = Column(JSON, default=dict, server_default=text("'{}'"))
    ip_address = Column(String(64))
    created_at = Column(
        UTCDateTime(timezone=True), nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )
