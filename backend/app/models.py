from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


def utcnow():
    return datetime.now(timezone.utc)


class Device(Base):
    __tablename__ = "devices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    device_id: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(80))
    manufacturer: Mapped[str] = mapped_column(String(80))
    model: Mapped[str] = mapped_column(String(80))
    firmware: Mapped[str] = mapped_column(String(40))
    ip_address: Mapped[str] = mapped_column(String(45), unique=True)
    mac_address: Mapped[str] = mapped_column(String(17), unique=True)
    vlan: Mapped[int] = mapped_column(Integer, index=True)
    location: Mapped[str] = mapped_column(String(100))
    profile: Mapped[str] = mapped_column(String(20), default="vulnerable")
    status: Mapped[str] = mapped_column(String(20), default="online")
    recording: Mapped[bool] = mapped_column(Boolean, default=True)
    motion: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
