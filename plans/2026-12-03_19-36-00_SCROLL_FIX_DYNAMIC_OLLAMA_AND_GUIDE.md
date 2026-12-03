# 2026-12-03_19-36-00_SCROLL_FIX_DYNAMIC_OLLAMA_AND_GUIDE.md - 滚轮修复、动态 Ollama 模型发现与内置系统使用说明书

> 本文件承载 **Harness 组件③（持久化记忆与结构化进度台账）**。严格遵循 `GEMINI.md` 增强型 RIPER-5 协议。

---

## 1. 计划归档与变更范围

- **计划文档路径**：`plans/2026-12-03_19-36-00_SCROLL_FIX_DYNAMIC_OLLAMA_AND_GUIDE.md`
- **记录时间戳**：`2026-12-03 19:36:00`
- **后端目标文件（`backend/`）**：
  - `backend/app/config.py`（移除写死 Ollama 模型列表，增加 `detected_ollama_models` 缓存与去重合并逻辑）
  - `backend/app/services/ai_service.py`（新增 `list_ollama_models` 实时读取本机 `/api/tags` 模型清单）
  - `backend/app/routers/admin_tickets.py`（`GET /api/admin/ai-config` 自动探测更新模型清单，新增 `GET /api/admin/ollama/models`）
- **前端目标文件（`frontend/`）**：
  - `frontend/src/styles/tokens.css`（`overflow-x: clip` 彻底解决桌面端鼠标滚轮卡死 Bug）
  - `frontend/src/components/ToastHost.vue`（调整 `top: 72px` 避免遮挡顶栏主题按钮）
  - `frontend/src/components/SvgIcon.vue`（新增 `book` 与 `x` 矢量图标）
  - `frontend/src/components/UserGuideModal.vue`（新建：用户端与管理端双篇章内置系统使用说明书弹窗）
  - `frontend/src/api/client.ts`（新增 `fetchOllamaModels`）
  - `frontend/src/App.vue`（顶栏新增“使用说明”按钮，按当前路由默认定位对应指南）
  - `frontend/src/views/AdminWorkspace.vue`（动态刷新 Ollama 模型、支持自定义模型名输入、移除桌面列表滚轮冒泡拦截）
  - `frontend/src/components/CustomerHistorySidebar.vue`（移除桌面端滚轮冒泡拦截）
- **测试与截图文件（`tests/`）**：
  - `tests/backend/test_ticket_system.py`（新增 `test_11_dynamic_ollama_models_endpoint`）
  - `tests/e2e/ego_adversarial.mjs`（新增 `mouse.wheel` 真实滚轮滚动验证、动态 Ollama 验证及双端说明书截图）

---

## 2. 原子实施清单 (Atomic Action Checklist)

- [x] 1. [计划归档] 落盘三期整改计划书
- [x] 2. [后端 - 动态 Ollama 探测] 改造 `config.py`、`ai_service.py`、`admin_tickets.py`，移除写死模型列表并新增 `/api/admin/ollama/models`
- [x] 3. [前端 - 滚轮 Bug 与 Toast 修复] 修复 `tokens.css` 双滚动容器、`AdminWorkspace.vue` / `CustomerHistorySidebar.vue` 冒泡阻断及 `ToastHost.vue` 偏移
- [x] 4. [前端 - 系统使用说明书与动态 Ollama 选择] 新建 `UserGuideModal.vue`，更新 `SvgIcon.vue`、`client.ts`、`App.vue` 与 `AdminWorkspace.vue`
- [x] 5. [测试、构建与实机滚轮/说明书验证] 运行 11 项 `pytest`、`npm run build`、`runner.js` 及 `ego-browser` 真实滚轮与说明书截图验证，收尾更新计划书（完成时间：2026-12-03 19:46）
