# 验收证据（#2620 · S3-TRK-008）

任务编码：S3-TRK-008。平台验收标准逐字：

1. auth_success 后生成关联记录（测试）
2. 冲突关联被记录且原关联不变（测试）
3. 原始事件表中的 contact_id 不被回填改写（测试）

环境：Python 3.12.3，SQLAlchemy 2.1.9，Alembic 1.20.1，pytest 9.2.0，
临时 SQLite（未连真实库，未对真实数据库执行任何操作）。

## pytest：15 passed in 95.01s

- `tests/test_ac1_alembic.py`：3 项（upgrade head + check 零漂移、
  downgrade -1 删三张表、往返后仍零漂移）
- `tests/test_ac1_link.py`：5 项（`auth_success` 写关联行、重复同一
  联系人幂等、`handle_auth_success` 同记原始事件、两个 `anon_id` 各自
  独立关联、SDK 端到端）
- `tests/test_ac2_conflict.py`：4 项（冲突行 + 原关联全字段不变、
  第二次冲突再记一行、软删除后可重新关联、冲突可按 `anon_id` 查出）
- `tests/test_ac3_no_backfill.py`：3 项（认证前事件关联后仍 NULL 且
  `updated_at` 不变、汇总层只读归因不碰原始事件、认证后事件插入时
  填好 `contact_id` 且无 token 事件仍匿名）

原始日志：`evidence/pytest-20261127.log`。

## Alembic 验证：ALEMBIC VERIFY: PASS

upgrade head 成功、alembic check 两次均报
`No new upgrade operations detected.`、downgrade -1 成功、二次 upgrade
head 成功。原始日志：`evidence/alembic-20261127.log`。

## 变异自证：MUTATION CHECK: PASS

变异：把 `src/identity_link.py` 的冲突分支改成“不同联系人时直接覆盖
原关联、不写冲突行”，在复制仓里跑 `tests/test_ac2_conflict.py`。

- A 相（原逻辑全量 pytest）：15 passed in 81.99s，exit 0
- B 相（变异逻辑跑 `test_ac2_conflict.py`）：3 failed, 1 passed in 26.12s，
  exit 1——变红的三条正是“冲突被记录且原关联不变”的目标断言；
  唯一通过的是软删除后重新关联那条（变异分支未命中）
- C 相（恢复原逻辑全量 pytest）：15 passed in 101.00s，exit 0
- 逻辑文件 SHA256 变异前后一致
  `08e786d5868c711481d70f672f1c9098e34d3f09e382511f9e8cb0324997addf`；
  迁移文件 SHA256 变异前后一致
  `b3f1cdca3b4f3ef54521c3684530c6b28d7acf9cf9f53274f40798ab199eaaad`

原始日志：`evidence/mutation-check-20261127.log`。

## 一键复跑：SELFTEST: PASS

`bash setup.sh`：Alembic 验证 + pytest + MANIFEST 核验三步全过。
原始日志：`evidence/selftest-setup-sh-20261127.log`。

## 未执行（诚实记录）

- 未在 PostgreSQL 16 上跑过；生产迁移、真实库操作须中标后另行授权与对接。
- 小程序 SDK 本体未联调；仓内只有 Python 模拟与 TypeScript 调用示例。
- token 到联系人的解析在样品里是调用方传入的 `token_to_contact` 桩；
  生产须换成真实 token 校验（S2-CRM 对接）。
