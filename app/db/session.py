"""SQLAlchemy 2 引擎与会话工厂；连接串只来自环境变量。"""
from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker


def build_engine(database_url: str | None = None) -> Engine:
    """按连接串创建引擎（PostgreSQL 16 + psycopg 3）。"""
    if not database_url:
        raise ValueError("DATABASE_URL 不能为空")
    return create_engine(database_url, future=True, pool_pre_ping=True)


def build_session_factory(engine: Engine) -> sessionmaker[Session]:
    """按引擎创建会话工厂。"""
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)
