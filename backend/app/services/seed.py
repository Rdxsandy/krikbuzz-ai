import asyncio

from sqlalchemy.exc import IntegrityError

from app.config import settings
from app.core.security import hash_password
from app.database import Session
from app.models import Match, User
from sqlalchemy import select


async def seed():
    async with Session() as db:
        if not await db.get(Match, settings.demo_match_id):
            db.add(Match(id=settings.demo_match_id, title="India vs Australia · T20 Live",
                         team_a="India", team_b="Australia"))
        if settings.admin_seed_email and settings.admin_seed_password:
            email = settings.admin_seed_email.strip().lower()
            if not 8 <= len(settings.admin_seed_password.encode()) <= 72:
                raise ValueError("Admin password must be between 8 and 72 bytes")
            user = await db.scalar(select(User).where(User.email == email))
            if not user:
                hashed = await asyncio.to_thread(hash_password, settings.admin_seed_password)
                db.add(User(email=email, name="Administrator", password_hash=hashed, role="admin"))
            elif user.role != "admin":
                raise ValueError("Admin seed email already belongs to a fan")
        try:
            await db.commit()
        except IntegrityError:
            # Another instance may have seeded the same records.
            await db.rollback()
            if not await db.get(Match, settings.demo_match_id):
                raise
            if settings.admin_seed_email:
                user = await db.scalar(select(User).where(User.email == settings.admin_seed_email.strip().lower()))
                if not user or user.role != "admin":
                    raise
