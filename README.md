# 会员空间平台 · 小程序取消报名接口（工单 2217）

单接口：`POST /api/mini/signups/{id}/cancel` —— 会员本人取消自己的活动报名。
覆盖三件事：**取消时限**（confirmed 须在活动开始前 N 分钟之前）、**名额释放**（同事务发
`signup.cancelled` 事件，`released_seat=true` 供候补递补任务消费）、**电子票作废**
（`revoked_at` 置为当前时间，二维码立即失效）。

## 一、依赖与运行环境

| 项 | 要求 | 本次实测 |
| --- | --- | --- |
| Python | 3.11+ | 3.11.9 |
| 数据库 | PostgreSQL 16 | PostgreSQL 16.16（`show server_version`） |
| Web | FastAPI + Uvicorn | fastapi 0.165.1 / uvicorn 0.55.0 |
| ORM / 迁移 | SQLAlchemy 2 + Alembic | SQLAlchemy 2.1.9 / alembic 1.20.1 |
| 校验 | pydantic 2 | 2.14.4 |
| 驱动 | psycopg 3 | psycopg 3.3.9 |
| 测试 | pytest | pytest 9.2.0 |

业务表统一字段：`id`(UUID 字符串主键)、`org_id`、`site_id`、`created_at`、`created_by`、
`updated_at`、`deleted_at`（软删除）。金额类字段本单未涉及；配置与密钥只从环境变量读取，
仓库内不写任何连接串与口令；不引入向境外发送数据的第三方 SDK（依赖清单里只有 Web、ORM、
迁移、校验与 PG 驱动，全部为本机/自建服务）。

安装：

```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# Linux/macOS:        source .venv/bin/activate
pip install -r requirements.txt
```

## 二、环境变量

| 变量 | 必填 | 说明 |
| --- | --- | --- |
| `DATABASE_URL` | 是 | SQLAlchemy 连接串，PostgreSQL 16，形如 `postgresql+psycopg://<user>:<password>@<host>:<port>/<db>` |
| `DB_SCHEMA` | 否 | 业务 schema；设置后四张表与该 schema 的 `alembic_version` 都落在这里，便于测试库隔离 |
| `SIGNUP_CANCEL_DEADLINE_MINUTES` | 否 | confirmed 报名的取消时限（分钟），默认 `120`，取值 0..10080，非整数或越界启动即报错 |

未设置 `DATABASE_URL` 时应用直接抛配置错误，**不带静默默认库**，避免误连生产。

## 三、建库与启动

```bash
export DATABASE_URL="postgresql+psycopg://<user>:<password>@<host>:<port>/<db>"
# 可选：export DB_SCHEMA="clawhunt_2217"
python -m alembic upgrade head
```

预期输出末行形如 `Running upgrade  -> 0001_create_signup_cancel_tables`，退出码 0。

```bash
uvicorn app.main:create_app --factory --port 8000
```

预期输出包含 `Uvicorn running on` 与 `Application startup complete.`，端口为八千（本文不列
回环地址）。健康检查 `GET /healthz` 返回 `{"status":"ok"}`。

接口鉴权当前为**接口桩**：请求头 `X-Member-Id` 的值即会员标识。接真实 S2-IAM 后把
`app/api/deps.py` 的 `get_current_member` 换成校验会话令牌即可，业务层只依赖返回的
`member_id`，其余代码不动。

## 四、接口契约

请求：`POST /api/mini/signups/{signup_id}/cancel`，头 `X-Member-Id: <会员标识>`。

```json
{"reason": "schedule_conflict"}
{"reason": "other", "reason_text": "临时出差，无法到场"}
```

| 字段 | 取值 | 说明 |
| --- | --- | --- |
| `reason` | `schedule_conflict` / `no_longer_interested` / `other` | 必填，枚举外 422 |
| `reason_text` | ≤ 100 字符 | 仅 `reason=other` 时必填；非 other 携带则 422；入库前去首尾空白 |

成功（200）：

```json
{
  "signup_id": "signup-0001",
  "event_id": "event-0001",
  "status": "cancelled",
  "cancelled_at": "2026-12-10T07:59:00Z",
  "cancel_reason": "schedule_conflict",
  "cancel_reason_text": null,
  "ticket_revoked_at": "2026-12-10T07:59:00Z",
  "released_seat": true,
  "event_start_at": "2026-12-10T10:00:00Z",
  "cancel_deadline_at": "2026-12-10T08:00:00Z",
  "deadline_minutes": 120
}
```

失败响应统一为 `{"code": "...", "message": "...", "details"?: {...}}`：

