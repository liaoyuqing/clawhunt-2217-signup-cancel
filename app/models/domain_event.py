"""领域事件表（事务内 outbox）：供候补递补等下游任务消费。"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, RecordMixin, table_args

EVENT_SIGNUP_CANCELLED = "signup.cancelled"
AGGREGATE_EVENT_SIGNUP = "event_signup"


class DomainEvent(Base, RecordMixin):
    """业务事件：与业务写入同一事务落库，保证不丢事件。"""

    __tablename__ = "domain_events"
    __table_args__ = table_args()

    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    aggregate_type: Mapped[str] = mapped_column(String(64), nullable=False)
    aggregate_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
