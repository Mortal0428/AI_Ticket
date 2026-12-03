# 2026-12-03_17-36-00_AI_TICKET_SYSTEM_ARCHITECTURE_AND_MVP.md - AI Ticket 智能工单系统实施计划与进度台账

> 本文件承载 **Harness 组件③（持久化记忆与结构化进度台账）** 与 **组件⑥（熵管理归档基线）**。严格遵循 `GEMINI.md` 增强型 RIPER-5 协议。

---

## 1. 计划归档与变更范围

- **计划文档路径**：`plans/2026-12-03_17-36-00_AI_TICKET_SYSTEM_ARCHITECTURE_AND_MVP.md`
- **记录时间戳**：`2026-12-03 17:36:00`
- **工程治理与容器编排（根目录 / `docs/` / `plans/`）**：
  - `GEMINI.md`、`AGENTS.md`、`SKILL.md`、`HARNESS_PITFALLS_AND_LESSONS.md`
  - `docs/requirements.md`、`docs/db_schema.md`、`docs/api_spec.md`
  - `plans/archive/README.md`
  - `docker-compose.yml`、`.env.example`、`.gitignore`、`README.md`
- **后端目标文件（`backend/`）**：
  - `backend/Dockerfile`、`backend/requirements.txt`
  - `backend/app/config.py`、`backend/app/database.py`、`backend/app/models.py`、`backend/app/schemas.py`
  - `backend/app/services/seed_service.py`、`backend/app/services/order_tools.py`、`backend/app/services/ai_service.py`、`backend/app/services/notify_service.py`、`backend/app/services/ticket_service.py`
  - `backend/app/routers/public_tickets.py`、`backend/app/routers/admin_tickets.py`、`backend/app/main.py`
  - `backend/mock_feishu/Dockerfile`、`backend/mock_feishu/requirements.txt`、`backend/mock_feishu/main.py`
- **前端目标文件（`frontend/`）**：
  - `frontend/Dockerfile`、`frontend/nginx.conf`、`frontend/package.json`、`frontend/vite.config.ts`、`frontend/tsconfig.json`、`frontend/index.html`
  - `frontend/src/styles/tokens.css`、`frontend/src/components/SvgIcon.vue`、`frontend/src/components/ToastHost.vue`、`frontend/src/api/client.ts`
  - `frontend/src/views/CustomerPortal.vue`、`frontend/src/views/AdminWorkspace.vue`
  - `frontend/src/router/index.ts`、`frontend/src/App.vue`、`frontend/src/main.ts`
- **测试与护栏文件（`tests/`）**：
  - `tests/harness/config/harness.config.js`、`tests/harness/core/guardrails.js`、`tests/harness/core/runner.js`、`tests/harness/package.json`
  - `tests/backend/conftest.py`、`tests/backend/test_ticket_system.py`
  - `tests/e2e/ego_adversarial.mjs`、`tests/e2e/playwright_fallback.js`
  - `tests/screenshots/`

---

## 2. 核心评估指标

1. **可行性与把握度评估**：`95%`。小米 MiMo `mimo-v2.6-flash` / `mimo-v2.6-pro` 与本机 Ollama 均已实测连通，端口空闲，`ego-browser 0.6.3.17` 就绪。针对大模型抖动、30 秒通知超时、SQLite 并发与本地 Hyper-V 状态分别设定硬对策。
2. **三方体验与零破坏性**：UX 遵循 `emil-design-eng` 动效曲线与亮/暗双主题语义令牌、零 Emoji 纯内联 `<svg>`；DX 保持物理隔离与 100% 中文四要素注释及 ORM 中文 `comment`；AX 通过 Harness 静态门禁将 5 条红线转化为自动化断言。
3. **验证矩阵**：Harness 静态扫描 + `pytest`（>=8 项核心与对抗用例）+ 实机联调场景 1-5 + `ego-browser`（`page.cdp()`）对抗审查与截图归档。

---

## 3. 原子实施清单 (Atomic Action Checklist)

- [x] 1. [计划与治理底座] 落盘计划书与 `plans/archive/README.md`，初始化 `GEMINI.md`、`AGENTS.md`、`SKILL.md`、`HARNESS_PITFALLS_AND_LESSONS.md`、`docs/` 三份契约、`.gitignore`、`.env.example` 与 `tests/harness/` 静态门禁
- [x] 2. [后端 - Mock 服务] 在 `backend/mock_feishu/` 实现独立飞书 Mock 服务（`POST /webhook`、`GET /messages`、`POST /mode` 支持 `ok/fail/timeout` 30 秒先存后返，及 `Dockerfile`）
- [x] 3. [后端 - 存储与业务底座] 实现 `config.py`、`database.py`、`models.py`、`schemas.py` 与 `seed_service.py`
- [x] 4. [后端 - AI 与只读工具层] 实现 `order_tools.py` 与 `ai_service.py`
- [x] 5. [后端 - 通知与工单状态机] 实现 `notify_service.py` 与 `ticket_service.py`
- [x] 6. [后端 - 路由与容器镜像] 实现 `public_tickets.py`、`admin_tickets.py`、`main.py` 及 `backend/Dockerfile`、`backend/requirements.txt`
- [x] 7. [前端 - 工程骨架与设计令牌] 初始化 Vue 3 + TypeScript + Vite 工程，实现 `tokens.css`、`SvgIcon.vue`、`ToastHost.vue` 与 `api/client.ts`
- [x] 8. [前端 - 用户端与管理端视图] 实现 `CustomerPortal.vue`、`AdminWorkspace.vue`、`nginx.conf` 与 `frontend/Dockerfile`
- [x] 9. [容器编排与说明文档] 编写 `docker-compose.yml`、本地安全 `.env` 与完整 `README.md`
- [x] 10. [后端自动化测试] 编写并运行 `8` 项 `pytest` 自动化测试，100% 通过
- [x] 11. [Harness 静态门禁] 运行 `tests/harness` 静态扫描，0 违规
- [x] 12. [全栈与持久化验收] 完成本地三服务全链路与小米 `mimo-v2.6-flash` 场景 1-5 实机联调及 SQLite 重启持久化验证（注：Docker Compose 容器编排待宿主机重启开启 Hyper-V 后复验）
- [x] 13. [ego-browser CDP 对抗审查与截图] 运行 `ego_adversarial.mjs` 与 `playwright_fallback.js`，校验 0 Console/Page Error 并归档 6 张实机截图至 `tests/screenshots/`
- [x] 14. [收尾与台账更新] 回填 `README.md` 实测结果并更新本计划书执行台账（完成时间：2026-12-03 17:58）
