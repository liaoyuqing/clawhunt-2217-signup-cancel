"""POST /api/mini/signups/{id}/cancel：取消报名。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status

from app.api.deps import get_cancel_service, get_current_member
from app.schemas.signup_cancel import CancelRequest, CancelResponse
from app.services.signup_cancel_service import SignupCancelService

router = APIRouter(prefix="/api/mini/signups", tags=["signup"])


@router.post(
    "/{signup_id}/cancel",
    response_model=CancelResponse,
    status_code=status.HTTP_200_OK,
    responses={
        401: {"description": "缺少会员身份"},
        404: {"description": "报名记录不存在，或不属于当前会员"},
        409: {"description": "当前状态或时间窗口不允许取消"},
        422: {"description": "取消原因取值或说明文字不合法"},
    },
)
def cancel_signup(
    signup_id: str,
    payload: CancelRequest,
    response: Response,
    member_id: str | None = Depends(get_current_member),
    service: SignupCancelService = Depends(get_cancel_service),
) -> CancelResponse:
    """取消本人报名；成功后电子票作废并发出 signup.cancelled 事件。"""
    outcome = service.cancel(
        signup_id=signup_id,
        member_id=member_id,
        reason=payload.reason,
        reason_text=payload.reason_text,
    )
    response.headers["X-Request-Id"] = outcome.domain_event_id
    return CancelResponse(
        signup_id=outcome.signup.id,
        event_id=outcome.signup.event_id,
        status=outcome.signup.status,
        cancelled_at=outcome.signup.cancelled_at,
        cancel_reason=outcome.signup.cancel_reason or "",
        cancel_reason_text=outcome.signup.cancel_reason_text,
        ticket_revoked_at=outcome.ticket_revoked_at,
        released_seat=outcome.released_seat,
        event_start_at=outcome.window.event_start_at,
        cancel_deadline_at=outcome.window.deadline_at,
        deadline_minutes=outcome.window.deadline_minutes,
    )
