from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.deps import Principal, get_principal
from app.db.session import get_db
from app.schemas import InspectRequest, InspectResponse
from app.services.inspection import inspect_request

router = APIRouter()


@router.post("/inspect", response_model=InspectResponse)
async def inspect_prompt(
    request: InspectRequest, principal: Principal = Depends(get_principal), db: AsyncSession = Depends(get_db)
):
    return await inspect_request(request, principal, db)
