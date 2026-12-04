"""领域事件写入（事务内 outbox）。"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.models.domain_event import AGGREGATE_EVENT_SIGNUP, DomainEvent


class DomainEventRepository:
    """领域事件仓储。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def append(
        self,
        *,
        event_type: str,
        aggregate_id: str,
        payload: dict,
        occurred_at: datetime,
        org_id: str,
        site_id: str,
        created_by: str,
        aggregate_type: str = AGGREGATE_EVENT_SIGNUP,
    ) -> DomainEvent:
        """在调用方事务内追加一条事件，并 flush 出主键。"""
        record = DomainEvent(
            org_id=org_id,
            site_id=site_id,
            created_by=created_by,
            event_type=event_type,
            aggregate_type=aggregate_type,
            aggregate_id=aggregate_id,
            payload=payload,
            occurred_at=occurred_at,
        )
        self._session.add(record)
        self._session.flush()
        return record
