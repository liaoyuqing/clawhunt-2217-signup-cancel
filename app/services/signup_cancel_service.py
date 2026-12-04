"""取消报名服务：状态校验、电子票作废、事件发出，单一事务完成。"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from app.clock import Clock, ensure_utc
from app.domain.signup.cancel_policy import (
    CancelWindow,
    evaluate_cancel_window,
    released_seat_for,
)
from app.domain.signup.errors import NotFoundError, UnauthenticatedError
from app.domain.signup.reasons import parse_reason, normalize_reason_text
from app.models.domain_event import EVENT_SIGNUP_CANCELLED
from app.models.event import Event
from app.models.signup import STATUS_CANCELLED, STATUS_CONFIRMED, EventSignup
from app.models.ticket import TICKET_STATUS_REVOKED
from app.repositories.domain_event_repo import DomainEventRepository
from app.repositories.event_repo import EventRepository
from app.repositories.signup_repo import SignupRepository
from app.repositories.ticket_repo import TicketRepository


@dataclass(frozen=True)
class CancelOutcome:
    """取消结果（事务提交后的快照）。"""

    signup: EventSignup
    event: Event
    window: CancelWindow
    ticket_revoked_at: datetime | None
    released_seat: bool
    domain_event_id: str


class SignupCancelService:
    """取消报名用例。"""

    def __init__(
        self,
        session: Session,
        clock: Clock,
        deadline_minutes: int,
        *,
        signups: SignupRepository | None = None,
        events: EventRepository | None = None,
        tickets: TicketRepository | None = None,
        domain_events: DomainEventRepository | None = None,
    ) -> None:
        self._session = session
        self._clock = clock
        self._deadline_minutes = deadline_minutes
        self._signups = signups or SignupRepository(session)
        self._events = events or EventRepository(session)
        self._tickets = tickets or TicketRepository(session)
        self._domain_events = domain_events or DomainEventRepository(session)

    def cancel(
        self,
        *,
        signup_id: str,
        member_id: str | None,
        reason: str,
        reason_text: str | None,
    ) -> CancelOutcome:
        """执行取消；任一校验失败都不产生任何写入。"""
        if not member_id:
            raise UnauthenticatedError("缺少有效的会员身份")
        parsed_reason = parse_reason(reason)
        normalized_text = normalize_reason_text(parsed_reason, reason_text)
        now = ensure_utc(self._clock.now())
        try:
            signup = self._signups.get_owned_for_update(signup_id, member_id)
            if signup is None:
                # 他人报名与不存在的报名共用同一个 404。
                raise NotFoundError("报名记录不存在")
            event = self._events.get_active(signup.event_id)
            if event is None:
                raise NotFoundError("报名记录不存在")
            original_status = signup.status
            window = evaluate_cancel_window(
                status=original_status,
                now=now,
                event_start_at=event.start_at,
                deadline_minutes=self._deadline_minutes,
            )
            signup.status = STATUS_CANCELLED
            signup.cancelled_at = now
            signup.cancel_reason = parsed_reason.value
            signup.cancel_reason_text = normalized_text
            signup.updated_at = now

            ticket_revoked_at: datetime | None = None
            if original_status == STATUS_CONFIRMED:
                ticket = self._tickets.get_by_signup_for_update(signup.id)
                if ticket is not None and ticket.revoked_at is None:
                    ticket.status = TICKET_STATUS_REVOKED
                    ticket.revoked_at = now
                    ticket.updated_at = now
                    ticket_revoked_at = now

            released_seat = released_seat_for(original_status)
            domain_event = self._domain_events.append(
                event_type=EVENT_SIGNUP_CANCELLED,
                aggregate_id=signup.id,
                payload={
                    "event_id": event.id,
                    "signup_id": signup.id,
                    "released_seat": released_seat,
                    "reason": parsed_reason.value,
                    "occurred_at": now.isoformat(),
                },
                occurred_at=now,
                org_id=signup.org_id,
                site_id=signup.site_id,
                created_by=member_id,
            )
            self._session.commit()
        except Exception:
            self._session.rollback()
            raise
        return CancelOutcome(
            signup=signup,
            event=event,
            window=window,
            ticket_revoked_at=ticket_revoked_at,
            released_seat=released_seat,
            domain_event_id=domain_event.id,
        )
