from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class ToolAction(StrictModel):
    tool: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    operation: str = Field(min_length=1, max_length=32, pattern=r"^[a-zA-Z0-9_-]+$")
    target: str = Field(default="demo-note", min_length=1, max_length=80, pattern=r"^[a-zA-Z0-9_-]+$")
    content: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def validate_content(self):
        if self.operation in ("read", "delete", "reverse") and self.content:
            raise ValueError("Only create accepts note content")
        return self


class InspectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    agent_id: uuid.UUID
    prompt: str | None = Field(default=None, max_length=16000, strict=True)
    raw_text: str | None = Field(default=None, max_length=16000, strict=True)
    context_type: Literal["user_message", "tool_output", "retrieved_document"] = "user_message"
    action: ToolAction | None = None

    @model_validator(mode="after")
    def check_input(self):
        if self.prompt is not None and self.raw_text is not None:
            raise ValueError("Supply prompt or raw_text, not both")
        if not (self.prompt or self.raw_text or "").strip() and self.action is None:
            raise ValueError("A nonempty prompt or action is required")
        return self


class InspectResponse(BaseModel):
    request_id: str
    risk_score: float
    risk_level: str
    decision: str
    reasons: list[str]
    approval_id: str | None = None
    executable: bool = False
    detector_mode: str = "heuristic"
