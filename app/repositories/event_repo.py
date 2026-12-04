"""活动查询。"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.event import Event


class EventRepository:
    """活动仓储。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_active(self, event_id: str) -> Event | None:
        """按 id 取未软删除的活动。"""
        return self._session.scalar(
            select(Event).where(Event.id == event_id, Event.deleted_at.is_(None))
        )
