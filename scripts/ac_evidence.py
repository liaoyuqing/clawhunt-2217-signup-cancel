"""按四条验收标准在真实 PostgreSQL 16 上实跑接口，生成机器可读证据。

用法：
    python scripts/ac_evidence.py

环境变量：TEST_DATABASE_URL（必填，真实 PostgreSQL 16 测试库）、
DB_SCHEMA（可选，默认 clawhunt_2217_evidence）。

产出：
- docs/checks/ac-states.log：固定字段 AC | 状态项 | 期望值 | 实测值 | 证据文件；
- docs/checks/ac-states.json：同一批断言的 JSON 形态。
"""
from __future__ import annotations

import json
import os
import sys
from datetime import timedelta
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

SCHEMA = os.environ.get("DB_SCHEMA", "").strip() or "clawhunt_2217_evidence"
os.environ["DB_SCHEMA"] = SCHEMA

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, select, text  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.config import Settings  # noqa: E402
from app.domain.signup.tickets import ticket_is_usable  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models.base import Base  # noqa: E402
from app.models.domain_event import DomainEvent  # noqa: E402
from app.models.ticket import EventTicket  # noqa: E402
from tests.support import (  # noqa: E402
    EVENT_START,
    MEMBER_A,
    MEMBER_B,
    MEMBER_D,
    SIGNUP_CHECKED_IN,
    SIGNUP_CONFIRMED,
    SIGNUP_SECOND_EVENT,
    FixedClock,
    seed,
)

CHECK_DIR = REPO_ROOT / "docs" / "checks"
CANCEL_URL = "/api/mini/signups/{signup_id}/cancel"
SIGNUPS = f'"{SCHEMA}".event_signups'
TICKETS = f'"{SCHEMA}".event_tickets'
EVENTS = f'"{SCHEMA}".domain_events'
ROWS: list[dict[str, str]] = []


def record(ac: str, item: str, expected: str, actual: str, evidence: str) -> None:
    """记一条断言。"""
    ROWS.append(
        {
            "AC": ac,
            "状态项": item,
            "期望值": expected,
            "实测值": actual,
            "证据文件": evidence,
        }
    )
    ROWS[-1]["_ok"] = "yes" if expected == actual else "no"


def cancel(client: TestClient, signup_id: str, member_id: str, payload: dict):
    """调用取消接口。"""
    return client.post(
        CANCEL_URL.format(signup_id=signup_id),
        json=payload,
        headers={"X-Member-Id": member_id},
    )


