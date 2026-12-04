"""电子票有效性判定：作废后二维码立即失效。"""
from __future__ import annotations

from datetime import datetime

from app.models.ticket import TICKET_STATUS_ACTIVE, EventTicket


def ticket_is_usable(ticket: EventTicket | None, now: datetime | None = None) -> bool:
    """电子票是否仍可用于验票入场。

    取消 confirmed 报名时会把 revoked_at 置为当前时间、status 置为 revoked，
    因此两个条件任一不满足即判定不可用。
    """
    if ticket is None:
        return False
    if ticket.revoked_at is not None:
        return False
    return ticket.status == TICKET_STATUS_ACTIVE
