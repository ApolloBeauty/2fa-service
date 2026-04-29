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