"""FastAPI 应用装配。

用工厂方式启动：uvicorn app.main:create_app --factory --port 8000。
所有连接串与开关只从环境变量读取；未配置时启动即报错，不带静默默认库。
"""
from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.mini.signup_cancel import router as signup_cancel_router
from app.clock import SystemClock
from app.config import Settings, load_settings
from app.db.session import build_engine, build_session_factory
from app.domain.signup.errors import SignupError


def create_app(settings: Settings | None = None) -> FastAPI:
    """创建应用实例。"""
    settings = settings or load_settings()
    engine = build_engine(settings.database_url)
    app = FastAPI(
        title="会员空间平台 · 会员小程序接口",
        version="1.0.0",
        description="工单 2217：取消报名（取消时限 / 名额释放 / 电子票作废）",
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = build_session_factory(engine)
    app.state.clock = SystemClock()
    app.include_router(signup_cancel_router)

    @app.exception_handler(SignupError)
    async def _handle_signup_error(request: Request, exc: SignupError) -> JSONResponse:
        """领域异常 → 统一 code / message / details 响应体。"""
        body: dict = {"code": exc.code, "message": exc.message}
        if exc.details:
            body["details"] = exc.details
        return JSONResponse(status_code=exc.http_status, content=body)

    @app.exception_handler(RequestValidationError)
    async def _handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        """请求体校验失败：原因字段与其它字段给不同业务码。"""
        errors = exc.errors()
        reason_related = any(
            "reason" in str(part) for error in errors for part in error.get("loc", ())
        )
        return JSONResponse(
            status_code=422,
            content={
                "code": "INVALID_CANCEL_REASON" if reason_related else "INVALID_REQUEST",
                "message": "请求体不合法",
                "details": jsonable_encoder(errors),
            },
        )

    @app.get("/healthz", include_in_schema=False)
    async def _healthz() -> dict[str, str]:
        """健康检查。"""
        return {"status": "ok"}

    return app
