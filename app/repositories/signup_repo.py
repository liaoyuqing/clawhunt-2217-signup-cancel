"""报名记录查询：所有权过滤与行锁。"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.signup import EventSignup


class SignupRepository:
    """报名仓储。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_owned_for_update(self, signup_id: str, member_id: str) -> EventSignup | None:
        """按「记录 id + 当前会员」取报名并加行锁。

        会员不匹配与记录不存在返回同一个 None，调用方统一抛 404，
        不向调用方区分两者，避免泄露他人报名是否存在。
        """
        return self._session.scalar(
            select(EventSignup)
            .where(
                EventSignup.id == signup_id,
                EventSignup.member_id == member_id,
                EventSignup.deleted_at.is_(None),
            )
            .with_for_update()
        )

    def list_by_event(self, event_id: str) -> list[EventSignup]:
        """取某活动下全部未删除报名（测试与位次核对用）。"""
        return list(
            self._session.scalars(
                select(EventSignup)
                .where(EventSignup.event_id == event_id, EventSignup.deleted_at.is_(None))
                .order_by(EventSignup.waitlist_seq.nulls_last(), EventSignup.created_at)
            )
        )
