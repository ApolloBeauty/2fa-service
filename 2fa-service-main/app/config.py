from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    redis_url: str = "redis://redis:6379"
    database_url: str = "postgresql+asyncpg://postgres:secret@postgres:5432/auth2fa"

    otp_ttl_seconds: int = 600
    otp_max_attempts: int = 3
    otp_code_length: int = 6

    delivery_provider: str = "telegram"
    delivery_timeout_seconds: float = 10.0

    telegram_bot_token: str = ""

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = "2fa-service@example.local"
    smtp_use_tls: bool = True

    sms_api_url: str = ""
    sms_api_token: str = ""
    sms_sender: str = "2FA"

    secret_key: str = "change-me-in-production"

    class Config:
        env_file = ".env"


settings = Settings()
