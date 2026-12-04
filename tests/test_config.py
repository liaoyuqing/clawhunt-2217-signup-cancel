"""配置口径：SIGNUP_CANCEL_DEADLINE_MINUTES 的默认值与非法值。"""
from __future__ import annotations

import pytest

from app.config import (
    DEFAULT_CANCEL_DEADLINE_MINUTES,
    ConfigError,
    parse_deadline_minutes,
)


def test_default_deadline_is_120_minutes_when_env_missing():
    assert DEFAULT_CANCEL_DEADLINE_MINUTES == 120
    assert parse_deadline_minutes(None) == 120
    assert parse_deadline_minutes("") == 120
    assert parse_deadline_minutes("   ") == 120


def test_deadline_reads_integer_from_env_style_value():
    assert parse_deadline_minutes("45") == 45
    assert parse_deadline_minutes(" 240 ") == 240
    assert parse_deadline_minutes("0") == 0


def test_deadline_rejects_non_integer():
    with pytest.raises(ConfigError):
        parse_deadline_minutes("two hours")


def test_deadline_rejects_out_of_range():
    with pytest.raises(ConfigError):
        parse_deadline_minutes("-5")
    with pytest.raises(ConfigError):
        parse_deadline_minutes("20000")
