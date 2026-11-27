"""模型：#2620 匿名 ID 与认证后会员身份关联。

任务编码：S3-TRK-008。平台验收标准逐字见各测试文件头。

表：
- ``track_identity_link``：关联表。anon_id（UUID v4，SDK 首次启动生成）、
  contact_id（认证后会员联系人）、linked_at（关联时间）、source
  （关联来源：auth_success / setUser）；业务表通用字段 id（UUID）、
  org_id、site_id、created_at、created_by、updated_at、deleted_at（软删除）。
- ``track_identity_conflict``：冲突记录表。已关联的 anon_id 再出现不同
  联系人时写入一条，不覆盖原关联：existing_contact_id（原联系人）、
  attempted_contact_id（这次试图关联的联系人）、occurred_at、source。
- ``track_raw_event``：原始事件表（最小字段，仅供 AC3 验证“不回填改写”）。
  anon_id、contact_id（可空；认证前事件为 NULL，认证后事件由服务端
  按 token 在插入时填写）、event_name、occurred_at、payload（JSON）。

约束（与 migrations/versions/0001_create_track_identity_link.py 的 DDL
逐字一致，``alembic check`` 用这份 metadata 做零漂移比对）：
- ``uq_link_anon_alive``：部分唯一索引 ``(anon_id) WHERE deleted_at
  IS NULL`` —— 一个 anon_id 同时只能有一条未删除关联；软删除后可
  重新关联。
- ``ck_link_source_values``：source 只能是 auth_success / setUser。
- ``ck_conflict_source_values``：source 同上。

测试数据全部虚构，不出现任何真实客户名称与真实个人信息。
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import sqlalchemy as sa
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Index,
    JSON,
    MetaData,
    String,
    Uuid,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

#: 关联来源（任务描述逐字：收到 auth_success 事件时写入关联；
#: 会员认证成功后 SDK 调用 setUser）。
LINK_SOURCES = ("auth_success", "setUser")


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def _now() -> datetime:
    return datetime.now(timezone.utc)


class TrackIdentityLink(Base):
    """关联表：一个 anon_id 只能关联一个联系人。"""

    __tablename__ = "track_identity_link"
    __table_args__ = (
        Index(
            "uq_link_anon_alive",
            "anon_id",
            unique=True,
            sqlite_where=text("deleted_at IS NULL"),
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("ix_link_org_contact", "org_id", "contact_id"),
        Index("ix_link_org_anon", "org_id", "anon_id"),
        CheckConstraint(
            "source IN ('auth_success', 'setUser')",
            name="ck_link_source_values",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    site_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    anon_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    contact_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    linked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )
    created_by: Mapped[str] = mapped_column(String(64), nullable=False, default="system")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now, onupdate=_now
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )


class TrackIdentityConflict(Base):
    """冲突记录表：原关联不变，只记一条冲突。"""

    __tablename__ = "track_identity_conflict"
    __table_args__ = (
        Index("ix_conflict_org_anon_time", "org_id", "anon_id", "occurred_at"),
        CheckConstraint(
            "source IN ('auth_success', 'setUser')",
            name="ck_conflict_source_values",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    site_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    anon_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    existing_contact_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    attempted_contact_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )
    created_by: Mapped[str] = mapped_column(String(64), nullable=False, default="system")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now, onupdate=_now
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )


class TrackRawEvent(Base):
    """原始事件表（最小字段）：只插入、不改写，供 AC3 验证。"""

    __tablename__ = "track_raw_event"
    __table_args__ = (
        Index("ix_event_org_anon_time", "org_id", "anon_id", "occurred_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    site_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    anon_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    contact_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    event_name: Mapped[str] = mapped_column(String(64), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )
    payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )
    created_by: Mapped[str] = mapped_column(String(64), nullable=False, default="system")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now, onupdate=_now
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )
