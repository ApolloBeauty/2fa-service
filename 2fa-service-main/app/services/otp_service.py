import asyncio
import secrets
import smtplib
import string
from abc import ABC, abstractmethod
from email.message import EmailMessage
from typing import Optional

import httpx
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.models import AuthLog


class DeliveryProvider(ABC):
    @abstractmethod
    async def send(self, contact: str, code: str, ttl_seconds: int) -> bool: ...


class TelegramProvider(DeliveryProvider):
    async def send(self, contact: str, code: str, ttl_seconds: int) -> bool:
        if not settings.telegram_bot_token:
            return False

        url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
        async with httpx.AsyncClient(timeout=settings.delivery_timeout_seconds) as client:
            resp = await client.post(url, json={
                "chat_id": contact,
                "text": (
                    f"Ваш код подтверждения для входа в 1С:Предприятие:\n\n"
                    f"*{code}*\n\n"
                    f"Код действителен {ttl_seconds // 60} мин. "
                    f"Никому не сообщайте его."
                ),
                "parse_mode": "Markdown",
            })
        return resp.status_code == 200


class SmsProvider(DeliveryProvider):
    async def send(self, contact: str, code: str, ttl_seconds: int) -> bool:
        if not settings.sms_api_url:
            return False

        headers = {}
        if settings.sms_api_token:
            headers["Authorization"] = f"Bearer {settings.sms_api_token}"

        payload = {
            "to": contact,
            "sender": settings.sms_sender,
            "text": (
                f"Код подтверждения для входа в 1С: {code}. "
                f"Действителен {ttl_seconds // 60} мин."
            ),
        }
        async with httpx.AsyncClient(timeout=settings.delivery_timeout_seconds) as client:
            resp = await client.post(settings.sms_api_url, json=payload, headers=headers)
        return 200 <= resp.status_code < 300


class EmailProvider(DeliveryProvider):
    async def send(self, contact: str, code: str, ttl_seconds: int) -> bool:
        if not settings.smtp_host:
            return False

        message = EmailMessage()
        message["Subject"] = "Код подтверждения 2FA для 1С"
        message["From"] = settings.smtp_from
        message["To"] = contact
        message.set_content(
            "Здравствуйте.\n\n"
            f"Ваш код подтверждения для входа в 1С:Предприятие: {code}\n"
            f"Код действителен {ttl_seconds // 60} мин.\n\n"
            "Если вы не запрашивали вход, сообщите администратору."
        )

        def _send_message() -> None:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=settings.delivery_timeout_seconds) as smtp:
                if settings.smtp_use_tls:
                    smtp.starttls()
                if settings.smtp_username:
                    smtp.login(settings.smtp_username, settings.smtp_password)
                smtp.send_message(message)

        try:
            await asyncio.to_thread(_send_message)
            return True
        except Exception:
            return False


PROVIDERS: dict[str, type[DeliveryProvider]] = {
    "telegram": TelegramProvider,
    "sms": SmsProvider,
    "email": EmailProvider,
}

SUPPORTED_PROVIDER_NAMES = tuple(PROVIDERS.keys())


def get_provider(name: str) -> DeliveryProvider:
    cls = PROVIDERS.get(name.strip().lower())
    if not cls:
        raise ValueError(f"Unknown provider: {name}")
    return cls()


def _generate_code(length: int = settings.otp_code_length) -> str:
    return "".join(secrets.choice(string.digits) for _ in range(length))

def _redis_key(username: str) -> str:
    return f"otp:{username}"

def _attempts_key(username: str) -> str:
    return f"otp:attempts:{username}"


async def _log(
    db: AsyncSession,
    username: str,
    event_type: str,
    success: bool,
    reason: str | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> None:
    db.add(AuthLog(
        username=username,
        event_type=event_type,
        success=success,
        reason=reason,
        ip_address=ip_address,
        user_agent=user_agent,
    ))
    await db.commit()


async def log_auth_event(
    db: AsyncSession,
    username: str,
    event_type: str,
    success: bool,
    reason: str | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> None:
    await _log(db, username, event_type, success, reason, ip_address, user_agent)


async def _get_runtime_settings(db: AsyncSession) -> dict:
    from app.services.admin_service import get_settings
    return await get_settings(db)


async def request_code(
    redis: Redis,
    db: AsyncSession,
    username: str,
    contact: str,
    provider_name: str,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> bool:
    cfg = await _get_runtime_settings(db)
    ttl = int(cfg.get("otp_ttl_seconds", settings.otp_ttl_seconds))
    code_len = int(cfg.get("otp_code_length", settings.otp_code_length))

    code = _generate_code(code_len)
    try:
        provider = get_provider(provider_name)
        success = await provider.send(contact, code, ttl)
    except Exception:
        success = False

    if success:
        await redis.set(_redis_key(username), code, ex=ttl)
        await redis.delete(_attempts_key(username))
        reason = "sent"
    else:
        await redis.delete(_redis_key(username))
        await redis.delete(_attempts_key(username))
        reason = "delivery_failed"

    await _log(db, username, "request_code", success, reason, ip_address, user_agent)
    return success


async def validate_code(
    redis: Redis,
    db: AsyncSession,
    username: str,
    code: str,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> tuple[bool, str]:
    cfg = await _get_runtime_settings(db)
    max_attempts = int(cfg.get("otp_max_attempts", settings.otp_max_attempts))
    ttl = int(cfg.get("otp_ttl_seconds", settings.otp_ttl_seconds))

    attempts_key = _attempts_key(username)
    attempts = int(await redis.get(attempts_key) or 0)

    if attempts >= max_attempts:
        await _log(db, username, "validate", False, "too_many_attempts", ip_address, user_agent)
        return False, "too_many_attempts"

    stored: Optional[bytes] = await redis.get(_redis_key(username))

    if stored is None:
        await _log(db, username, "validate", False, "code_expired", ip_address, user_agent)
        return False, "code_expired"

    stored_code = stored.decode() if isinstance(stored, bytes) else str(stored)

    if stored_code != code:
        await redis.incr(attempts_key)
        await redis.expire(attempts_key, ttl)
        await _log(db, username, "validate", False, "invalid_code", ip_address, user_agent)
        return False, "invalid_code"

    await redis.delete(_redis_key(username))
    await redis.delete(attempts_key)
    await _log(db, username, "validate", True, "ok", ip_address, user_agent)
    return True, "ok"
