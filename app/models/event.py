"""活动表：取消时限以活动开始时间为基准。"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, RecordMixin, table_args

STATUS_SCHEDULED = "scheduled"
STATUS_ONGOING = "ongoing"
STATUS_ENDED = "ended"
STATUS_CANCELLED = "cancelled"


class Event(Base, RecordMixin):
    """小程序可报名的活动。"""

    __tablename__ = "events"
    __table_args__ = table_args()

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default=STATUS_SCHEDULED)
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    allow_waitlist: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
