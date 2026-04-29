from typing import AsyncGenerator
from redis.asyncio import Redis, from_url
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from fastapi import HTTPException

from app.config import settings
from app.db.session import AsyncSessionLocal
from app.db.models import User

# Redis — один пул на всё приложение
_redis_pool: Redis | None = None

async def get_redis() -> AsyncGenerator[Redis, None]:
    global _redis_pool
    if _redis_pool is None:
        _redis_pool = from_url(settings.redis_url, decode_responses=False)
    yield _redis_pool


# DB-сессия
async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session


# Получение пользователя (используется в роутере)
async def get_user_by_username(username: str, db: AsyncSession = None) -> User | None:
    from app.db.session import AsyncSessionLocal
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(User).where(User.username == username))
        return result.scalar_one_or_none()