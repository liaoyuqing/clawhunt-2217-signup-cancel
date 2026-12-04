"""取消时限规则：状态 → 是否可取消、时限如何计算。"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.clock import ensure_utc, minutes_before
from app.domain.signup import errors
from app.domain.signup.reasons import CancelReason
from app.models.signup import (
    STATUS_CANCELLED,
    STATUS_CHECKED_IN,
    STATUS_CONFIRMED,
    STATUS_PENDING_REVIEW,
    STATUS_REJECTED,
    STATUS_WAITLISTED,
)

# 活动开始前随时可取消的状态。
CANCELLABLE_BEFORE_START_STATUSES = frozenset({STATUS_WAITLISTED, STATUS_PENDING_REVIEW})

# 终态：再次取消直接 409，各自错误码固定。
TERMINAL_STATUS_ERRORS: dict[str, type[errors.SignupError]] = {
    STATUS_CHECKED_IN: errors.AlreadyCheckedInError,
    STATUS_CANCELLED: errors.AlreadyCancelledError,
    STATUS_REJECTED: errors.SignupRejectedError,
}


@dataclass(frozen=True)
class CancelWindow:
    """一次取消判定的时间窗口。"""

    event_start_at: datetime
    deadline_at: datetime
    deadline_minutes: int


def cancel_deadline(event_start_at: datetime, deadline_minutes: int) -> datetime:
    """取消截止时刻 = 活动开始时间 - N 分钟。"""
    return minutes_before(event_start_at, deadline_minutes)


def evaluate_cancel_window(
    status: str,
    now: datetime,
    event_start_at: datetime,
    deadline_minutes: int,
) -> CancelWindow:
    """按报名状态判定是否可取消；不可取消时抛对应领域异常。

    规则（与工单一致）：
    - confirmed：必须早于「活动开始 - N 分钟」，到点及之后一律 CANCEL_TOO_LATE；
    - waitlisted / pending_review：活动开始前随时可取消，开始后 EVENT_STARTED；
    - checked_in / cancelled / rejected：终态，分别返回 ALREADY_CHECKED_IN /
      ALREADY_CANCELLED / SIGNUP_REJECTED。
    """
    start = ensure_utc(event_start_at)
    moment = ensure_utc(now)
    window = CancelWindow(
        event_start_at=start,
        deadline_at=cancel_deadline(start, deadline_minutes),
        deadline_minutes=deadline_minutes,
    )
    terminal_error = TERMINAL_STATUS_ERRORS.get(status)
    if terminal_error is not None:
        raise terminal_error(_status_message(status))
    if status == STATUS_CONFIRMED:
        if moment >= window.deadline_at:
            raise errors.CancelTooLateError(
                "已确认的报名须在活动开始前 "
                f"{deadline_minutes} 分钟（{window.deadline_at.isoformat()}）之前取消",
                details={
                    "cancel_deadline_at": window.deadline_at.isoformat(),
                    "event_start_at": start.isoformat(),
                    "deadline_minutes": deadline_minutes,
                },
            )
        return window
    if status in CANCELLABLE_BEFORE_START_STATUSES:
        if moment >= start:
            raise errors.EventStartedError("活动已开始，该状态的报名不可取消")
        return window
    raise errors.UnknownSignupStatusError(f"未知报名状态：{status}")


def _status_message(status: str) -> str:
    """终态错误的中文说明。"""
    messages = {
        STATUS_CHECKED_IN: "报名已签到，不可取消",
        STATUS_CANCELLED: "报名已取消",
        STATUS_REJECTED: "报名已被拒绝，不可取消",
    }
    return messages.get(status, "当前状态不可取消")


def released_seat_for(original_status: str) -> bool:
    """只有原本占用名额的 confirmed 取消才释放座位。"""
    return original_status == STATUS_CONFIRMED


def reason_label(reason: CancelReason) -> str:
    """取消原因的中文标签（事件载荷与日志用）。"""
    labels = {
        CancelReason.SCHEDULE_CONFLICT: "时间冲突",
        CancelReason.NO_LONGER_INTERESTED: "不再感兴趣",
        CancelReason.OTHER: "其他",
    }
    return labels[reason]
