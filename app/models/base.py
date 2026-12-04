"""ORM 基类：统一主键、租户、站点、审计字段与软删除。"""
from __future__ import annotations

import os
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# 可选 PostgreSQL schema 隔离：环境变量 DB_SCHEMA 非空时所有业务表落在该 schema 下，
# 避免测试库与其它工单的表互相干扰；未设置时使用数据库默认 schema。
DB_SCHEMA: str | None = os.environ.get("DB_SCHEMA") or None


def table_args() -> dict[str, Any]:
    """业务表的统一 table_args（按需附带 schema）。"""
    return {"schema": DB_SCHEMA} if DB_SCHEMA else {}


def table_args_with(*extra: Any) -> tuple[Any, ...]:
    """tuple 形式的 __table_args__：附加索引/约束 + 可选 schema 字典。"""
    return (*extra, table_args())


class Base(DeclarativeBase):
    """所有业务表的声明式基类。"""


def new_uuid() -> str:
    """业务表主键统一使用 UUID 字符串。"""
    return str(uuid.uuid4())


class RecordMixin:
    """业务表统一字段：id / org_id / site_id / 审计时间 / 软删除。"""

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    site_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    created_by: Mapped[str] = mapped_column(String(64), nullable=False, default="system")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
