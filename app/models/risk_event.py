import uuid
from sqlalchemy import Column, String, text, Uuid, Float, JSON
from app.models.base import Base, UTCDateTime, utc_now


class RiskEvent(Base):
    __tablename__ = "risk_events"

    id = Column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    agent_id = Column(Uuid(as_uuid=True), nullable=False)
    request_id = Column(Uuid(as_uuid=True))
    prompt_score = Column(Float)
    tool_score = Column(Float)
    memory_score = Column(Float)
    identity_score = Column(Float)
    behavior_score = Column(Float)
    composite_score = Column(Float)
    decision = Column(String(32))
    threat_types = Column(JSON)
    top_factors = Column(JSON)
    latency_ms = Column(Float)
    created_at = Column(
        UTCDateTime(timezone=True), nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )
