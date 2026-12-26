import uuid
from sqlalchemy import Column, String, text, Uuid, Boolean
from app.models.base import Base, UTCDateTime


class MemoryObject(Base):
    __tablename__ = "memory_objects"

    id = Column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    agent_id = Column(Uuid(as_uuid=True), nullable=False)
    layer = Column(String(32), nullable=False)
    fact = Column(String, nullable=False)
    source = Column(String(128))
    source_type = Column(String(32))
    hash = Column(String(255))
    parent_hash = Column(String(255))
    validation_status = Column(String(32))
    is_active = Column(Boolean, default=True)
    created_at = Column(UTCDateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
