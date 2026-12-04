"""取消报名接口的请求与响应模型。"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.domain.signup.reasons import CANCEL_REASON_VALUES, REASON_TEXT_MAX_LENGTH


class CancelRequest(BaseModel):
    """取消报名请求体。"""

    model_config = ConfigDict(extra="forbid")

    reason: str = Field(
        description="取消原因，取值：" + " / ".join(CANCEL_REASON_VALUES),
    )
    reason_text: str | None = Field(
        default=None,
        max_length=REASON_TEXT_MAX_LENGTH,
        description="reason=other 时的说明文字，最多 100 字符",
    )


class CancelResponse(BaseModel):
    """取消成功后的报名快照。"""

    signup_id: str
    event_id: str
    status: str
    cancelled_at: datetime
    cancel_reason: str
    cancel_reason_text: str | None
    ticket_revoked_at: datetime | None
    released_seat: bool
    event_start_at: datetime
    cancel_deadline_at: datetime
    deadline_minutes: int
