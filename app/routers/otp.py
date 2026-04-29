from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from redis.asyncio import Redis

from app.services.otp_service import request_code, validate_code
from app.dependencies import get_redis, get_user_by_username

router = APIRouter(prefix="/otp", tags=["otp"])


class RequestCodeIn(BaseModel):
    username: str

class ValidateCodeIn(BaseModel):
    username: str
    code: str


@router.post("/request_code")
async def handle_request_code(
    body: RequestCodeIn,
    redis: Redis = Depends(get_redis),
):
    user = await get_user_by_username(body.username)
    if not user:
        raise HTTPException(404, "User not found")
    
    success = await request_code(
        redis,
        username=user.username,
        contact=user.delivery_contact,
        provider_name=user.delivery_provider,
    )
    if not success:
        raise HTTPException(502, "Failed to deliver code")
    return {"status": "sent"}


@router.post("/validate_code")
async def handle_validate_code(
    body: ValidateCodeIn,
    redis: Redis = Depends(get_redis),
):
    valid, reason = await validate_code(redis, body.username, body.code)
    return {"valid": valid, "reason": reason}

@router.post("/dev/create_user")
async def create_test_user(username: str, contact: str, provider: str = "telegram"):
    """Только для разработки — удалить перед продакшеном"""
    from app.db.session import AsyncSessionLocal
    from app.db.models import User
    from sqlalchemy import select

    async with AsyncSessionLocal() as session:
        # Проверяем что пользователь не существует
        result = await session.execute(select(User).where(User.username == username))
        existing = result.scalar_one_or_none()
        if existing:
            return {"status": "already_exists", "username": username}
        
        user = User(
            username=username,
            delivery_contact=contact,
            delivery_provider=provider
        )
        session.add(user)
        await session.commit()
    return {"status": "created", "username": username}
