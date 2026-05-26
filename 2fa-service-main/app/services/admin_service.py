from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete
from app.db.models import User, SystemSettings
from app.config import settings
from app.services.otp_service import SUPPORTED_PROVIDER_NAMES

_DEFAULTS = {
    "otp_ttl_seconds": str(settings.otp_ttl_seconds),
    "otp_max_attempts": str(settings.otp_max_attempts),
    "otp_code_length": str(settings.otp_code_length),
    "delivery_provider": settings.delivery_provider,
}


async def get_settings(db: AsyncSession) -> dict:
    result = await db.execute(select(SystemSettings))
    rows = result.scalars().all()
    if not rows:
        for k, v in _DEFAULTS.items():
            db.add(SystemSettings(key=k, value=v))
        await db.commit()
        return dict(_DEFAULTS)
    merged = dict(_DEFAULTS)
    for row in rows:
        merged[row.key] = row.value
    return merged


async def update_settings(db: AsyncSession, updates: dict) -> dict:
    for key, value in updates.items():
        if key == "delivery_provider" and str(value).lower() not in SUPPORTED_PROVIDER_NAMES:
            raise ValueError(f"Unsupported delivery provider: {value}")
        result = await db.execute(select(SystemSettings).where(SystemSettings.key == key))
        row = result.scalar_one_or_none()
        if row:
            row.value = str(value)
        else:
            db.add(SystemSettings(key=key, value=str(value)))
    await db.commit()
    return await get_settings(db)


async def get_all_users(db: AsyncSession) -> list[User]:
    result = await db.execute(select(User).order_by(User.created_at.desc()))
    return result.scalars().all()


async def create_user(db: AsyncSession, username: str, contact: str, provider: str = "telegram") -> User:
    provider_name = provider.strip().lower()
    if provider_name not in SUPPORTED_PROVIDER_NAMES:
        raise ValueError(f"Unsupported delivery provider: {provider}")
    user = User(username=username, delivery_contact=contact, delivery_provider=provider_name)
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def delete_user(db: AsyncSession, username: str) -> bool:
    res = await db.execute(delete(User).where(User.username == username))
    await db.commit()
    return res.rowcount > 0


async def toggle_2fa(db: AsyncSession, username: str) -> User | None:
    result = await db.execute(select(User).where(User.username == username))
    user = result.scalar_one_or_none()
    if not user:
        return None
    user.is_2fa_enabled = not user.is_2fa_enabled
    await db.commit()
    await db.refresh(user)
    return user
