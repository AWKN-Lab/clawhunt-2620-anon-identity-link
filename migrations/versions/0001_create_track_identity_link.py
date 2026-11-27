"""create track_identity_link + track_identity_conflict + track_raw_event

Revision ID: 0001
Revises:
Create Date: 2026-11-27

任务编码：S3-TRK-008。对应平台验收标准（#2620，逐字）：
1. auth_success 后生成关联记录（测试）
2. 冲突关联被记录且原关联不变（测试）
3. 原始事件表中的 contact_id 不被回填改写（测试）

DDL 与 src/models.py 的定义逐字一致，alembic check 用模型 metadata
做真比对。部分唯一索引在 SQLite 与 PostgreSQL 用同一 WHERE 条件。
"""

from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "track_identity_link",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("anon_id", sa.Uuid(), nullable=False),
        sa.Column("contact_id", sa.Uuid(), nullable=False),
        sa.Column("linked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "source IN ('auth_success', 'setUser')", name="ck_link_source_values"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    # AC1/AC2：一个 anon_id 同时只能有一条未删除关联；软删除后可重新关联。
    op.create_index(
        "uq_link_anon_alive",
        "track_identity_link",
        ["anon_id"],
        unique=True,
        sqlite_where=sa.text("deleted_at IS NULL"),
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "ix_link_org_contact", "track_identity_link", ["org_id", "contact_id"]
    )
    op.create_index(
        "ix_link_org_anon", "track_identity_link", ["org_id", "anon_id"]
    )
    op.create_table(
        "track_identity_conflict",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("anon_id", sa.Uuid(), nullable=False),
        sa.Column("existing_contact_id", sa.Uuid(), nullable=False),
        sa.Column("attempted_contact_id", sa.Uuid(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "source IN ('auth_success', 'setUser')",
            name="ck_conflict_source_values",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_conflict_org_anon_time",
        "track_identity_conflict",
        ["org_id", "anon_id", "occurred_at"],
    )
    op.create_table(
        "track_raw_event",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("anon_id", sa.Uuid(), nullable=False),
        sa.Column("contact_id", sa.Uuid(), nullable=True),
        sa.Column("event_name", sa.String(length=64), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_event_org_anon_time",
        "track_raw_event",
        ["org_id", "anon_id", "occurred_at"],
    )


def downgrade() -> None:
    op.drop_table("track_raw_event")
    op.drop_table("track_identity_conflict")
    op.drop_table("track_identity_link")
