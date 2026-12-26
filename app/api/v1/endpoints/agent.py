"""Legacy client telemetry is not trusted as a policy decision."""

from fastapi import APIRouter, Depends, HTTPException
from app.api.deps import get_principal

router = APIRouter()


@router.post("/telemetry", dependencies=[Depends(get_principal)])
async def report_threat():
    raise HTTPException(410, "Legacy self-reported decisions are retired; use /v1/inspect")