def main() -> int:
    """入口。"""
    database_url = os.environ.get("TEST_DATABASE_URL", "").strip()
    if not database_url:
        sys.stderr.write("TEST_DATABASE_URL 未设置\n")
        return 2

    engine = create_engine(database_url, future=True, pool_pre_ping=True)
    with engine.begin() as connection:
        connection.exec_driver_sql(f'CREATE SCHEMA IF NOT EXISTS "{SCHEMA}"')
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)
    with factory() as session:
        seed(session)
        server_version = session.scalar(text("show server_version"))

    clock = FixedClock(EVENT_START - timedelta(minutes=121))
    settings = Settings(
        database_url=database_url,
        db_schema=SCHEMA,
        cancel_deadline_minutes=120,
    )
    application = create_app(settings)
    application.state.session_factory = factory
    application.state.clock = clock
    evidence_file = "docs/checks/ac-states.log"

    with TestClient(application, raise_server_exceptions=False) as client:
        # AC1：119 分钟拒绝
        clock.set(EVENT_START - timedelta(minutes=119))
        too_late = cancel(client, SIGNUP_CONFIRMED, MEMBER_A, {"reason": "schedule_conflict"})
        body = too_late.json()
        record("AC1", "活动开始前 119 分钟取消 confirmed 的 HTTP 状态", "409",
               str(too_late.status_code), evidence_file)
        record("AC1", "活动开始前 119 分钟取消 confirmed 的错误码", "CANCEL_TOO_LATE",
               str(body.get("code")), evidence_file)
        with factory() as session:
            unchanged = session.scalar(
                text(f"select status from {SIGNUPS} where id = :id"),
                {"id": SIGNUP_CONFIRMED},
            )
            ticket_rows = session.scalar(
                text(
                    f"select count(*) from {TICKETS} where signup_id = :id "
                    "and revoked_at is not null"
                ),
                {"id": SIGNUP_CONFIRMED},
            )
            event_rows = session.scalar(text(f"select count(*) from {EVENTS}"))
        record("AC1", "拒绝后报名状态", "confirmed", str(unchanged), evidence_file)
        record("AC1", "拒绝后已作废电子票数量", "0", str(ticket_rows), evidence_file)
        record("AC1", "拒绝后领域事件数量", "0", str(event_rows), evidence_file)

        # AC1：121 分钟成功
        clock.set(EVENT_START - timedelta(minutes=121))
        accepted = cancel(client, SIGNUP_CONFIRMED, MEMBER_A, {"reason": "schedule_conflict"})
        accepted_body = accepted.json()
        record("AC1", "活动开始前 121 分钟取消 confirmed 的 HTTP 状态", "200",
               str(accepted.status_code), evidence_file)
        record("AC1", "活动开始前 121 分钟取消后的报名状态", "cancelled",
               str(accepted_body.get("status")), evidence_file)
        record("AC1", "返回的取消时限（分钟）", "120",
               str(accepted_body.get("deadline_minutes")), evidence_file)

        # AC2：电子票作废 + 事件
        with factory() as session:
            ticket = session.scalar(
                select(EventTicket).where(EventTicket.signup_id == SIGNUP_CONFIRMED)
            )
            events = list(
                session.scalars(select(DomainEvent).order_by(DomainEvent.created_at))
            )
            cancelled_row = session.execute(
                text(
                    f"select status, cancelled_at, cancel_reason from {SIGNUPS} where id = :id"
                ),
                {"id": SIGNUP_CONFIRMED},
            ).fetchone()
        record("AC2", "取消 confirmed 后电子票 revoked_at 是否非空",
               "yes", "yes" if ticket is not None and ticket.revoked_at else "no", evidence_file)
        record("AC2", "电子票状态", "revoked", str(ticket.status if ticket else "missing"),
               evidence_file)
        record("AC2", "电子票是否仍可用于验票", "no",
               "yes" if ticket_is_usable(ticket) else "no", evidence_file)
        record("AC2", "领域事件数量", "1", str(len(events)), evidence_file)
        record("AC2", "领域事件类型", "signup.cancelled",
               str(events[0].event_type if events else "missing"), evidence_file)
        record("AC2", "事件载荷 released_seat", "true",
               str(events[0].payload.get("released_seat") if events else "missing").lower(),
               evidence_file)
        record("AC2", "事件载荷 event_id", "event-0001",
               str(events[0].payload.get("event_id") if events else "missing"), evidence_file)
        record("AC2", "事件载荷 signup_id", SIGNUP_CONFIRMED,
               str(events[0].payload.get("signup_id") if events else "missing"), evidence_file)
        record("AC2", "响应中的 released_seat", "true",
               str(accepted_body.get("released_seat")).lower(), evidence_file)
        record("AC2", "同事务写入的 cancelled_at / cancel_reason", "cancelled_at 非空 / schedule_conflict",
               ("cancelled_at 非空" if cancelled_row and cancelled_row[1] else "cancelled_at 为空")
               + " / " + str(cancelled_row[2] if cancelled_row else "missing"), evidence_file)

        # AC3：他人 signup_id → 404
        other = cancel(client, SIGNUP_SECOND_EVENT, MEMBER_B, {"reason": "schedule_conflict"})
        other_body = other.json()
        record("AC3", "用他人 signup_id 取消的 HTTP 状态", "404", str(other.status_code),
               evidence_file)
        record("AC3", "用他人 signup_id 取消的错误码", "NOT_FOUND",
               str(other_body.get("code")), evidence_file)
        with factory() as session:
            other_status = session.scalar(
                text(f"select status from {SIGNUPS} where id = :id"),
                {"id": SIGNUP_SECOND_EVENT},
            )
        record("AC3", "他人报名状态未被改动", "confirmed", str(other_status), evidence_file)

        # AC4：已签到 → 409
        clock.set(EVENT_START - timedelta(minutes=30))
        checked_in = cancel(client, SIGNUP_CHECKED_IN, MEMBER_D, {"reason": "schedule_conflict"})
        checked_body = checked_in.json()
        record("AC4", "已签到报名取消的 HTTP 状态", "409", str(checked_in.status_code),
               evidence_file)
        record("AC4", "已签到报名取消的错误码", "ALREADY_CHECKED_IN",
               str(checked_body.get("code")), evidence_file)
        with factory() as session:
            checked_status = session.scalar(
                text(f"select status from {SIGNUPS} where id = :id"),
                {"id": SIGNUP_CHECKED_IN},
            )
            checked_ticket = session.scalar(
                select(EventTicket).where(EventTicket.signup_id == SIGNUP_CHECKED_IN)
            )
        record("AC4", "已签到报名状态保持不变", "checked_in", str(checked_status), evidence_file)
        record("AC4", "已签到电子票 revoked_at", "None",
               str(checked_ticket.revoked_at if checked_ticket else "missing"), evidence_file)

    CHECK_DIR.mkdir(parents=True, exist_ok=True)
    header = "AC | 状态项 | 期望值 | 实测值 | 证据文件"
    lines = [
        "command: python scripts/ac_evidence.py",
        f"database_server_version: {server_version}",
        f"schema: {SCHEMA}",
        f"cancel_deadline_minutes: {settings.cancel_deadline_minutes}",
        header,
    ]
    for row in ROWS:
        lines.append(
            " | ".join([row["AC"], row["状态项"], row["期望值"], row["实测值"], row["证据文件"]])
        )
    failed = [row for row in ROWS if row["_ok"] != "yes"]
    lines.append(f"assertions: {len(ROWS)}")
    lines.append(f"mismatches: {len(failed)}")
    (CHECK_DIR / "ac-states.log").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (CHECK_DIR / "ac-states.json").write_text(
        json.dumps({"rows": ROWS, "mismatches": len(failed)}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    with engine.begin() as connection:
        connection.exec_driver_sql(f'DROP SCHEMA IF EXISTS "{SCHEMA}" CASCADE')
    engine.dispose()
    sys.stdout.buffer.write(("\n".join(lines) + "\n").encode("utf-8"))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
