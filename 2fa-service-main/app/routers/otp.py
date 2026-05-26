from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.otp_service import (
    SUPPORTED_PROVIDER_NAMES,
    log_auth_event,
    request_code,
    validate_code,
)
from app.dependencies import get_redis, get_user_by_username, get_db

router = APIRouter(prefix="/otp", tags=["otp"])


class RequestCodeIn(BaseModel):
    username: str


class ValidateCodeIn(BaseModel):
    username: str
    code: str


@router.get("/providers")
async def list_delivery_providers():
    return {"providers": list(SUPPORTED_PROVIDER_NAMES)}


@router.post("/request_code")
async def handle_request_code(
    body: RequestCodeIn,
    request: Request,
    redis: Redis = Depends(get_redis),
    db: AsyncSession = Depends(get_db),
):
    user = await get_user_by_username(body.username)
    if not user:
        raise HTTPException(404, "User not found")

    ip = request.client.host if request.client else None
    ua = request.headers.get("user-agent")

    if not user.is_2fa_enabled:
        await log_auth_event(
            db,
            user.username,
            "request_code",
            True,
            "2fa_disabled",
            ip_address=ip,
            user_agent=ua,
        )
        return {"status": "skipped", "reason": "2fa_disabled"}

    success = await request_code(
        redis, db,
        username=user.username,
        contact=user.delivery_contact,
        provider_name=user.delivery_provider,
        ip_address=ip,
        user_agent=ua,
    )
    if not success:
        raise HTTPException(502, "Failed to deliver code")
    return {"status": "sent"}


@router.post("/validate_code")
async def handle_validate_code(
    body: ValidateCodeIn,
    request: Request,
    redis: Redis = Depends(get_redis),
    db: AsyncSession = Depends(get_db),
):
    ip = request.client.host if request.client else None
    ua = request.headers.get("user-agent")

    user = await get_user_by_username(body.username)
    if not user:
        raise HTTPException(404, "User not found")

    if not user.is_2fa_enabled:
        await log_auth_event(
            db,
            user.username,
            "validate",
            True,
            "2fa_disabled",
            ip_address=ip,
            user_agent=ua,
        )
        return {"valid": True, "reason": "2fa_disabled"}

    valid, reason = await validate_code(
        redis, db, body.username, body.code,
        ip_address=ip, user_agent=ua,
    )
    return {"valid": valid, "reason": reason}
