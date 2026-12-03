# 2026-12-03_18-48-00_UX_APPLE_HIG_PROGRESS_AND_MOCK_UI.md - Apple HIG 体验升级、持久化缓存、实时进度条、Mock 9000 UI 与一键启动脚本

> 本文件承载 **Harness 组件③（持久化记忆与结构化进度台账）**。严格遵循 `GEMINI.md` 增强型 RIPER-5 协议。

---

## 1. 计划归档与变更范围

- **计划文档路径**：`plans/2026-12-03_18-48-00_UX_APPLE_HIG_PROGRESS_AND_MOCK_UI.md`
- **记录时间戳**：`2026-12-03 18:48:00`
- **工程治理与启动脚本**：
  - `GEMINI.md`（追加一键启动脚本与 VS Code 配置随版本同步维护长期红线）
  - `scripts/start_local.ps1`、`scripts/stop_local.ps1`、`scripts/start_docker.ps1`
  - `.vscode/tasks.json`、`.vscode/launch.json`
  - `README.md`
- **后端增量文件（`backend/`）**：
  - `backend/app/models.py`、`backend/app/database.py`、`backend/app/schemas.py`
  - `backend/app/services/progress_tracker.py`、`backend/app/services/ai_service.py`、`backend/app/services/ticket_service.py`、`backend/app/services/seed_service.py`
  - `backend/app/routers/public_tickets.py`、`backend/app/routers/admin_tickets.py`、`backend/app/main.py`
  - `backend/mock_feishu/main.py`
- **前端升级文件（`frontend/`）**：
  - `frontend/index.html`、`frontend/src/styles/tokens.css`、`frontend/src/components/SvgIcon.vue`
  - `frontend/src/config/features.ts`、`frontend/src/stores/ticketFlowStore.ts`
  - `frontend/src/components/AnalysisProgressBar.vue`、`frontend/src/components/PaginationBar.vue`、`frontend/src/components/CustomerHistorySidebar.vue`
  - `frontend/src/api/client.ts`、`frontend/src/App.vue`、`frontend/src/views/CustomerPortal.vue`、`frontend/src/views/AdminWorkspace.vue`
- **测试与截图文件（`tests/`）**：
  - `tests/backend/test_ticket_system.py`、`tests/e2e/ego_adversarial.mjs`、`tests/screenshots/`

---

## 2. 原子实施清单 (Atomic Action Checklist)

- [x] 1. [计划与脚本契约] 落盘计划书与在 `GEMINI.md` 追加一键启动脚本同步维护红线
- [x] 2. [后端 - 判定依据、部门修改与进度追踪] 更新 `models.py`、`database.py`、`schemas.py`、新建 `progress_tracker.py`，更新 `ai_service.py`、`ticket_service.py`、`seed_service.py`、`public_tickets.py`、`admin_tickets.py`、`main.py`
- [x] 3. [后端 - Mock 9000 可视化面板] 在 `backend/mock_feishu/main.py` 根路径 `GET /` 新增亮暗自适应、零 Emoji 的飞书 Mock 实时监控 UI
- [x] 4. [前端 - Apple HIG 样式与移动原生适配] 升级 `index.html`、`tokens.css`、`SvgIcon.vue`，新建 `features.ts` 与 `ticketFlowStore.ts`
- [x] 5. [前端 - 进度条、滑动分页与可解耦历史侧边栏] 新建 `AnalysisProgressBar.vue`、`PaginationBar.vue`、`CustomerHistorySidebar.vue`，更新 `client.ts` 与 `App.vue`
- [x] 6. [前端 - 用户端与管理端重构] 升级 `CustomerPortal.vue` 与 `AdminWorkspace.vue`
- [x] 7. [一键启动脚本与 VS Code 配置] 新建 `scripts/start_local.ps1`、`scripts/stop_local.ps1`、`scripts/start_docker.ps1`、`.vscode/tasks.json`、`.vscode/launch.json`，更新 `README.md`
- [x] 8. [自动化测试与静态门禁] 扩充 `tests/backend/test_ticket_system.py` 至 10 项并运行 `pytest`，运行 `npm run build` 与 `runner.js`
- [x] 9. [脚本实测与双端 CDP 对抗截图] 通过 `scripts/start_local.ps1` 拉起服务，运行升级版 `ego_adversarial.mjs` 验证切页持久化、历史侧边栏、管理端分诊与依据、进度条、Mock 9000 UI 及 390px 移动端视口自适应，归档截图并 `stop_local.ps1` 收尾（完成时间：2026-12-03 19:12）
