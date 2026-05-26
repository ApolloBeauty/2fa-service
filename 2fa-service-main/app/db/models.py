from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy import String, Boolean, DateTime, func


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    is_2fa_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    delivery_contact: Mapped[str] = mapped_column(String(255))
    delivery_provider: Mapped[str] = mapped_column(String(50), default="telegram")
    created_at: Mapped[DateTime] = mapped_column(DateTime, server_default=func.now())


class AuthLog(Base):
    """Журнал всех событий аутентификации."""
    __tablename__ = "auth_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(100), index=True)
    event_type: Mapped[str] = mapped_column(String(50))   # request_code | validate
    success: Mapped[bool] = mapped_column(Boolean)
    reason: Mapped[str | None] = mapped_column(String(100), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(50), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[DateTime] = mapped_column(DateTime, server_default=func.now())


class SystemSettings(Base):
    """Настройки политик безопасности, управляемые через админ-панель."""
    __tablename__ = "system_settings"
    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(String(500))
    updated_at: Mapped[DateTime] = mapped_column(DateTime, server_default=func.now())
