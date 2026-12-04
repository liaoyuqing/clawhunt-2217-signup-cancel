"""建表：events / event_signups / event_tickets / domain_events。

Revision ID: 0001_create_signup_cancel_tables
Revises:
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_create_signup_cancel_tables"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """建四张业务表与索引。"""
    op.create_table(
        "events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("site_id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(),
                  nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(),
                  nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("capacity", sa.Integer(), nullable=False),
        sa.Column("allow_waitlist", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_events_org_id", "events", ["org_id"])
    op.create_index("ix_events_site_id", "events", ["site_id"])
    op.create_table(
        "event_signups",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("site_id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(),
                  nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(),
                  nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("event_id", sa.String(length=36), nullable=False),
        sa.Column("member_id", sa.String(length=36), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("waitlist_seq", sa.Integer(), nullable=True),
        sa.Column("checked_in_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancel_reason", sa.String(length=32), nullable=True),
        sa.Column("cancel_reason_text", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_event_signups_org_id", "event_signups", ["org_id"])
    op.create_index("ix_event_signups_site_id", "event_signups", ["site_id"])
    op.create_index("ix_event_signups_event_id", "event_signups", ["event_id"])
    op.create_index("ix_event_signups_member_id", "event_signups", ["member_id"])
    # 有效报名唯一：取消/拒绝后同一会员可再次报名。
    op.create_index(
        "uq_event_signups_active_member",
        "event_signups",
        ["event_id", "member_id"],
        unique=True,
        postgresql_where=sa.text(
            "status IN ('confirmed', 'waitlisted', 'pending_review', 'checked_in') "
            "AND deleted_at IS NULL"
        ),
    )
    op.create_table(
        "event_tickets",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("site_id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(),
                  nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(),
                  nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("signup_id", sa.String(length=36), nullable=False),
        sa.Column("event_id", sa.String(length=36), nullable=False),
        sa.Column("ticket_no", sa.String(length=64), nullable=False),
        sa.Column("qr_token", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("signup_id", name="uq_event_tickets_signup_id"),
    )
    op.create_index("ix_event_tickets_org_id", "event_tickets", ["org_id"])
    op.create_index("ix_event_tickets_site_id", "event_tickets", ["site_id"])
    op.create_index("ix_event_tickets_signup_id", "event_tickets", ["signup_id"])
    op.create_index("ix_event_tickets_event_id", "event_tickets", ["event_id"])
    op.create_table(
        "domain_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("site_id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(),
                  nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(),
                  nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("aggregate_type", sa.String(length=64), nullable=False),
        sa.Column("aggregate_id", sa.String(length=36), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_domain_events_org_id", "domain_events", ["org_id"])
    op.create_index("ix_domain_events_site_id", "domain_events", ["site_id"])
    op.create_index("ix_domain_events_event_type", "domain_events", ["event_type"])
    op.create_index("ix_domain_events_aggregate_id", "domain_events", ["aggregate_id"])


def downgrade() -> None:
    """回滚。"""
    op.drop_index("ix_domain_events_aggregate_id", table_name="domain_events")
    op.drop_index("ix_domain_events_event_type", table_name="domain_events")
    op.drop_index("ix_domain_events_site_id", table_name="domain_events")
    op.drop_index("ix_domain_events_org_id", table_name="domain_events")
    op.drop_table("domain_events")
    op.drop_index("ix_event_tickets_event_id", table_name="event_tickets")
    op.drop_index("ix_event_tickets_signup_id", table_name="event_tickets")
    op.drop_index("ix_event_tickets_site_id", table_name="event_tickets")
    op.drop_index("ix_event_tickets_org_id", table_name="event_tickets")
    op.drop_table("event_tickets")
    op.drop_index("uq_event_signups_active_member", table_name="event_signups")
    op.drop_index("ix_event_signups_member_id", table_name="event_signups")
    op.drop_index("ix_event_signups_event_id", table_name="event_signups")
    op.drop_index("ix_event_signups_site_id", table_name="event_signups")
    op.drop_index("ix_event_signups_org_id", table_name="event_signups")
    op.drop_table("event_signups")
    op.drop_index("ix_events_site_id", table_name="events")
    op.drop_index("ix_events_org_id", table_name="events")
    op.drop_table("events")
