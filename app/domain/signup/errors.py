"""领域异常：统一携带 HTTP 状态码与业务错误码。"""
from __future__ import annotations


class SignupError(Exception):
    """报名领域异常基类。"""

    http_status: int = 400
    code: str = "SIGNUP_ERROR"

    def __init__(self, message: str = "", details: dict | None = None) -> None:
        self.message = message or self.code
        self.details = details or {}
        super().__init__(self.message)


class UnauthenticatedError(SignupError):
    """未提供有效会员身份。"""

    http_status = 401
    code = "UNAUTHENTICATED"


class NotFoundError(SignupError):
    """报名记录不存在，或不属于当前会员（不区分两者，避免泄露存在性）。"""

    http_status = 404
    code = "NOT_FOUND"


class CancelTooLateError(SignupError):
    """已确认的报名超过了取消时限。"""

    http_status = 409
    code = "CANCEL_TOO_LATE"


class EventStartedError(SignupError):
    """活动已开始，候补/待审核报名不再允许取消。"""

    http_status = 409
    code = "EVENT_STARTED"


class AlreadyCheckedInError(SignupError):
    """已签到的报名不可取消。"""

    http_status = 409
    code = "ALREADY_CHECKED_IN"


class AlreadyCancelledError(SignupError):
    """报名已被取消。"""

    http_status = 409
    code = "ALREADY_CANCELLED"


class SignupRejectedError(SignupError):
    """报名已被拒绝。"""

    http_status = 409
    code = "SIGNUP_REJECTED"


class InvalidCancelReasonError(SignupError):
    """取消原因取值或说明文字不合法。"""

    http_status = 422
    code = "INVALID_CANCEL_REASON"


class UnknownSignupStatusError(SignupError):
    """库中出现未知报名状态（数据异常兜底）。"""

    http_status = 409
    code = "SIGNUP_STATUS_UNSUPPORTED"
