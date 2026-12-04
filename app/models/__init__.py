"""ORM 模型包：导入即注册全部业务表。"""
from app.models import domain_event, event, signup, ticket  # noqa: F401

__all__ = ["domain_event", "event", "signup", "ticket"]
