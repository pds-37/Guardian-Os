import uuid
from sqlalchemy import Column, String, text, Uuid, Boolean, JSON
from app.models.base import Base, UTCDateTime


class Tool(Base):
    __tablename__ = "tools"

    id = Column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(128), nullable=False)
    description = Column(String(512))
    risk_level = Column(String(32))
    requires_approval = Column(Boolean, default=False)
    allowed_roles = Column(JSON)
    created_at = Column(UTCDateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