| HTTP | `code` | 触发条件 |
| --- | --- | --- |
| 401 | `UNAUTHENTICATED` | 缺少 `X-Member-Id` |
| 404 | `NOT_FOUND` | 报名不存在、已软删除、或属于他人（三种情况响应体完全一致，不泄露存在性） |
| 409 | `CANCEL_TOO_LATE` | confirmed 且在「活动开始 - N 分钟」之后（含正好到点）取消 |
| 409 | `EVENT_STARTED` | waitlisted / pending_review 在活动开始后取消 |
| 409 | `ALREADY_CHECKED_IN` | 报名已签到 |
| 409 | `ALREADY_CANCELLED` | 报名已取消 |
| 409 | `SIGNUP_REJECTED` | 报名已被拒绝 |
| 422 | `INVALID_CANCEL_REASON` | reason 非枚举、other 缺文字、文字超 100 字符、非 other 带文字 |
| 422 | `INVALID_REQUEST` | 请求体多出字段（`extra="forbid"`） |

## 五、取消规则

1. **时限基准是活动开始时间**（`events.start_at`），不是报名时间或审核时间：
   `cancel_deadline = start_at - SIGNUP_CANCEL_DEADLINE_MINUTES`。
2. `confirmed`：`now < cancel_deadline` 才可取消；`now >= cancel_deadline` 一律
   `409 CANCEL_TOO_LATE`。因此默认 120 分钟时，活动开始前 121 分钟成功、119 分钟被拒，
   **正好 120 分钟也按「到点」拒绝**（有专门用例）。
3. `waitlisted` / `pending_review`：活动开始前随时可取消，不受 N 分钟限制；开始后
   `409 EVENT_STARTED`。
4. `checked_in` / `cancelled` / `rejected`：终态，分别返回
   `ALREADY_CHECKED_IN` / `ALREADY_CANCELLED` / `SIGNUP_REJECTED`，不做任何写入。
5. **单一事务**：报名行加锁（`SELECT ... FOR UPDATE`）→ 更新 `status/cancelled_at/
   cancel_reason/cancel_reason_text` → 原状态为 confirmed 时加锁作废电子票
   （`status=revoked`、`revoked_at=now`）→ 同一事务追加 `signup.cancelled` 事件 →
   一次 commit。任一步失败整体 rollback（有注入失败用例验证不留半成品）。
6. **事件**：所有成功取消都发 `signup.cancelled`，载荷含 `event_id`、`signup_id`、
   `released_seat`、`reason`、`occurred_at`；`released_seat` 仅在原状态为 confirmed 时为
   `true`（候补/待审核本来没占座位），候补递补任务按该字段决定是否补位。
7. **候补位次**按 `waitlist_seq` 在读取时实时计算（`app/domain/signup/waitlist.py`），
   取消不重排、不改写他人记录：前面的人取消后，后面人的位次自然前移。
8. **可再次报名**：`event_signups` 上建了部分唯一索引，只约束「有效状态」的
   `(event_id, member_id)`；取消后同一会员可再次报名，同时仍禁止重复的有效报名。

## 六、目录结构

```
app/
  api/mini/signup_cancel.py    路由：POST /api/mini/signups/{id}/cancel
  api/deps.py                  依赖装配：配置、会话、时钟、当前会员、取消服务
  schemas/signup_cancel.py     请求/响应模型
  services/signup_cancel_service.py  用例编排：校验 → 加锁 → 写状态 → 作废票 → 发事件 → 提交
  domain/signup/cancel_policy.py     取消时限与状态规则（纯函数，可单测）
  domain/signup/reasons.py     取消原因枚举与说明文字校验
  domain/signup/tickets.py     电子票可用性判定
  domain/signup/waitlist.py    候补位次实时计算
  domain/signup/errors.py      领域异常 → HTTP 码 + 业务 code
  repositories/                仓储：报名（行锁）、活动、电子票、领域事件
  models/                      ORM：events / event_signups / event_tickets / domain_events
  db/session.py                引擎与会话工厂
  config.py                    环境变量配置
  clock.py                     时钟抽象（真实时钟 / 测试冻结时钟）
  main.py                      应用装配与统一异常处理
migrations/                    Alembic 迁移（0001 建四张表与索引）
tests/                         pytest 用例与夹具
scripts/                       证据生成脚本
docs/checks/                   机器可读证据日志
```

## 七、测试

用例**只跑真实 PostgreSQL 16**，不提供 SQLite 回退：未设置 `TEST_DATABASE_URL` 时 pytest
直接以退出码 2 停止并提示。夹具在 `DB_SCHEMA` 指定的 schema 内建表，每个用例前 TRUNCATE，
会话结束删掉整个 schema，测试数据全部为虚构数据。

```bash
export TEST_DATABASE_URL="postgresql+psycopg://<user>:<password>@<host>:<port>/<db>"
export DB_SCHEMA="clawhunt_2217"
python -m pytest -v tests
```

本次实测：**49 passed，退出码 0，耗时 109.79 秒**（`docs/checks/unit.log`）。

一条命令跑用例并落证据日志（命令、Python 版本、用例总数、通过/失败数、退出码、每条用例名）：

```bash
python scripts/run_checks.py
```

