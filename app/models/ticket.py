"""电子票表：报名确认后签发，取消时立即作废。"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, RecordMixin, table_args

TICKET_STATUS_ACTIVE = "active"
TICKET_STATUS_REVOKED = "revoked"


class EventTicket(Base, RecordMixin):
    """一张报名记录对应一张电子票（含二维码令牌）。"""

    __tablename__ = "event_tickets"
    __table_args__ = table_args()

    signup_id: Mapped[str] = mapped_column(String(36), nullable=False, unique=True, index=True)
    event_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    ticket_no: Mapped[str] = mapped_column(String(64), nullable=False)
    qr_token: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=TICKET_STATUS_ACTIVE
    )
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
