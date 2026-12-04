"""电子票查询。"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.ticket import EventTicket


class TicketRepository:
    """电子票仓储。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_signup_for_update(self, signup_id: str) -> EventTicket | None:
        """取报名对应的电子票并加行锁。"""
        return self._session.scalar(
            select(EventTicket)
            .where(EventTicket.signup_id == signup_id, EventTicket.deleted_at.is_(None))
            .with_for_update()
        )
