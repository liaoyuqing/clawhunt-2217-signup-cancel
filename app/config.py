"""应用配置：连接串与开关只从环境变量读取，代码与仓库内不写任何口令。"""
from __future__ import annotations

import os
from dataclasses import dataclass

DEFAULT_CANCEL_DEADLINE_MINUTES = 120
MIN_CANCEL_DEADLINE_MINUTES = 0
MAX_CANCEL_DEADLINE_MINUTES = 10080


class ConfigError(ValueError):
    """环境变量取值不合法。"""


def _env(name: str, default: str = "") -> str:
    value = os.environ.get(name)
    return value.strip() if value else default


def parse_deadline_minutes(raw: str | None) -> int:
    """解析 SIGNUP_CANCEL_DEADLINE_MINUTES；未设置或空串时取默认 120 分钟。"""
    if raw is None or not raw.strip():
        return DEFAULT_CANCEL_DEADLINE_MINUTES
    try:
        value = int(raw.strip())
    except ValueError as exc:
        raise ConfigError(
            f"SIGNUP_CANCEL_DEADLINE_MINUTES 必须是整数，实际为 {raw!r}"
        ) from exc
    if value < MIN_CANCEL_DEADLINE_MINUTES or value > MAX_CANCEL_DEADLINE_MINUTES:
        raise ConfigError(
            "SIGNUP_CANCEL_DEADLINE_MINUTES 须在 "
            f"{MIN_CANCEL_DEADLINE_MINUTES}..{MAX_CANCEL_DEADLINE_MINUTES} 分钟之间，"
            f"实际为 {value}"
        )
    return value


@dataclass(frozen=True)
class Settings:
    """运行期配置快照。"""

    database_url: str
    db_schema: str | None
    cancel_deadline_minutes: int


def load_settings() -> Settings:
    """从环境变量装配配置；未设置的必填项直接报错，不带静默默认值。"""
    database_url = _env("DATABASE_URL")
    if not database_url:
        raise ConfigError("环境变量 DATABASE_URL 未设置")
    return Settings(
        database_url=database_url,
        db_schema=_env("DB_SCHEMA") or None,
        cancel_deadline_minutes=parse_deadline_minutes(
            os.environ.get("SIGNUP_CANCEL_DEADLINE_MINUTES")
        ),
    )
