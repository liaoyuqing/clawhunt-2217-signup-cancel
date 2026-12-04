"""pytest 夹具：真实 PostgreSQL 16 + 可冻结时钟。

本工程不使用 SQLite：TEST_DATABASE_URL 未设置时直接退出并提示。
每个测试会话在 DB_SCHEMA 指定的 schema 内建表，结束时整 schema 删除。
"""
from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import timedelta

import pytest

# DB_SCHEMA 必须在导入 app.models.base 之前设定，模型据此限定 schema。
os.environ.setdefault("DB_SCHEMA", "clawhunt_2217")

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session, sessionmaker  # noqa: E402

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models.base import Base, DB_SCHEMA  # noqa: E402
from tests.support import (  # noqa: E402
    EVENT_START,
    MEMBER_A,
    FixedClock,
    seed,
)

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "").strip()
TRUNCATE_TABLES = ("domain_events", "event_tickets", "event_signups", "events")


def _qualified(table: str) -> str:
    """按 schema 限定表名。"""
    if DB_SCHEMA:
        return f'"{DB_SCHEMA}"."{table}"'
    return f'"{table}"'


@pytest.fixture(scope="session")
def engine():
    """会话级引擎：建 schema、建表；结束时删 schema。"""
    if not TEST_DATABASE_URL:
        pytest.exit(
            "TEST_DATABASE_URL 未设置：本工程用例只在真实 PostgreSQL 16 上运行，"
            "不提供 SQLite 回退。",
            returncode=2,
        )
    engine = create_engine(TEST_DATABASE_URL, future=True, pool_pre_ping=True)
    with engine.begin() as connection:
        connection.exec_driver_sql(f'CREATE SCHEMA IF NOT EXISTS "{DB_SCHEMA}"')
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield engine
    Base.metadata.drop_all(engine)
    with engine.begin() as connection:
        connection.exec_driver_sql(f'DROP SCHEMA IF EXISTS "{DB_SCHEMA}" CASCADE')
    engine.dispose()


@pytest.fixture()
def session_factory(engine) -> sessionmaker[Session]:
    """每个用例前清空四张业务表。"""
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "TRUNCATE TABLE "
            + ", ".join(_qualified(table) for table in TRUNCATE_TABLES)
            + " RESTART IDENTITY CASCADE"
        )
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


@pytest.fixture()
def db(session_factory) -> Iterator[Session]:
    """灌入虚构数据后返回会话。"""
    session = session_factory()
    seed(session)
    yield session
    session.close()


@pytest.fixture()
def clock() -> FixedClock:
    """默认冻结在活动开始前 121 分钟（可取消窗口内）。"""
    return FixedClock(EVENT_START - timedelta(minutes=121))


@pytest.fixture()
def client_factory(session_factory, clock):
    """按不同取消时限构造 TestClient，用于验证环境变量口径。"""
    created: list[tuple[object, TestClient]] = []

    def _build(deadline_minutes: int = 120, clock_override: FixedClock | None = None) -> TestClient:
        settings = Settings(
            database_url=TEST_DATABASE_URL,
            db_schema=DB_SCHEMA,
            cancel_deadline_minutes=deadline_minutes,
        )
        application = create_app(settings)
        application.state.session_factory = session_factory
        application.state.clock = clock_override or clock
        test_client = TestClient(application, raise_server_exceptions=False)
        test_client.__enter__()
        created.append((application, test_client))
        return test_client

    yield _build
    for application, test_client in created:
        test_client.__exit__(None, None, None)
        application.state.engine.dispose()


@pytest.fixture()
def client(db, client_factory) -> TestClient:
    """默认 120 分钟时限的应用客户端。"""
    return client_factory(120)


@pytest.fixture()
def auth_a() -> dict[str, str]:
    """会员甲的请求头。"""
    return {"X-Member-Id": MEMBER_A}


def auth(member_id: str) -> dict[str, str]:
    """按会员构造请求头。"""
    return {"X-Member-Id": member_id}
