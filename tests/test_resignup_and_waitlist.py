"""取消后再次报名（部分唯一索引）与候补位次读取时实时计算。"""
from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.domain.signup.waitlist import waitlist_position
from app.models.signup import EventSignup
from tests.conftest import auth
from tests.support import (
    EVENT_ID,
    EVENT_START,
    MEMBER_A,
    MEMBER_B,
    ORG_ID,
    SITE_ID,
    SIGNUP_CANCELLED,
    SIGNUP_CONFIRMED,
    SIGNUP_WAITLISTED,
    SIGNUP_WAITLISTED_SECOND,
    SIGNUP_WAITLISTED_THIRD,
    load_signup,
)

CANCEL_URL = "/api/mini/signups/{signup_id}/cancel"


def _cancel(client, signup_id: str, member_id: str, reason: str = "schedule_conflict"):
    return client.post(
        CANCEL_URL.format(signup_id=signup_id),
        json={"reason": reason},
        headers=auth(member_id),
    )


def test_cancelled_member_can_sign_up_again(client, clock, session_factory):
    """取消后同一会员可再次报名：有效报名唯一索引不覆盖 cancelled 记录。"""
    clock.set(EVENT_START - timedelta(minutes=121))
    assert _cancel(client, SIGNUP_CONFIRMED, MEMBER_A).status_code == 200

    with session_factory() as session:
        session.add(
            EventSignup(
                id="signup-0100",
                org_id=ORG_ID,
                site_id=SITE_ID,
                created_by="pytest",
                event_id=EVENT_ID,
                member_id=MEMBER_A,
                status="confirmed",
            )
        )
        session.commit()
        rows = list(
            session.scalars(
                select(EventSignup).where(
                    EventSignup.event_id == EVENT_ID, EventSignup.member_id == MEMBER_A
                )
            )
        )
    assert {row.status for row in rows} == {"cancelled", "confirmed"}


def test_duplicate_active_signup_is_rejected_by_partial_unique_index(
    db, session_factory
):
    """同一活动同一会员的有效报名只能有一条（数据库层保证）。"""
    with session_factory() as session:
        session.add(
            EventSignup(
                id="signup-0101",
                org_id=ORG_ID,
                site_id=SITE_ID,
                created_by="pytest",
                event_id=EVENT_ID,
                member_id=MEMBER_A,
                status="waitlisted",
                waitlist_seq=9,
            )
        )
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()


def test_waitlist_position_is_one_based_and_ordered(db):
    """候补位次按 waitlist_seq 升序从 1 开始。"""
    assert waitlist_position(db, EVENT_ID, SIGNUP_WAITLISTED) == 1
    assert waitlist_position(db, EVENT_ID, SIGNUP_WAITLISTED_SECOND) == 2
    assert waitlist_position(db, EVENT_ID, SIGNUP_WAITLISTED_THIRD) == 3
    assert waitlist_position(db, EVENT_ID, SIGNUP_CONFIRMED) is None
    assert waitlist_position(db, EVENT_ID, SIGNUP_CANCELLED) is None


def test_cancel_does_not_rewrite_other_waitlist_rows(client, clock, db, session_factory):
    """前一位候补取消后，后面两位位次实时前移，但记录本身未被改写。"""
    before = {
        row.id: (row.waitlist_seq, row.updated_at)
        for row in db.scalars(
            select(EventSignup).where(
                EventSignup.event_id == EVENT_ID,
                EventSignup.status == "waitlisted",
            )
        )
    }
    assert waitlist_position(db, EVENT_ID, SIGNUP_WAITLISTED_SECOND) == 2

    clock.set(EVENT_START - timedelta(minutes=1))
    assert _cancel(client, SIGNUP_WAITLISTED, MEMBER_B, "schedule_conflict").status_code == 200

    db.expire_all()
    assert waitlist_position(db, EVENT_ID, SIGNUP_WAITLISTED) is None
    assert waitlist_position(db, EVENT_ID, SIGNUP_WAITLISTED_SECOND) == 1
    assert waitlist_position(db, EVENT_ID, SIGNUP_WAITLISTED_THIRD) == 2

    after = {
        row.id: (row.waitlist_seq, row.updated_at)
        for row in db.scalars(
            select(EventSignup).where(
                EventSignup.event_id == EVENT_ID,
                EventSignup.status == "waitlisted",
            )
        )
    }
    assert after.keys() == {SIGNUP_WAITLISTED_SECOND, SIGNUP_WAITLISTED_THIRD}
    for signup_id, value in after.items():
        assert value == before[signup_id]
    assert load_signup(session_factory, SIGNUP_WAITLISTED).waitlist_seq == 1


def test_new_waitlisted_signup_appends_at_tail(client, clock, db, session_factory):
    """取消一位后再新增候补，序号接在队尾，位次连续。"""
    clock.set(EVENT_START - timedelta(minutes=1))
    assert _cancel(client, SIGNUP_WAITLISTED, MEMBER_B).status_code == 200

    with session_factory() as session:
        session.add(
            EventSignup(
                id="signup-0102",
                org_id=ORG_ID,
                site_id=SITE_ID,
                created_by="pytest",
                event_id=EVENT_ID,
                member_id="member-0009",
                status="waitlisted",
                waitlist_seq=4,
            )
        )
        session.commit()

    db.expire_all()
    assert waitlist_position(db, EVENT_ID, "signup-0102") == 3
    assert waitlist_position(db, EVENT_ID, SIGNUP_WAITLISTED_SECOND) == 1
