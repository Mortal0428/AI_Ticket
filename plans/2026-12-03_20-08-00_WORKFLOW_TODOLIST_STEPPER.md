# 研发计划与执行台账：工单全流程清单与用户端脱敏进度条

- 计划标识：`2026-12-03_20-08-00_WORKFLOW_TODOLIST_STEPPER`
- 记录时间戳：`2026-12-03 20:08:00`
- 完成时间戳：`2026-12-03 20:15:00`
- 当前状态：`[COMPLETED]`

## 1. 变更范围与合规边界
- **计划归档**：`plans/2026-12-03_20-08-00_WORKFLOW_TODOLIST_STEPPER.md`
- **前端新增组件**：
  - `frontend/src/components/TicketWorkflowChecklist.vue`（管理端单工单 6 步全流程 TodoList）
  - `frontend/src/components/CustomerProgressStepper.vue`（用户端严格脱敏 4 步进度条）
- **前端视图集成**：
  - `frontend/src/views/AdminWorkspace.vue`
  - `frontend/src/views/CustomerPortal.vue`
- **端到端验证与截图**：
  - `tests/e2e/ego_workflow_checklist.mjs`
  - `tests/screenshots/2026-12-03_20-14-11_workflow_customer_light.png`
  - `tests/screenshots/2026-12-03_20-14-11_workflow_admin_light.png`
  - `tests/screenshots/2026-12-03_20-14-11_workflow_admin_failed.png`
  - `tests/screenshots/2026-12-03_20-14-11_workflow_admin_mobile_dark.png`
- **后端变更**：无（复用既有 `AdminTicketDetail` 与脱敏 `PublicTicketResponse` 契约）
- **合规红线**：用户端组件严禁暴露 AI 分析、优先级、工具调用、分配部门/负责人与飞书通知等内部细节（E2E 脚本已执行关键词零泄露断言）。

## 2. 把握度与三方体验评估
- **成功把握度**：98%（已 100% 落地验证）
- **UX**：管理端每张工单清晰展现 6 步全链路 TodoList 与分派部门负责人；用户端以脱敏 4 步轨道展示受理与处理进展。
- **DX**：高内聚独立组件，全部新增函数严格配备中文四要素注释，色彩完全复用 `tokens.css` CSS 变量，图标全部采用内联 SVG（零 Emoji）。
- **AX**：配置稳定 `data-testid`（`admin-workflow-checklist`、`workflow-step-1..6`、`customer-submit-stepper`、`customer-lookup-stepper`）。

## 3. 原子实施清单
- [x] 1. 在 `plans/` 目录创建并落盘本计划文档。
- [x] 2. 在 `frontend/src/components/` 新增 `TicketWorkflowChecklist.vue`。
- [x] 3. 在 `frontend/src/components/` 新增 `CustomerProgressStepper.vue`。
- [x] 4. 更新 `frontend/src/views/AdminWorkspace.vue` 接入 6 步流程清单。
- [x] 5. 更新 `frontend/src/views/CustomerPortal.vue` 接入用户端脱敏 4 步进度条。
- [x] 6. 执行 `npm run build`、Harness 静态门禁（`node tests/harness/core/runner.js`）及后端 `pytest` 回归（11/11 PASSED）。
- [x] 7. 编写并运行 `tests/e2e/ego_workflow_checklist.mjs`，验证正常流（`TK-20261203-2003B2`）、模型断线流（`TK-20261203-320F01`）、隐私脱敏、亮暗主题与 390px 移动端适配（0 溢出，0 控制台报错），捕获实机截图并更新计划状态。