## 八、逐条验收与证据

| AC | 判据 | 用例 | 证据 |
| --- | --- | --- | --- |
| AC1 时限 | 活动开始前 119 分钟取消 confirmed → 409 `CANCEL_TOO_LATE`；121 分钟 → 200 | `tests/test_cancel_deadline.py` 的 `test_confirmed_cancel_119_minutes_before_start_returns_409` / `test_confirmed_cancel_121_minutes_before_start_succeeds` | `docs/checks/unit.log`、`docs/checks/ac-states.log`、`docs/checks/api-transcript.log` |
| AC2 票与事件 | 取消 confirmed 后 `event_tickets.revoked_at` 非空，且落一条 `signup.cancelled`、`released_seat=true` | `tests/test_cancel_ticket_and_event.py` 的 `test_confirmed_cancel_revokes_ticket` / `test_confirmed_cancel_emits_released_seat_event` | 同上 |
| AC3 越权 | 用他人 `signup_id` 调用 → 404，响应体与「不存在」完全一致 | `tests/test_cancel_ownership.py` 的 `test_other_member_signup_returns_404` / `test_unknown_signup_returns_same_404_body` | 同上 |
| AC4 已签到 | 已签到报名取消 → 409 `ALREADY_CHECKED_IN`，记录与电子票均不变 | `tests/test_cancel_status_rules.py` 的 `test_checked_in_signup_cancel_returns_409` | 同上 |

三份证据由脚本现跑生成，数字都由命令算出而非手写：

```bash
python scripts/ac_evidence.py        # → docs/checks/ac-states.log / .json（25 条断言）
python scripts/api_transcript.py     # → docs/checks/api-transcript.log（7 组请求/响应）
python scripts/migration_report.py   # → docs/checks/migration.log（升级/降级/再升级）
```

- `ac-states.log` 固定字段 `AC | 状态项 | 期望值 | 实测值 | 证据文件`，本次 25 条断言、
  0 处不符（末行 `mismatches: 0`）。
- `api-transcript.log` 逐条列出冻结时间、请求行、`X-Member-Id`、请求体、状态码与响应体。
- `migration.log` 记录 `upgrade_exit_code: 0`、`downgrade_exit_code: 0`、
  `reupgrade_exit_code: 0`，以及每张表的列与索引（含部分唯一索引的实际定义）。

## 九、数据模型

| 表 | 作用 | 关键列 |
| --- | --- | --- |
| `events` | 活动 | `title`、`status`、`start_at`、`end_at`、`capacity`、`allow_waitlist` |
| `event_signups` | 报名 | `event_id`、`member_id`、`status`、`waitlist_seq`、`checked_in_at`、`cancelled_at`、`cancel_reason`、`cancel_reason_text` |
| `event_tickets` | 电子票 | `signup_id`（唯一）、`event_id`、`ticket_no`、`qr_token`、`status`、`issued_at`、`revoked_at` |
| `domain_events` | 领域事件（事务内 outbox） | `event_type`、`aggregate_type`、`aggregate_id`、`payload`(JSONB)、`occurred_at`、`published_at` |

报名状态：`confirmed` / `waitlisted` / `pending_review` / `checked_in` / `cancelled` / `rejected`。
部分唯一索引：`uq_event_signups_active_member (event_id, member_id) WHERE status IN
('confirmed','waitlisted','pending_review','checked_in') AND deleted_at IS NULL`。

## 十、对接点与已知边界

1. **身份**：`X-Member-Id` 是接口桩；真实 S2-IAM 会话校验未接，切换点在 `app/api/deps.py`
   的 `get_current_member`，业务代码不依赖鉴权实现。
2. **事件消费方**：本单只负责发 `signup.cancelled` 并落 `domain_events`（`published_at`
   留空表示待投递）。真正的候补递补任务与消息投递不在本单范围，属于下游消费者。
3. **电子票签发**：本单只负责作废，不创建电子票；`event_tickets` 的签发属于报名确认工单。
   已确认报名若无对应电子票，取消仍成功（`ticket_revoked_at` 为 `null`），不阻断取消。
4. **软删除**：报名/活动查询一律过滤 `deleted_at IS NULL`；已软删除报名按 404 处理。
5. **时间**：统一按 UTC aware 处理，库中 naive 时间按 UTC 解读；比较全部在应用层完成，
   不依赖数据库时区设置。
6. **并发**：取报名与取电子票都带 `FOR UPDATE`，同一报名并发取消只会有一个成功，另一个
   拿到 `ALREADY_CANCELLED`；未做重试与幂等键（重复提交按已取消返回 409）。
7. **未实现**：取消后的通知推送、取消次数风控、运营侧强制取消入口均不在本单范围。
8. 仓库只含本单代码，不含客户名称、真实个人信息与任何密钥；测试数据均为虚构
   （会员标识 `member-000x`、活动名带「（虚构）」）。
