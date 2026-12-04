"""reason 枚举与 other 说明文字（≤100 字符）的请求校验。"""
from __future__ import annotations

from datetime import timedelta

from tests.conftest import auth
from tests.support import (
    EVENT_START,
    MEMBER_A,
    SIGNUP_CONFIRMED,
    count_domain_events,
    load_signup,
)

CANCEL_URL = "/api/mini/signups/{signup_id}/cancel"


def _post(client, payload: dict, member_id: str = MEMBER_A):
    return client.post(
        CANCEL_URL.format(signup_id=SIGNUP_CONFIRMED),
        json=payload,
        headers=auth(member_id),
    )


def test_invalid_reason_returns_422(client, clock):
    """枚举外的 reason 一律 422 INVALID_CANCEL_REASON。"""
    clock.set(EVENT_START - timedelta(minutes=121))
    response = _post(client, {"reason": "bored"})

    assert response.status_code == 422
    assert response.json()["code"] == "INVALID_CANCEL_REASON"


def test_missing_reason_returns_422(client, clock):
    """缺少 reason 字段同样 422。"""
    clock.set(EVENT_START - timedelta(minutes=121))
    response = _post(client, {})

    assert response.status_code == 422
    assert response.json()["code"] == "INVALID_CANCEL_REASON"


def test_other_without_text_returns_422(client, clock, session_factory):
    """reason=other 未附文字：422，且不落库。"""
    clock.set(EVENT_START - timedelta(minutes=121))
    response = _post(client, {"reason": "other"})

    assert response.status_code == 422
    assert response.json()["code"] == "INVALID_CANCEL_REASON"
    assert load_signup(session_factory, SIGNUP_CONFIRMED).status == "confirmed"
    assert count_domain_events(session_factory) == 0


def test_other_text_longer_than_100_chars_returns_422(client, clock):
    """other 说明文字超过 100 字符：422。"""
    clock.set(EVENT_START - timedelta(minutes=121))
    response = _post(client, {"reason": "other", "reason_text": "字" * 101})

    assert response.status_code == 422
    assert response.json()["code"] == "INVALID_CANCEL_REASON"


def test_other_text_exactly_100_chars_accepted(client, clock, session_factory):
    """正好 100 字符可以通过，并按原样入库。"""
    clock.set(EVENT_START - timedelta(minutes=121))
    text = "字" * 100
    response = _post(client, {"reason": "other", "reason_text": text})

    assert response.status_code == 200
    assert response.json()["cancel_reason_text"] == text
    signup = load_signup(session_factory, SIGNUP_CONFIRMED)
    assert signup.cancel_reason_text == text
    assert len(signup.cancel_reason_text) == 100


def test_reason_text_is_trimmed(client, clock, session_factory):
    """说明文字去掉首尾空白后入库。"""
    clock.set(EVENT_START - timedelta(minutes=121))
    response = _post(client, {"reason": "other", "reason_text": "  临时出差  "})

    assert response.status_code == 200
    assert response.json()["cancel_reason_text"] == "临时出差"
    assert load_signup(session_factory, SIGNUP_CONFIRMED).cancel_reason_text == "临时出差"


def test_reason_text_rejected_for_non_other_reason(client, clock):
    """非 other 原因附带说明文字：422，避免无意义字段混淆审计。"""
    clock.set(EVENT_START - timedelta(minutes=121))
    response = _post(client, {"reason": "schedule_conflict", "reason_text": "有冲突"})

    assert response.status_code == 422
    assert response.json()["code"] == "INVALID_CANCEL_REASON"


def test_unknown_field_returns_422(client, clock):
    """请求体多出字段：422 INVALID_REQUEST（拒绝多余输入）。"""
    clock.set(EVENT_START - timedelta(minutes=121))
    response = _post(client, {"reason": "schedule_conflict", "member_id": "member-9999"})

    assert response.status_code == 422
    assert response.json()["code"] == "INVALID_REQUEST"


def test_all_three_reasons_are_accepted(client, clock):
    """三条合法原因分别在三条自有报名上验证成功。"""
    from tests.support import MEMBER_B, MEMBER_C, SIGNUP_PENDING, SIGNUP_WAITLISTED

    clock.set(EVENT_START - timedelta(minutes=121))
    first = _post(client, {"reason": "schedule_conflict"})
    assert first.status_code == 200
    assert first.json()["cancel_reason"] == "schedule_conflict"

    second = client.post(
        CANCEL_URL.format(signup_id=SIGNUP_WAITLISTED),
        json={"reason": "no_longer_interested"},
        headers=auth(MEMBER_B),
    )
    assert second.status_code == 200
    assert second.json()["cancel_reason"] == "no_longer_interested"

    third = client.post(
        CANCEL_URL.format(signup_id=SIGNUP_PENDING),
        json={"reason": "other", "reason_text": "行程变更"},
        headers=auth(MEMBER_C),
    )
    assert third.status_code == 200
    assert third.json()["cancel_reason"] == "other"
