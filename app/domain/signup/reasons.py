"""取消原因枚举与说明文字校验。"""
from __future__ import annotations

from enum import StrEnum

from app.domain.signup.errors import InvalidCancelReasonError


class CancelReason(StrEnum):
    """取消原因：三类固定取值。"""

    SCHEDULE_CONFLICT = "schedule_conflict"
    NO_LONGER_INTERESTED = "no_longer_interested"
    OTHER = "other"


REASON_TEXT_MAX_LENGTH = 100
CANCEL_REASON_VALUES: tuple[str, ...] = tuple(reason.value for reason in CancelReason)


def parse_reason(value: str) -> CancelReason:
    """把请求体里的字符串转成枚举；非法取值一律 422。"""
    try:
        return CancelReason(value)
    except ValueError as exc:
        allowed = " / ".join(reason.value for reason in CancelReason)
        raise InvalidCancelReasonError(f"reason 只能是 {allowed}") from exc


def normalize_reason_text(reason: CancelReason, text: str | None) -> str | None:
    """校验并归一化说明文字：仅 other 允许填写，去掉首尾空白后最多 100 字符。"""
    cleaned = (text or "").strip()
    if reason is CancelReason.OTHER:
        if not cleaned:
            raise InvalidCancelReasonError("reason=other 时必须填写说明文字")
        if len(cleaned) > REASON_TEXT_MAX_LENGTH:
            raise InvalidCancelReasonError(
                f"说明文字最多 {REASON_TEXT_MAX_LENGTH} 个字符，实际 {len(cleaned)}"
            )
        return cleaned
    if cleaned:
        raise InvalidCancelReasonError("仅 reason=other 允许填写说明文字")
    return None
