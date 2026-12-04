"""在真实 PostgreSQL 16 上跑一遍取消流程，落可读的请求/响应转录。

用法：
    python scripts/api_transcript.py

环境变量：TEST_DATABASE_URL（必填）、DB_SCHEMA（可选，默认 clawhunt_2217_transcript）。
产出 docs/checks/api-transcript.log。
"""
from __future__ import annotations

import json
import os
import sys
from datetime import timedelta
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

SCHEMA = os.environ.get("DB_SCHEMA", "").strip() or "clawhunt_2217_transcript"
os.environ["DB_SCHEMA"] = SCHEMA

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models.base import Base  # noqa: E402
from tests.support import (  # noqa: E402
    EVENT_START,
    MEMBER_A,
    MEMBER_B,
    MEMBER_D,
    SIGNUP_CHECKED_IN,
    SIGNUP_CONFIRMED,
    SIGNUP_UNKNOWN,
    FixedClock,
    seed,
)

CHECK_DIR = REPO_ROOT / "docs" / "checks"
URL = "/api/mini/signups/{signup_id}/cancel"
LINES: list[str] = []


def call(client: TestClient, label: str, signup_id: str, member: str | None, payload: dict, now) -> None:
    """发一次请求并把请求行、状态码、响应体写进转录。"""
    clock_line = f"frozen_now={now.isoformat()}"
    headers = {"X-Member-Id": member} if member else {}
    body = json.dumps(payload, ensure_ascii=False)
    response = client.post(URL.format(signup_id=signup_id), json=payload, headers=headers)
    LINES.append(f"# {label}")
    LINES.append(f"{clock_line}")
    LINES.append(f"POST {URL.format(signup_id=signup_id)}")
    LINES.append("X-Member-Id: " + (member or "<absent>"))
    LINES.append("request: " + body)
    LINES.append("status: " + str(response.status_code))
    LINES.append("response: " + json.dumps(response.json(), ensure_ascii=False, sort_keys=True))
    LINES.append("")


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
        database_url=database_url, db_schema=SCHEMA, cancel_deadline_minutes=120
    )
    application = create_app(settings)
    application.state.session_factory = factory
    application.state.clock = clock

    with TestClient(application, raise_server_exceptions=False) as client:
        clock.set(EVENT_START - timedelta(minutes=119))
        call(client, "活动开始前 119 分钟，confirmed 取消（超时）", SIGNUP_CONFIRMED,
             MEMBER_A, {"reason": "schedule_conflict"}, clock.now())
        clock.set(EVENT_START - timedelta(minutes=121))
        call(client, "活动开始前 121 分钟，confirmed 取消（成功）", SIGNUP_CONFIRMED,
             MEMBER_A, {"reason": "schedule_conflict"}, clock.now())
        call(client, "同一报名再次取消（已取消）", SIGNUP_CONFIRMED, MEMBER_A,
             {"reason": "other", "reason_text": "重复提交"}, clock.now())
        call(client, "用他人 signup_id 取消", SIGNUP_CONFIRMED, MEMBER_B,
             {"reason": "schedule_conflict"}, clock.now())
        call(client, "取消不存在的 signup_id", SIGNUP_UNKNOWN, MEMBER_A,
             {"reason": "schedule_conflict"}, clock.now())
        clock.set(EVENT_START - timedelta(minutes=30))
        call(client, "已签到报名取消", SIGNUP_CHECKED_IN, MEMBER_D,
             {"reason": "schedule_conflict"}, clock.now())
        call(client, "非法 reason 取值", SIGNUP_CHECKED_IN, MEMBER_D,
             {"reason": "bored"}, clock.now())

    LINES.insert(0, "command: python scripts/api_transcript.py")
    LINES.insert(1, f"database_server_version: {server_version}")
    LINES.insert(2, f"schema: {SCHEMA}")
    LINES.insert(3, "")

    CHECK_DIR.mkdir(parents=True, exist_ok=True)
    (CHECK_DIR / "api-transcript.log").write_text("\n".join(LINES) + "\n", encoding="utf-8")
    with engine.begin() as connection:
        connection.exec_driver_sql(f'DROP SCHEMA IF EXISTS "{SCHEMA}" CASCADE')
    engine.dispose()
    sys.stdout.buffer.write(("\n".join(LINES)).encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
