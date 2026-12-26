"""Local bootstrap. No default accounts, destructive reset or automatic legacy migration."""

import argparse
import asyncio
import getpass
import os
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.engine import make_url

from app.core.config import settings
from app.core.security import get_password_hash
from app.db.session import AsyncSessionLocal
from app.models import Agent, User
from app.services.authorization import grants
from app.api.v1.endpoints.auth import UserCreate


async def bootstrap(email, password):
    try:
        validated = UserCreate(email=email, password=password)
    except ValidationError:
        raise SystemExit(
            "Use a valid email and a password of at least 12 characters and at most 72 UTF-8 bytes."
        ) from None
    async with AsyncSessionLocal() as db:
        if await db.scalar(select(User).where(User.email == str(validated.email).lower())):
            raise SystemExit("Account already exists; no password or role was changed")
        db.add(
            User(
                email=str(validated.email).lower(), hashed_password=get_password_hash(password), role="admin"
            )
        )
        await db.commit()
    print("Administrator created. Sign in with the supplied credentials.")


async def seed_demo(email=None):
    async with AsyncSessionLocal() as db:
        agent = await db.scalar(select(Agent).where(Agent.name == "demo-assistant"))
        admins = select(User).where(User.role == "admin")
        if email:
            admins = admins.where(User.email == email.lower())
        owners = (await db.scalars(admins.limit(2))).all()
        if len(owners) > 1 or (email and not owners):
            raise SystemExit("Specify one existing administrator with --email")
        if agent is None:
            agent = Agent(
                name="demo-assistant", spiffe_id="spiffe://guardianos.local/demo/assistant", trust_level=1
            )
            db.add(agent)
            await db.flush()
        if not agent.metadata_ and agent.spiffe_id == "spiffe://guardianos.local/demo/assistant" and owners:
            agent.metadata_ = grants(owners[0].id)
        if not agent.metadata_:
            print("No scope assigned. Create an administrator and run seed-demo again.")
        await db.commit()
        print(f"Synthetic demo agent: {agent.id}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["init-db", "create-admin", "seed-demo"])
    parser.add_argument("--email", default=os.environ.get("GUARDIANOS_ADMIN_EMAIL"))
    args = parser.parse_args()
    if args.command == "init-db":
        url = make_url(settings.DATABASE_URL)
        if url.get_backend_name() == "sqlite" and url.database and url.database != ":memory:":
            Path(url.database).resolve().parent.mkdir(parents=True, exist_ok=True)
        from alembic.config import Config
        from alembic import command

        command.upgrade(Config(str(Path(__file__).resolve().parents[1] / "alembic.ini")), "head")
    elif args.command == "create-admin":
        email = args.email or input("Admin email: ")
        password = os.environ.get("GUARDIANOS_ADMIN_PASSWORD") or getpass.getpass(
            "Admin password (12+ characters): "
        )
        asyncio.run(bootstrap(email, password))
    else:
        asyncio.run(seed_demo(args.email))


if __name__ == "__main__":
    main()
