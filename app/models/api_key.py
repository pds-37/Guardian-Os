import uuid
from sqlalchemy import Column, String, text, Uuid, ForeignKey, Boolean
from app.models.base import Base, UTCDateTime


class ApiKey(Base):
    __tablename__ = "api_keys"

    id = Column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    key_hash = Column(String(255), nullable=False, unique=True)
    agent_id = Column(Uuid(as_uuid=True), ForeignKey("agents.id"), nullable=False)
    user_id = Column(Uuid(as_uuid=True), ForeignKey("users.id"), nullable=False)
    name = Column(String(80), nullable=False)
    prefix = Column(String(16), nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(UTCDateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
