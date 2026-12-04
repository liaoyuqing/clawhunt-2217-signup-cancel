"""候补位次：读取时按 waitlist_seq 实时计算，取消不改写他人记录。"""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.signup import STATUS_WAITLISTED, EventSignup


def waitlist_position(session: Session, event_id: str, signup_id: str) -> int | None:
    """返回某条候补报名当前的位次（从 1 开始）；非候补或已取消返回 None。

    位次完全由同活动内 status=waitlisted 且序号更小的记录条数决定，
    任何取消动作都不会重排 waitlist_seq，因此读取结果天然连续。
    """
    row = session.get(EventSignup, signup_id)
    if row is None or row.deleted_at is not None or row.status != STATUS_WAITLISTED:
        return None
    if row.waitlist_seq is None:
        return None
    ahead = session.scalar(
        select(func.count())
        .select_from(EventSignup)
        .where(
            EventSignup.event_id == event_id,
            EventSignup.deleted_at.is_(None),
            EventSignup.status == STATUS_WAITLISTED,
            EventSignup.waitlist_seq.is_not(None),
            EventSignup.waitlist_seq < row.waitlist_seq,
        )
    )
    return int(ahead or 0) + 1
