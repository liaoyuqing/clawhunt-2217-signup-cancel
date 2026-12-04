"""AC4：已签到返回 409；其余终态与可取消状态逐一核对。"""
from __future__ import annotations

from datetime import timedelta

from tests.conftest import auth
from tests.support import (
    EVENT_START,
    MEMBER_D,
    MEMBER_E,
    MEMBER_F,
    MEMBER_B,
    SIGNUP_CANCELLED,
    SIGNUP_CHECKED_IN,
    SIGNUP_PENDING,
    SIGNUP_REJECTED,
    SIGNUP_WAITLISTED,
    TICKET_CHECKED_IN,
    count_domain_events,
    load_signup,
    load_ticket,
)

CANCEL_URL = "/api/mini/signups/{signup_id}/cancel"


def _cancel(client, signup_id: str, member_id: str, reason: str = "schedule_conflict"):
    return client.post(
        CANCEL_URL.format(signup_id=signup_id),
        json={"reason": reason},
        headers=auth(member_id),
    )


def test_checked_in_signup_cancel_returns_409(client, clock, session_factory):
    """AC4：已签到报名取消 → 409 ALREADY_CHECKED_IN，记录与电子票均不变。"""
    clock.set(EVENT_START - timedelta(minutes=30))
    response = _cancel(client, SIGNUP_CHECKED_IN, MEMBER_D)

    assert response.status_code == 409
    assert response.json()["code"] == "ALREADY_CHECKED_IN"

    signup = load_signup(session_factory, SIGNUP_CHECKED_IN)
    assert signup.status == "checked_in"
    assert signup.cancelled_at is None
    assert signup.checked_in_at is not None
    ticket = load_ticket(session_factory, SIGNUP_CHECKED_IN)
    assert ticket.id == TICKET_CHECKED_IN
    assert ticket.revoked_at is None
    assert count_domain_events(session_factory) == 0


def test_cancelled_signup_cancel_returns_409(client, clock, session_factory):
    """已取消报名再次取消 → 409 ALREADY_CANCELLED。"""
    clock.set(EVENT_START - timedelta(minutes=121))
    response = _cancel(client, SIGNUP_CANCELLED, MEMBER_E)

    assert response.status_code == 409
    assert response.json()["code"] == "ALREADY_CANCELLED"
    signup = load_signup(session_factory, SIGNUP_CANCELLED)
    assert signup.status == "cancelled"
    assert signup.cancel_reason == "no_longer_interested"
    assert count_domain_events(session_factory) == 0


def test_rejected_signup_cancel_returns_409(client, clock, session_factory):
    """已拒绝报名取消 → 409 SIGNUP_REJECTED。"""
    clock.set(EVENT_START - timedelta(minutes=121))
    response = _cancel(client, SIGNUP_REJECTED, MEMBER_F)

    assert response.status_code == 409
    assert response.json()["code"] == "SIGNUP_REJECTED"
    assert load_signup(session_factory, SIGNUP_REJECTED).status == "rejected"


def test_pending_review_cancel_before_start_succeeds(client, clock, session_factory):
    """pending_review 在活动开始前随时可取消。"""
    clock.set(EVENT_START - timedelta(minutes=2))
    response = _cancel(client, SIGNUP_PENDING, "member-0003", "no_longer_interested")

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"
    assert load_signup(session_factory, SIGNUP_PENDING).status == "cancelled"


def test_pending_review_after_start_returns_409(client, clock):
    """pending_review 在活动开始后不可取消。"""
    clock.set(EVENT_START)
    response = _cancel(client, SIGNUP_PENDING, "member-0003")

    assert response.status_code == 409
    assert response.json()["code"] == "EVENT_STARTED"


def test_waitlisted_before_start_succeeds_and_keeps_sequence(client, clock, session_factory):
    """waitlisted 取消保留自己的 waitlist_seq，不改写他人序号。"""
    clock.set(EVENT_START - timedelta(minutes=90))
    response = _cancel(client, SIGNUP_WAITLISTED, MEMBER_B, "schedule_conflict")

    assert response.status_code == 200
    signup = load_signup(session_factory, SIGNUP_WAITLISTED)
    assert signup.status == "cancelled"
    assert signup.waitlist_seq == 1
    assert signup.cancelled_at is not None
