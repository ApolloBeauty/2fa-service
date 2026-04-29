from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    redis_url: str = "redis://redis:6379"
    database_url: str = "postgresql+asyncpg://postgres:secret@postgres:5432/auth2fa"
    
    otp_ttl_seconds: int = 300
    otp_max_attempts: int = 3
    otp_code_length: int = 6
    
    # Delivery provider: "telegram" | "sms" | "email"
    delivery_provider: str = "telegram"
    
    # Telegram
    telegram_bot_token: str = ""
    
    secret_key: str = "change-me-in-production"

    class Config:
        env_file = ".env"

settings = Settings()
