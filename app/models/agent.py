import uuid
from sqlalchemy import Column, String, SmallInteger, text, JSON, Uuid
from app.models.base import Base, UTCDateTime


class Agent(Base):
    __tablename__ = "agents"

    id = Column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), nullable=False, unique=True)
    spiffe_id = Column(String(512), nullable=False, unique=True)
    trust_level = Column(SmallInteger, nullable=False, server_default="1")
    status = Column(String(32), nullable=False, server_default="active")
    created_at = Column(UTCDateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    updated_at = Column(
        UTCDateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
        onupdate=text("CURRENT_TIMESTAMP"),
    )
    metadata_ = Column("metadata", JSON, default=dict, server_default=text("'{}'"))
