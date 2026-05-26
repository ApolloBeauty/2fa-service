from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.dependencies import get_db
from app.db.models import User
from app.services import admin_service
from app.services.otp_service import SUPPORTED_PROVIDER_NAMES

router = APIRouter(prefix="/admin", tags=["admin"])


class CreateUserIn(BaseModel):
    username: str
    contact: str
    provider: str = "telegram"


class UpdateSettingsIn(BaseModel):
    otp_ttl_seconds: int | None = None
    otp_max_attempts: int | None = None
    otp_code_length: int | None = None
    delivery_provider: str | None = None


@router.get("/users")
async def list_users(db: AsyncSession = Depends(get_db)):
    users = await admin_service.get_all_users(db)
    return [
        {
            "id": u.id,
            "username": u.username,
            "is_2fa_enabled": u.is_2fa_enabled,
            "delivery_contact": u.delivery_contact,
            "delivery_provider": u.delivery_provider,
            "created_at": u.created_at,
        }
        for u in users
    ]


@router.post("/users", status_code=201)
async def create_user(body: CreateUserIn, db: AsyncSession = Depends(get_db)):
    existing = await db.execute(select(User).where(User.username == body.username))
    if existing.scalar_one_or_none():
        raise HTTPException(409, "User already exists")
    try:
        user = await admin_service.create_user(db, body.username, body.contact, body.provider)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return {"status": "created", "username": user.username}


@router.delete("/users/{username}")
async def delete_user(username: str, db: AsyncSession = Depends(get_db)):
    ok = await admin_service.delete_user(db, username)
    if not ok:
        raise HTTPException(404, "User not found")
    return {"status": "deleted", "username": username}


@router.patch("/users/{username}/toggle")
async def toggle_2fa(username: str, db: AsyncSession = Depends(get_db)):
    user = await admin_service.toggle_2fa(db, username)
    if not user:
        raise HTTPException(404, "User not found")
    return {"username": user.username, "is_2fa_enabled": user.is_2fa_enabled}


@router.get("/settings")
async def get_settings(db: AsyncSession = Depends(get_db)):
    data = await admin_service.get_settings(db)
    data["supported_providers"] = list(SUPPORTED_PROVIDER_NAMES)
    return data


@router.put("/settings")
async def update_settings(body: UpdateSettingsIn, db: AsyncSession = Depends(get_db)):
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if not updates:
        raise HTTPException(400, "No fields to update")
    try:
        return await admin_service.update_settings(db, updates)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
