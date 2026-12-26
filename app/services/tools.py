"""Only synthetic notes are executable. There is no shell, network or filesystem tool."""

from fastapi import HTTPException
from sqlalchemy import select
from app.services.firewall.dlp import detect_sensitive
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import DemoNote
from app.schemas import ToolAction

REGISTERED_ACTIONS = {
    ("mock_notes", "read"): 10.0,
    ("mock_notes", "create"): 40.0,
    ("mock_notes", "delete"): 75.0,
}


def is_registered(action: ToolAction) -> bool:
    return (action.tool, action.operation) in REGISTERED_ACTIONS


async def run_mock_tool(db: AsyncSession, agent_id, action: ToolAction) -> dict:
    if not is_registered(action):
        raise ValueError("Tool action is not registered")
    note = await db.scalar(
        select(DemoNote).where(DemoNote.agent_id == agent_id, DemoNote.target == action.target)
    )
    if action.operation == "read":
        if note is not None and detect_sensitive(note.content):
            raise HTTPException(403, "Sensitive content rejected from tool output")
        return {"tool": "mock_notes", "found": note is not None, "content": note.content if note else None}
    if action.operation == "create":
        if note is None:
            db.add(DemoNote(agent_id=agent_id, target=action.target, content=action.content))
        elif note.content != action.content:
            raise HTTPException(409, "Note exists. A create request cannot overwrite it.")
        return {"tool": "mock_notes", "saved": True}
    if action.operation != "delete":
        raise ValueError("Missing tool handler")
    if note is not None:
        await db.delete(note)
    return {"tool": "mock_notes", "deleted": note is not None}
