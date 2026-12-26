import uuid
from sqlalchemy import Column, String, text, JSON, Uuid
from app.models.base import Base, UTCDateTime, utc_now


class Approval(Base):
    __tablename__ = "approvals"

    id = Column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    risk_event_id = Column(Uuid(as_uuid=True), nullable=False, unique=True)
    action_type = Column(String(64), nullable=False)
    action_payload = Column(JSON, default=dict, server_default=text("'{}'"))
    status = Column(String(32), nullable=False, server_default="pending")
    assigned_to = Column(Uuid(as_uuid=True), nullable=True)
    decision_note = Column(String(1024), nullable=True)
    decided_at = Column(UTCDateTime(timezone=True), nullable=True)
    expires_at = Column(UTCDateTime(timezone=True), nullable=False)
    created_at = Column(
        UTCDateTime(timezone=True), nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at = Column(
        UTCDateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
        onupdate=text("CURRENT_TIMESTAMP"),
    )
