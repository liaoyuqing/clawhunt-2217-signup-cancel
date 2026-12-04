"""报名记录表：取消状态、取消原因与候补位次。"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Index, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, RecordMixin, table_args_with

STATUS_CONFIRMED = "confirmed"
STATUS_WAITLISTED = "waitlisted"
STATUS_PENDING_REVIEW = "pending_review"
STATUS_CHECKED_IN = "checked_in"
STATUS_CANCELLED = "cancelled"
STATUS_REJECTED = "rejected"

# 有效报名（占用名额）的状态集合；取消/拒绝后不再占用，同一会员可再次报名。
ACTIVE_STATUSES: tuple[str, ...] = (
    STATUS_CONFIRMED,
    STATUS_WAITLISTED,
    STATUS_PENDING_REVIEW,
    STATUS_CHECKED_IN,
)

ACTIVE_SIGNUP_INDEX = "uq_event_signups_active_member"


class EventSignup(Base, RecordMixin):
    """会员对活动的报名记录。"""

    __tablename__ = "event_signups"
    __table_args__ = table_args_with(
        Index(
            ACTIVE_SIGNUP_INDEX,
            "event_id",
            "member_id",
            unique=True,
            postgresql_where=text(
                "status IN ('confirmed', 'waitlisted', 'pending_review', 'checked_in') "
                "AND deleted_at IS NULL"
            ),
        ),
    )

    event_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    member_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default=STATUS_CONFIRMED)
    # 候补位次：仅在 waitlisted 时有值，取消操作不改写其他人的序号。
    waitlist_seq: Mapped[int | None] = mapped_column(Integer, nullable=True)
    checked_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancel_reason: Mapped[str | None] = mapped_column(String(32), nullable=True)
    cancel_reason_text: Mapped[str | None] = mapped_column(Text, nullable=True)
