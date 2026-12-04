"""AC2：取消 confirmed 后电子票作废并发 released_seat=true 的事件。"""
from __future__ import annotations

from datetime import datetime, timedelta

from app.domain.signup.tickets import ticket_is_usable
from tests.conftest import auth
from tests.support import (
    EVENT_START,
    MEMBER_A,
    MEMBER_B,
    MEMBER_C,
    SIGNUP_CONFIRMED,
    SIGNUP_PENDING,
    SIGNUP_WAITLISTED,
    TICKET_CONFIRMED,
    count_domain_events,
    list_domain_events,
    load_signup,
    load_ticket,
)

CANCEL_URL = "/api/mini/signups/{signup_id}/cancel"


def _cancel(client, signup_id: str, member_id: str, reason: str = "schedule_conflict", text=None):
    """调用取消接口。"""
    payload: dict = {"reason": reason}
    if text is not None:
        payload["reason_text"] = text
    return client.post(CANCEL_URL.format(signup_id=signup_id), json=payload, headers=auth(member_id))


def test_confirmed_cancel_revokes_ticket(client, clock, session_factory):
    """电子票 revoked_at 被置为当前时间，且二维码立即不可用。"""
    clock.set(EVENT_START - timedelta(minutes=121))
    response = _cancel(client, SIGNUP_CONFIRMED, MEMBER_A)

    assert response.status_code == 200
    body = response.json()
    assert body["ticket_revoked_at"] is not None
    assert datetime.fromisoformat(body["ticket_revoked_at"]) == clock.now()

    ticket = load_ticket(session_factory, SIGNUP_CONFIRMED)
    assert ticket.id == TICKET_CONFIRMED
    assert ticket.revoked_at is not None
    assert datetime.fromisoformat(ticket.revoked_at.isoformat()) == clock.now()
    assert ticket.status == "revoked"
    assert ticket_is_usable(ticket) is False


def test_confirmed_cancel_emits_released_seat_event(client, clock, session_factory):
    """同一事务内发出 signup.cancelled 事件，载荷含 event_id / signup_id / released_seat。"""
    clock.set(EVENT_START - timedelta(minutes=121))
    response = _cancel(client, SIGNUP_CONFIRMED, MEMBER_A)
    assert response.status_code == 200

    events = list_domain_events(session_factory)
    assert len(events) == 1
    event = events[0]
    assert event.event_type == "signup.cancelled"
    assert event.aggregate_type == "event_signup"
    assert event.aggregate_id == SIGNUP_CONFIRMED
    assert event.payload["event_id"] == "event-0001"
    assert event.payload["signup_id"] == SIGNUP_CONFIRMED
    assert event.payload["released_seat"] is True
    assert event.payload["reason"] == "schedule_conflict"
    assert event.published_at is None
    assert event.org_id == "org-2217"
    assert event.site_id == "site-2217"


def test_cancel_emits_exactly_one_event_per_request(client, clock, session_factory):
    """一次取消只落一条事件。"""
    clock.set(EVENT_START - timedelta(minutes=121))
    assert _cancel(client, SIGNUP_CONFIRMED, MEMBER_A).status_code == 200
    assert count_domain_events(session_factory) == 1


def test_waitlisted_cancel_emits_event_without_seat_release(client, clock, session_factory):
    """候补取消同样发事件，但不释放座位（released_seat=false），也不涉及电子票。"""
    clock.set(EVENT_START - timedelta(minutes=30))
    response = _cancel(client, SIGNUP_WAITLISTED, MEMBER_B, "no_longer_interested")

    assert response.status_code == 200
    assert response.json()["released_seat"] is False
    assert response.json()["ticket_revoked_at"] is None
    events = list_domain_events(session_factory)
    assert len(events) == 1
    assert events[0].payload["released_seat"] is False
    assert events[0].payload["signup_id"] == SIGNUP_WAITLISTED
    assert load_ticket(session_factory, SIGNUP_WAITLISTED) is None


def test_pending_review_cancel_emits_event(client, clock, session_factory):
    """待审核取消发事件，released_seat=false。"""
    clock.set(EVENT_START - timedelta(minutes=10))
    response = _cancel(client, SIGNUP_PENDING, MEMBER_C, "other", "临时出差，无法到场")

    assert response.status_code == 200
    assert response.json()["cancel_reason"] == "other"
    assert response.json()["cancel_reason_text"] == "临时出差，无法到场"
    events = list_domain_events(session_factory)
    assert len(events) == 1
    assert events[0].payload["released_seat"] is False


def test_revoked_ticket_is_not_revoked_again(client, clock, session_factory):
    """已取消报名的历史电子票保持原作废时间，不被二次改写。"""
    from tests.support import SIGNUP_CANCELLED

    clock.set(EVENT_START - timedelta(minutes=121))
    before = load_ticket(session_factory, SIGNUP_CANCELLED)
    response = _cancel(client, SIGNUP_CANCELLED, "member-0005")
    assert response.status_code == 409
    after = load_ticket(session_factory, SIGNUP_CANCELLED)
    assert after.revoked_at == before.revoked_at
    assert count_domain_events(session_factory) == 0


def test_checked_in_ticket_remains_usable_after_rejected_cancel(
    client, clock, session_factory
):
    """已签到报名取消被拒时，电子票仍保持可用（未被误作废）。"""
    from tests.support import SIGNUP_CHECKED_IN, TICKET_CHECKED_IN

    clock.set(EVENT_START - timedelta(minutes=5))
    response = _cancel(client, SIGNUP_CHECKED_IN, "member-0004")
    assert response.status_code == 409
    ticket = load_ticket(session_factory, SIGNUP_CHECKED_IN)
    assert ticket.id == TICKET_CHECKED_IN
    assert ticket.revoked_at is None
    assert ticket_is_usable(ticket) is True
