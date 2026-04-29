import secrets
import string
from abc import ABC, abstractmethod
from typing import Optional

import httpx
from redis.asyncio import Redis

from app.config import settings


# ── Абстрактный провайдер ──────────────────────────────────────────────────
class DeliveryProvider(ABC):
    @abstractmethod
    async def send(self, contact: str, code: str) -> bool:
        """contact — chat_id / телефон / email, возвращает True если успешно"""
        ...


# ── Telegram ──────────────────────────────────────────────────────────────
class TelegramProvider(DeliveryProvider):
    async def send(self, contact: str, code: str) -> bool:
        url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
        async with httpx.AsyncClient() as client:
            resp = await client.post(url, json={
                "chat_id": contact,
                "text": f"🔐 Ваш код подтверждения: *{code}*\nДействителен {settings.otp_ttl_seconds // 60} минуты.",
                "parse_mode": "Markdown"
            })
        return resp.status_code == 200


# ── Заглушки для будущих провайдеров (добавить реализацию позже) ──────────
class SmsProvider(DeliveryProvider):
    async def send(self, contact: str, code: str) -> bool:
        raise NotImplementedError("SMS provider not configured")


class EmailProvider(DeliveryProvider):
    async def send(self, contact: str, code: str) -> bool:
        raise NotImplementedError("Email provider not configured")


# ── Фабрика провайдеров ────────────────────────────────────────────────────
PROVIDERS: dict[str, type[DeliveryProvider]] = {
    "telegram": TelegramProvider,
    "sms": SmsProvider,
    "email": EmailProvider,
}

def get_provider(name: str) -> DeliveryProvider:
    cls = PROVIDERS.get(name)
    if not cls:
        raise ValueError(f"Unknown provider: {name}")
    return cls()


# ── OTP-логика ─────────────────────────────────────────────────────────────
def _generate_code(length: int = settings.otp_code_length) -> str:
    return "".join(secrets.choice(string.digits) for _ in range(length))

def _redis_key(username: str) -> str:
    return f"otp:{username}"

def _attempts_key(username: str) -> str:
    return f"otp:attempts:{username}"


async def request_code(redis: Redis, username: str, contact: str, provider_name: str) -> bool:
    code = _generate_code()
    print(f"🔑 Код для {username}: {code}")
    
    result = await redis.set(_redis_key(username), code, ex=settings.otp_ttl_seconds)
    print(f"💾 Redis SET результат: {result}, ключ: {_redis_key(username)}, TTL: {settings.otp_ttl_seconds}")
    
    check = await redis.get(_redis_key(username))
    print(f"🔍 Redis GET проверка: {check}")
    
    await redis.delete(_attempts_key(username))
    provider = get_provider(provider_name)
    return await provider.send(contact, code)


async def validate_code(redis: Redis, username: str, code: str) -> tuple[bool, str]:
    """Возвращает (успех, сообщение)"""
    attempts_key = _attempts_key(username)
    attempts = int(await redis.get(attempts_key) or 0)
    
    if attempts >= settings.otp_max_attempts:
        return False, "too_many_attempts"
    
    stored_code: Optional[bytes] = await redis.get(_redis_key(username))
    
    if stored_code is None:
        return False, "code_expired"
    
    if stored_code.decode() != code:
        await redis.incr(attempts_key)
        await redis.expire(attempts_key, settings.otp_ttl_seconds)
        return False, "invalid_code"
    
    # Код верный — удаляем, чтобы нельзя было переиспользовать
    await redis.delete(_redis_key(username))
    await redis.delete(attempts_key)
    return True, "ok"
