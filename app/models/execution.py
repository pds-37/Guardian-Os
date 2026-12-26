import uuid
from sqlalchemy import Column, ForeignKey, JSON, String, Uuid, text, UniqueConstraint
from app.models.base import Base, UTCDateTime


class Execution(Base):
    __tablename__ = "executions"
    request_id = Column(Uuid(as_uuid=True), primary_key=True)
    risk_event_id = Column(Uuid(as_uuid=True), ForeignKey("risk_events.id"), unique=True, nullable=False)
    agent_id = Column(Uuid(as_uuid=True), ForeignKey("agents.id"), nullable=False)
    principal_id = Column(Uuid(as_uuid=True), nullable=False)
    action_payload = Column(JSON, nullable=False)
    status = Column(String(24), nullable=False, default="pending")
    result = Column(JSON, nullable=True)
    created_at = Column(UTCDateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP"), nullable=False)


class DemoNote(Base):
    __tablename__ = "demo_notes"
    __table_args__ = (UniqueConstraint("agent_id", "target"),)
    id = Column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    agent_id = Column(Uuid(as_uuid=True), ForeignKey("agents.id"), nullable=False)
    target = Column(String(80), nullable=False)
    content = Column(String(2000), nullable=False)
