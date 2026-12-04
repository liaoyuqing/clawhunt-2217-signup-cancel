"""时钟抽象：业务时间一律从注入的时钟读取，便于时间冻结测试。"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Protocol


class Clock(Protocol):
    """业务时钟协议。"""

    def now(self) -> datetime:
        """返回当前时间（UTC aware）。"""


class SystemClock:
    """真实时钟：统一返回 UTC 的 aware 时间。"""

    def now(self) -> datetime:
        return datetime.now(timezone.utc)


def ensure_utc(value: datetime) -> datetime:
    """把库中可能出现的 naive 时间按 UTC 解读，并统一成 UTC。"""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def minutes_before(moment: datetime, minutes: int) -> datetime:
    """某个时刻之前若干分钟。"""
    return ensure_utc(moment) - timedelta(minutes=minutes)
