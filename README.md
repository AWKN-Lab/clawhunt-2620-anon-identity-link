# ClawHunt #2620 · 匿名 ID 与认证后会员身份关联（最小可验证样品）

任务编码：**S3-TRK-008**。平台问题：会员空间平台 · 匿名 ID 与认证后会员身份关联。
本仓是该工单的最小可验证样品：关联表模型与迁移、关联写入逻辑、SDK 侧调用、测试。

## 一句话方案

SDK 首次启动生成 `anon_id`（UUID v4）并保存在本地；会员认证成功后 SDK
调用 `setUser`，服务端收到 `auth_success` 事件时在 `track_identity_link`
写一条关联；一个 `anon_id` 只能关联一个联系人，已关联的 `anon_id` 再出现
不同联系人时只记冲突、不覆盖原关联；原始事件永不改写，汇总层按关联归因。

## 表结构

| 表 | 用途 |
|---|---|
| `track_identity_link` | 关联表：`anon_id`、`contact_id`、`linked_at`、`source`（`auth_success` / `setUser`）+ 业务表通用字段 |
| `track_identity_conflict` | 冲突记录表：`existing_contact_id`、`attempted_contact_id`、`occurred_at`、`source` |
| `track_raw_event` | 原始事件表（最小字段）：`anon_id`、`contact_id`（可空）、`event_name`、`occurred_at`、`payload`（JSON） |

关键约束：

- `uq_link_anon_alive`：部分唯一索引 `(anon_id) WHERE deleted_at IS NULL`——
  一个 `anon_id` 同时只能有一条未删除关联；软删除后可重新关联。
- `ck_link_source_values` / `ck_conflict_source_values`：`source` 只能是
  `auth_success` / `setUser`。
- 认证后事件的 `contact_id` 由服务端按 token 在**插入时**一次填好；
  认证前事件的 `contact_id` 为 NULL，关联建立后也不回填。

## 验收标准逐条对照

1. auth_success 后生成关联记录（测试）——`tests/test_ac1_link.py` 5 项：
   `auth_success` 写关联行（含 `linked_at` 与 `source`）、重复同一联系人
   幂等（仍 1 行，`linked_at` 不变）、`handle_auth_success` 同时记一
   行原始事件、两个 `anon_id` 各自独立关联、SDK 端到端（见下）。
2. 冲突关联被记录且原关联不变（测试）——`tests/test_ac2_conflict.py` 4 项：
   不同联系人时写冲突行，原关联的联系人、`linked_at`、`updated_at` 一个
   字段都不改；第二次冲突再记一行，原关联仍不变；软删除旧关联后可重新
   关联，旧行仍在且联系人未被改写；冲突可按 `anon_id` 查出。
3. 原始事件表中的 contact_id 不被回填改写（测试）——
   `tests/test_ac3_no_backfill.py` 3 项：认证前事件关联后 `contact_id`
   仍为 NULL 且 `updated_at` 不变；汇总层只读归因（`resolve_contact_for_event`）
   不碰原始事件；认证后事件在插入时填好 `contact_id`，无 token 的事件仍
   为匿名，不借关联回填。

另有 `tests/test_ac1_alembic.py` 3 项：upgrade head、check 零漂移、
downgrade -1 删三张表、往返后仍零漂移。

## SDK 侧调用

- Python 模拟：`sdk/anon_sdk.py`（`AnonSdk`：首次启动生成 `anon_id` 并
  存本地 JSON、认证后 `set_user` 产出 `auth_success` 事件、之后 `track`
  只带 `anon_id` + token，不自带 `contact_id`）。
- 小程序端等价 TypeScript 调用：`sdk/setUser.example.ts`（仅作说明，不执行）。
- 服务端入口：`src/identity_link.py`（`handle_auth_success` /
  `link_on_auth_success` / `ingest_event` / `resolve_contact_for_event`）。

## 运行与测试

```bash
bash setup.sh   # Alembic 验证 + pytest + MANIFEST 核验，全部通过才报 SELFTEST: PASS
```

实测（Python 3.12.3，SQLAlchemy 2.1.9，Alembic 1.20.1，pytest 9.2.0，临时 SQLite）：

- pytest：**15 passed in 95.01s**（AC1 迁移 3 项、AC1 关联 5 项、AC2 冲突 4 项、AC3 不回填 3 项）
- Alembic 验证：**ALEMBIC VERIFY: PASS**（upgrade head 成功、alembic check 两次均报
  `No new upgrade operations detected.`、downgrade -1 成功、二次 upgrade head 成功）
- 变异自证：**MUTATION CHECK: PASS**（见 `evidence/mutation-check-20261127.log`）
- `bash setup.sh`：**SELFTEST: PASS**

## 依赖与对接点

- 依赖 S3-MINI（会员小程序 v1）、S2-CRM（CRM 核心对象）：本样品先用接口桩 / mock——
  token 到联系人的解析由调用方传入 `token_to_contact`（见 `ingest_event`），
  生产对接时换成真实 token 校验；`contact_id` 的来源以 CRM 为准。
- 汇总层（S3-TRK-009）按关联把认证前的匿名事件归到联系人名下：用只读的
  `resolve_contact_for_event`，不回填原始事件。
- 生产为 PostgreSQL 16：`Uuid` 映射为原生 UUID 类型；部分唯一索引
  `uq_link_anon_alive` 的 WHERE 条件在两种库上相同；本迁移只新增三张表，
  不改动现有表。

## 范围限制

- 样品只覆盖本单范围（三张表 + 一条迁移 + 三条验收标准），不含业务接口、
  前端与小程序；验证在临时 SQLite 上跑，未在 PostgreSQL 16 上跑过；
  PostgreSQL 实测、真实库迁移、CI 接入须中标后另行授权与对接。
- 小程序 SDK 本体（微信原生 + TypeScript）不在本仓，仓内只有 Python 模拟
  与 TypeScript 调用示例；小程序端联调须中标后按 S3-MINI 对接。
- 只用虚构测试数据，交付物不出现客户名称。
