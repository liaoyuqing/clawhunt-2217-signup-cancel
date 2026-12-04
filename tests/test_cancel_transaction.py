"""取消的原子性：一次提交、失败整体回滚。"""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import event as sa_event
from sqlalchemy.orm import Session as OrmSession

from app.repositories.domain_event_repo import DomainEventRepository
from tests.conftest import auth
from tests.support import (
    EVENT_START,
    MEMBER_A,
    SIGNUP_CONFIRMED,
    count_domain_events,
    load_signup,
    load_ticket,
)

CANCEL_URL = "/api/mini/signups/{signup_id}/cancel"


def _cancel(client, signup_id: str = SIGNUP_CONFIRMED, member_id: str = MEMBER_A):
    return client.post(
        CANCEL_URL.format(signup_id=signup_id),
        json={"reason": "schedule_conflict"},
        headers=auth(member_id),
    )


def test_cancel_commits_exactly_once(client, clock):
    """报名状态、电子票、事件三步写入落在同一个事务里，只提交一次。"""
    clock.set(EVENT_START - timedelta(minutes=121))
    commits = {"count": 0}

    def _after_commit(session: OrmSession) -> None:
        commits["count"] += 1

    sa_event.listen(OrmSession, "after_commit", _after_commit)
    try:
        response = _cancel(client)
    finally:
        sa_event.remove(OrmSession, "after_commit", _after_commit)

    assert response.status_code == 200
    assert commits["count"] == 1


def test_failure_after_ticket_update_rolls_back_everything(
    client, clock, monkeypatch, session_factory
):
    """事件写入失败时，报名状态与电子票一并回滚，不留半成品。"""
    clock.set(EVENT_START - timedelta(minutes=121))

    def _boom(*args, **kwargs):
        raise RuntimeError("事件写入失败（测试注入）")

    monkeypatch.setattr(DomainEventRepository, "append", _boom)
    response = _cancel(client)

    assert response.status_code == 500
    signup = load_signup(session_factory, SIGNUP_CONFIRMED)
    assert signup.status == "confirmed"
    assert signup.cancelled_at is None
    ticket = load_ticket(session_factory, SIGNUP_CONFIRMED)
    assert ticket.revoked_at is None
    assert ticket.status == "active"
    assert count_domain_events(session_factory) == 0


def test_rejected_cancel_leaves_no_trace(client, clock, session_factory):
    """超时拒绝（409）不产生任何写入：无事件、无取消时间、票仍有效。"""
    clock.set(EVENT_START - timedelta(minutes=119))
    response = _cancel(client)

    assert response.status_code == 409
    signup = load_signup(session_factory, SIGNUP_CONFIRMED)
    assert signup.cancelled_at is None
    assert signup.cancel_reason is None
    assert load_ticket(session_factory, SIGNUP_CONFIRMED).revoked_at is None
    assert count_domain_events(session_factory) == 0
