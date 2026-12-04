"""AC3：用他人的 signup_id 调用返回 404，且不泄露记录是否存在。"""
from __future__ import annotations

from datetime import timedelta

from tests.conftest import auth
from tests.support import (
    EVENT_START,
    MEMBER_A,
    MEMBER_B,
    SIGNUP_CONFIRMED,
    SIGNUP_SOFT_DELETED,
    SIGNUP_UNKNOWN,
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


def test_other_member_signup_returns_404(client, clock, session_factory):
    """会员乙取消会员甲的报名：404，且甲的记录与电子票不受影响。"""
    clock.set(EVENT_START - timedelta(minutes=121))
    response = _cancel(client, SIGNUP_CONFIRMED, MEMBER_B)

    assert response.status_code == 404
    assert response.json()["code"] == "NOT_FOUND"
    signup = load_signup(session_factory, SIGNUP_CONFIRMED)
    assert signup.member_id == MEMBER_A
    assert signup.status == "confirmed"
    assert load_ticket(session_factory, SIGNUP_CONFIRMED).revoked_at is None
    assert count_domain_events(session_factory) == 0


def test_unknown_signup_returns_same_404_body(client, clock):
    """不存在的 signup_id 与他人的 signup_id 返回完全一致的响应体，不泄露存在性。"""
    clock.set(EVENT_START - timedelta(minutes=121))
    other_member = _cancel(client, SIGNUP_CONFIRMED, MEMBER_B)
    unknown = _cancel(client, SIGNUP_UNKNOWN, MEMBER_B)

    assert other_member.status_code == unknown.status_code == 404
    assert other_member.json() == unknown.json()
    assert set(other_member.json().keys()) == {"code", "message"}


def test_soft_deleted_signup_is_not_found(client, clock):
    """已软删除的报名按不存在处理。"""
    clock.set(EVENT_START - timedelta(minutes=121))
    response = _cancel(client, SIGNUP_SOFT_DELETED, "member-0008")

    assert response.status_code == 404
    assert response.json()["code"] == "NOT_FOUND"


def test_existence_probe_does_not_leak_member_fields(client, clock):
    """404 响应体不包含会员标识、状态等字段。"""
    clock.set(EVENT_START - timedelta(minutes=121))
    body = _cancel(client, SIGNUP_CONFIRMED, MEMBER_B).json()
    flat = str(body)
    assert "member-0001" not in flat
    assert "confirmed" not in flat


def test_missing_member_header_returns_401(client, clock, session_factory):
    """未带会员身份：401，且不触碰数据。"""
    clock.set(EVENT_START - timedelta(minutes=121))
    response = client.post(
        CANCEL_URL.format(signup_id=SIGNUP_CONFIRMED),
        json={"reason": "other", "reason_text": "临时有事"},
    )
    assert response.status_code == 401
    assert response.json()["code"] == "UNAUTHENTICATED"
    assert load_signup(session_factory, SIGNUP_CONFIRMED).status == "confirmed"
    assert count_domain_events(session_factory) == 0
