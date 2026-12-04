"""FastAPI 依赖装配。"""
from __future__ import annotations

from collections.abc import Iterator

from fastapi import Depends, Header, Request
from sqlalchemy.orm import Session

from app.clock import Clock
from app.config import Settings
from app.services.signup_cancel_service import SignupCancelService


def get_settings(request: Request) -> Settings:
    """取应用启动时装配的配置。"""
    return request.app.state.settings


def get_db_session(request: Request) -> Iterator[Session]:
    """每请求一个数据库会话；连接串来自环境变量。"""
    factory = request.app.state.session_factory
    session: Session = factory()
    try:
        yield session
    finally:
        session.close()


def get_clock(request: Request) -> Clock:
    """取业务时钟（测试可替换为冻结时钟）。"""
    return request.app.state.clock


def get_current_member(
    x_member_id: str | None = Header(default=None, alias="X-Member-Id"),
) -> str | None:
    """解析当前会员身份。

    桩实现：X-Member-Id 头即会员标识；接真实 S2-IAM 后改为校验会话令牌，
    业务层只依赖返回的 member_id，接线点见 README。
    """
    value = (x_member_id or "").strip()
    return value or None


def get_cancel_service(
    session: Session = Depends(get_db_session),
    clock: Clock = Depends(get_clock),
    settings: Settings = Depends(get_settings),
) -> SignupCancelService:
    """装配取消报名服务。"""
    return SignupCancelService(
        session=session,
        clock=clock,
        deadline_minutes=settings.cancel_deadline_minutes,
    )
