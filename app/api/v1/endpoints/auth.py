from collections import defaultdict, deque
import time

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.security import verify_password, get_password_hash, create_access_token
from app.db.session import get_db
from app.models import User
from app.services.audit import ANONYMOUS_ACTOR_ID, record_denied_event

router = APIRouter()
# Single-process demo throttle. Production requires shared limits at the gateway.
attempts = defaultdict(deque)


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    email: EmailStr
    password: str = Field(min_length=12, max_length=72, strict=True)

    @field_validator("password")
    @classmethod
    def password_bytes(cls, value):
        if len(value.encode()) > 72:
            raise ValueError("Password must be at most 72 UTF-8 bytes")
        return value


class Token(BaseModel):
    access_token: str
    token_type: str


async def limit_auth(request: Request):
    now = time.monotonic()
    host = request.client.host if request.client else "local"
    # Bound memory, expire inactive entries; do not trust forwarded headers.
    for key in list(attempts):
        if not attempts[key] or attempts[key][-1] < now - 60:
            del attempts[key]
    if host not in attempts and len(attempts) >= 1000:
        raise HTTPException(429, "Authentication temporarily rate limited")
    queue = attempts[host]
    while queue and queue[0] < now - 60:
        queue.popleft()
    if len(queue) >= 10:
        raise HTTPException(429, "Too many attempts; retry in a minute", headers={"Retry-After": "60"})
    queue.append(now)


@router.post("/register", response_model=Token, dependencies=[Depends(limit_auth)])
async def register(user_in: UserCreate, db: AsyncSession = Depends(get_db)):
    if not settings.ENABLE_REGISTRATION:
        raise HTTPException(403, "Registration disabled; ask the local administrator")
    user = User(
        email=str(user_in.email).lower(),
        role="viewer",
        hashed_password=await run_in_threadpool(get_password_hash, user_in.password),
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "Account cannot be created") from None
    return {"access_token": create_access_token({"sub": str(user.id)}), "token_type": "bearer"}


@router.post("/login", response_model=Token, dependencies=[Depends(limit_auth)])
async def login(form_data: OAuth2PasswordRequestForm = Depends(), db: AsyncSession = Depends(get_db)):
    user = await db.scalar(select(User).where(User.email == form_data.username.lower()))
    # Fixed bcrypt work for nonexistent users reduces account timing differences.
    dummy = "$2b$12$C6UzMDM.H6dfI/f/IKcEe.8.dC7oH1gJqz5VPeCwQvsXKcXw5QS4e"
    valid = await run_in_threadpool(
        verify_password, form_data.password, user.hashed_password if user else dummy
    )
    if user is None or not valid:
        await record_denied_event(
            db,
            event_type="auth_login_failed",
            actor_id=user.id if user is not None else ANONYMOUS_ACTOR_ID,
            actor_type="anonymous",
            outcome="FAILED",
            resource_type="session",
            reason="invalid_credentials",
        )
        raise HTTPException(401, "Incorrect email or password", headers={"WWW-Authenticate": "Bearer"})
    return {"access_token": create_access_token({"sub": str(user.id)}), "token_type": "bearer"}


@router.get("/me")
async def me(user: User = Depends(get_current_user)):
    return {"id": str(user.id), "email": user.email, "role": user.role}
