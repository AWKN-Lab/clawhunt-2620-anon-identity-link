# 迁移说明

- 迁移 `0001`：建三张表——`track_identity_link`（关联表）、
  `track_identity_conflict`（冲突记录表）、`track_raw_event`（原始事件表，
  最小字段，仅供 AC3 验证“不回填改写”）。
- `alembic upgrade head` / `downgrade -1` 均在临时 SQLite 上验证通过，
  见 `scripts/verify_alembic.py` 与 `evidence/alembic-20261127.log`。
- DDL 与 `src/models.py` 逐字一致，`alembic check` 零漂移。
- 生产为 PostgreSQL 16：`Uuid` 映射为原生 UUID 类型；部分唯一索引
  `uq_link_anon_alive` 的 WHERE 条件在两种库上相同；不改动现有表，
  只新增三张表。
