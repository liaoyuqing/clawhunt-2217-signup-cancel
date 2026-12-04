"""测试数据与读取辅助。

所有会员、活动、电子票均为虚构数据，不对应任何真实个人或企业。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.clock import ensure_utc
from app.models.domain_event import DomainEvent
from app.models.event import Event
from app.models.signup import (
    STATUS_CANCELLED,
    STATUS_CHECKED_IN,
    STATUS_CONFIRMED,
    STATUS_PENDING_REVIEW,
    STATUS_REJECTED,
    STATUS_WAITLISTED,
    EventSignup,
)
from app.models.ticket import TICKET_STATUS_ACTIVE, TICKET_STATUS_REVOKED, EventTicket

EVENT_START = datetime(2026, 12, 10, 10, 0, tzinfo=timezone.utc)
SECOND_EVENT_START = datetime(2026, 12, 12, 10, 0, tzinfo=timezone.utc)
EVENT_ID = "event-0001"
SECOND_EVENT_ID = "event-0002"
ORG_ID = "org-2217"
SITE_ID = "site-2217"

MEMBER_A = "member-0001"
MEMBER_B = "member-0002"
MEMBER_C = "member-0003"
MEMBER_D = "member-0004"
MEMBER_E = "member-0005"
MEMBER_F = "member-0006"
MEMBER_G = "member-0007"
MEMBER_H = "member-0008"

SIGNUP_CONFIRMED = "signup-0001"
SIGNUP_WAITLISTED = "signup-0002"
SIGNUP_PENDING = "signup-0003"
SIGNUP_CHECKED_IN = "signup-0004"
SIGNUP_CANCELLED = "signup-0005"
SIGNUP_REJECTED = "signup-0006"
SIGNUP_WAITLISTED_SECOND = "signup-0007"
SIGNUP_WAITLISTED_THIRD = "signup-0008"
SIGNUP_SECOND_EVENT = "signup-0009"
SIGNUP_SOFT_DELETED = "signup-0010"
SIGNUP_UNKNOWN = "signup-9999"

TICKET_CONFIRMED = "ticket-0001"
TICKET_CHECKED_IN = "ticket-0004"
TICKET_CANCELLED = "ticket-0005"


class FixedClock:
    """冻结时钟：测试里显式设定「现在」，验证 119 / 121 分钟边界。"""

    def __init__(self, moment: datetime) -> None:
        self._moment = ensure_utc(moment)

    def now(self) -> datetime:
        return self._moment

    def set(self, moment: datetime) -> None:
        self._moment = ensure_utc(moment)

    def shift(self, **delta: float) -> None:
        self._moment = self._moment + timedelta(**delta)


def _record(instance):
    instance.org_id = ORG_ID
    instance.site_id = SITE_ID
    instance.created_by = "pytest"
    return instance


def seed(session: Session) -> None:
    """写入两场虚构活动、十条报名记录与三张电子票。"""
    session.add_all(
        [
            _record(
                Event(
                    id=EVENT_ID,
                    title="会员开放日（虚构）",
                    status="scheduled",
                    start_at=EVENT_START,
                    capacity=50,
                    allow_waitlist=True,
                )
            ),
            _record(
                Event(
                    id=SECOND_EVENT_ID,
                    title="闭门产业对接会（虚构）",
                    status="scheduled",
                    start_at=SECOND_EVENT_START,
                    capacity=20,
                    allow_waitlist=True,
                )
            ),
        ]
    )
    session.add_all(
        [
            _record(
                EventSignup(
                    id=SIGNUP_CONFIRMED,
                    event_id=EVENT_ID,
                    member_id=MEMBER_A,
                    status=STATUS_CONFIRMED,
                )
            ),
            _record(
                EventSignup(
                    id=SIGNUP_WAITLISTED,
                    event_id=EVENT_ID,
                    member_id=MEMBER_B,
                    status=STATUS_WAITLISTED,
                    waitlist_seq=1,
                )
            ),
            _record(
                EventSignup(
                    id=SIGNUP_PENDING,
                    event_id=EVENT_ID,
                    member_id=MEMBER_C,
                    status=STATUS_PENDING_REVIEW,
                )
            ),
            _record(
                EventSignup(
                    id=SIGNUP_CHECKED_IN,
                    event_id=EVENT_ID,
                    member_id=MEMBER_D,
                    status=STATUS_CHECKED_IN,
                    checked_in_at=EVENT_START - timedelta(minutes=10),
                )
            ),
            _record(
                EventSignup(
                    id=SIGNUP_CANCELLED,
                    event_id=EVENT_ID,
                    member_id=MEMBER_E,
                    status=STATUS_CANCELLED,
                    cancelled_at=EVENT_START - timedelta(days=3),
                    cancel_reason="no_longer_interested",
                )
            ),
            _record(
                EventSignup(
                    id=SIGNUP_REJECTED,
                    event_id=EVENT_ID,
                    member_id=MEMBER_F,
                    status=STATUS_REJECTED,
                )
            ),
            _record(
                EventSignup(
                    id=SIGNUP_WAITLISTED_SECOND,
                    event_id=EVENT_ID,
                    member_id=MEMBER_G,
                    status=STATUS_WAITLISTED,
                    waitlist_seq=2,
                )
            ),
            _record(
                EventSignup(
                    id=SIGNUP_WAITLISTED_THIRD,
                    event_id=EVENT_ID,
                    member_id=MEMBER_H,
                    status=STATUS_WAITLISTED,
                    waitlist_seq=3,
                )
            ),
            _record(
                EventSignup(
                    id=SIGNUP_SECOND_EVENT,
                    event_id=SECOND_EVENT_ID,
                    member_id=MEMBER_A,
                    status=STATUS_CONFIRMED,
                )
            ),
            _record(
                EventSignup(
                    id=SIGNUP_SOFT_DELETED,
                    event_id=EVENT_ID,
                    member_id=MEMBER_H,
                    status=STATUS_CONFIRMED,
                    deleted_at=EVENT_START - timedelta(days=1),
                )
            ),
        ]
    )
    session.add_all(
        [
            _record(
                EventTicket(
                    id=TICKET_CONFIRMED,
                    signup_id=SIGNUP_CONFIRMED,
                    event_id=EVENT_ID,
                    ticket_no="T-2217-0001",
                    qr_token="qr-token-0001",
                    status=TICKET_STATUS_ACTIVE,
                    issued_at=EVENT_START - timedelta(days=7),
                )
            ),
            _record(
                EventTicket(
                    id=TICKET_CHECKED_IN,
                    signup_id=SIGNUP_CHECKED_IN,
                    event_id=EVENT_ID,
                    ticket_no="T-2217-0004",
                    qr_token="qr-token-0004",
                    status=TICKET_STATUS_ACTIVE,
                    issued_at=EVENT_START - timedelta(days=7),
                )
            ),
            _record(
                EventTicket(
                    id=TICKET_CANCELLED,
                    signup_id=SIGNUP_CANCELLED,
                    event_id=EVENT_ID,
                    ticket_no="T-2217-0005",
                    qr_token="qr-token-0005",
                    status=TICKET_STATUS_REVOKED,
                    issued_at=EVENT_START - timedelta(days=7),
                    revoked_at=EVENT_START - timedelta(days=3),
                )
            ),
        ]
    )
    session.commit()


def load_signup(factory: sessionmaker[Session], signup_id: str) -> EventSignup | None:
    """从新会话读取报名记录（验证已提交的真实状态）。"""
    with factory() as session:
        return session.get(EventSignup, signup_id)


def load_ticket(factory: sessionmaker[Session], signup_id: str) -> EventTicket | None:
    """从新会话读取报名对应的电子票。"""
    with factory() as session:
        return session.scalar(select(EventTicket).where(EventTicket.signup_id == signup_id))


def list_domain_events(factory: sessionmaker[Session]) -> list[DomainEvent]:
    """读取全部领域事件（按写入顺序）。"""
    with factory() as session:
        return list(session.scalars(select(DomainEvent).order_by(DomainEvent.created_at)))


def count_domain_events(factory: sessionmaker[Session]) -> int:
    """领域事件条数。"""
    with factory() as session:
        return int(session.scalar(select(func.count()).select_from(DomainEvent)) or 0)
