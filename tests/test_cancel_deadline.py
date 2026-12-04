"""AC1：confirmed 报名的取消时限（119 分钟拒绝 / 121 分钟成功）。"""
from __future__ import annotations

from datetime import datetime, timedelta

from tests.conftest import auth
from tests.support import (
    EVENT_START,
    MEMBER_B,
    SIGNUP_CONFIRMED,
    SIGNUP_SECOND_EVENT,
    SIGNUP_WAITLISTED,
    SECOND_EVENT_START,
    TICKET_CONFIRMED,
    count_domain_events,
    load_signup,
    load_ticket,
)

CANCEL_URL = "/api/mini/signups/{signup_id}/cancel"


def _cancel(client, signup_id: str, member_id: str, reason: str = "schedule_conflict"):
    """调用取消接口。"""
    return client.post(
        CANCEL_URL.format(signup_id=signup_id),
        json={"reason": reason},
        headers=auth(member_id),
    )


def test_confirmed_cancel_119_minutes_before_start_returns_409(
    client, clock, session_factory
):
    """活动开始前 119 分钟：已过 120 分钟取消时限，返回 409 CANCEL_TOO_LATE。"""
    clock.set(EVENT_START - timedelta(minutes=119))
    response = _cancel(client, SIGNUP_CONFIRMED, "member-0001")

    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "CANCEL_TOO_LATE"
    assert body["details"]["deadline_minutes"] == 120
    assert body["details"]["cancel_deadline_at"] == (EVENT_START - timedelta(minutes=120)).isoformat()

    # 拒绝时不得产生任何写入。
    signup = load_signup(session_factory, SIGNUP_CONFIRMED)
    assert signup.status == "confirmed"
    assert signup.cancelled_at is None
    assert signup.cancel_reason is None
    ticket = load_ticket(session_factory, SIGNUP_CONFIRMED)
    assert ticket.revoked_at is None
    assert count_domain_events(session_factory) == 0


def test_confirmed_cancel_121_minutes_before_start_succeeds(client, clock, session_factory):
    """活动开始前 121 分钟：仍在窗口内，取消成功。"""
    clock.set(EVENT_START - timedelta(minutes=121))
    response = _cancel(client, SIGNUP_CONFIRMED, "member-0001")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "cancelled"
    assert body["signup_id"] == SIGNUP_CONFIRMED
    assert body["released_seat"] is True
    assert datetime.fromisoformat(body["cancel_deadline_at"]) == EVENT_START - timedelta(minutes=120)
    assert body["deadline_minutes"] == 120

    signup = load_signup(session_factory, SIGNUP_CONFIRMED)
    assert signup.status == "cancelled"
    assert signup.cancelled_at is not None
    assert signup.cancel_reason == "schedule_conflict"


def test_confirmed_cancel_exactly_at_deadline_returns_409(client, clock):
    """正好 120 分钟（截止时刻）按「不早于」处理，返回 409。"""
    clock.set(EVENT_START - timedelta(minutes=120))
    response = _cancel(client, SIGNUP_CONFIRMED, "member-0001")

    assert response.status_code == 409
    assert response.json()["code"] == "CANCEL_TOO_LATE"


def test_confirmed_cancel_after_event_start_returns_409(client, clock, session_factory):
    """活动已开始：confirmed 同样按超时处理。"""
    clock.set(EVENT_START + timedelta(minutes=5))
    response = _cancel(client, SIGNUP_CONFIRMED, "member-0001")

    assert response.status_code == 409
    assert response.json()["code"] == "CANCEL_TOO_LATE"
    assert load_signup(session_factory, SIGNUP_CONFIRMED).status == "confirmed"


def test_deadline_minutes_can_be_changed_by_configuration(db, session_factory, clock):
    """时限由 SIGNUP_CANCEL_DEADLINE_MINUTES 决定：改成 30 分钟后 45 分钟处可取消。"""
    from app.main import create_app
    from app.config import Settings
    from fastapi.testclient import TestClient
    import os

    clock.set(EVENT_START - timedelta(minutes=45))
    settings = Settings(
        database_url=os.environ["TEST_DATABASE_URL"],
        db_schema=os.environ["DB_SCHEMA"],
        cancel_deadline_minutes=30,
    )
    application = create_app(settings)
    application.state.session_factory = session_factory
    application.state.clock = clock
    with TestClient(application, raise_server_exceptions=False) as custom:
        response = _cancel(custom, SIGNUP_CONFIRMED, "member-0001")
        assert response.status_code == 200
        assert response.json()["deadline_minutes"] == 30
    application.state.engine.dispose()


def test_custom_deadline_rejects_within_window(db, session_factory, clock):
    """时限改成 30 分钟后，开始前 20 分钟取消被拒。"""
    from app.main import create_app
    from app.config import Settings
    from fastapi.testclient import TestClient
    import os

    clock.set(EVENT_START - timedelta(minutes=20))
    settings = Settings(
        database_url=os.environ["TEST_DATABASE_URL"],
        db_schema=os.environ["DB_SCHEMA"],
        cancel_deadline_minutes=30,
    )
    application = create_app(settings)
    application.state.session_factory = session_factory
    application.state.clock = clock
    with TestClient(application, raise_server_exceptions=False) as custom:
        response = _cancel(custom, SIGNUP_CONFIRMED, "member-0001")
        assert response.status_code == 409
        assert response.json()["code"] == "CANCEL_TOO_LATE"
    application.state.engine.dispose()


def test_waitlisted_can_cancel_one_minute_before_start(client, clock, session_factory):
    """waitlisted 不受 120 分钟限制，活动开始前 1 分钟仍可取消。"""
    clock.set(EVENT_START - timedelta(minutes=1))
    response = _cancel(client, SIGNUP_WAITLISTED, MEMBER_B, "no_longer_interested")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "cancelled"
    assert body["released_seat"] is False
    signup = load_signup(session_factory, SIGNUP_WAITLISTED)
    assert signup.status == "cancelled"
    assert signup.waitlist_seq == 1


def test_waitlisted_cannot_cancel_after_event_start(client, clock):
    """活动开始后 waitlisted 不可取消（409 EVENT_STARTED）。"""
    clock.set(EVENT_START + timedelta(minutes=1))
    response = _cancel(client, SIGNUP_WAITLISTED, MEMBER_B)

    assert response.status_code == 409
    assert response.json()["code"] == "EVENT_STARTED"


def test_each_event_uses_its_own_start_time(client, clock, session_factory):
    """取消时限按各自活动开始时间计算：第二场活动在自身开始前 130 分钟可取消。"""
    clock.set(SECOND_EVENT_START - timedelta(minutes=130))
    response = _cancel(client, SIGNUP_SECOND_EVENT, "member-0001")

    assert response.status_code == 200
    assert datetime.fromisoformat(response.json()["cancel_deadline_at"]) == (
        SECOND_EVENT_START - timedelta(minutes=120)
    )
    assert load_signup(session_factory, SIGNUP_SECOND_EVENT).status == "cancelled"
    # 第一场活动的报名不受影响。
    assert load_signup(session_factory, SIGNUP_CONFIRMED).status == "confirmed"


def test_ticket_of_untouched_signup_stays_active(client, clock, session_factory):
    """取消其它报名不会误伤无关电子票。"""
    clock.set(EVENT_START - timedelta(minutes=121))
    assert _cancel(client, SIGNUP_CONFIRMED, "member-0001").status_code == 200
    ticket = load_ticket(session_factory, SIGNUP_CONFIRMED)
    assert ticket.id == TICKET_CONFIRMED
