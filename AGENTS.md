# AGENTS.md - AI Ticket 研发协同角色分工契约

> 本文件承载 **Harness 组件②（研发子 Agent 专业化分工契约）**，遵循单一职责原则（SRP）。

1. **Orchestrator Agent（架构统筹）**：维护 `plans/` 时间戳台账与 `docs/` 契约文档，负责阶段门禁、冲突仲裁与验收闭环。
2. **Database & ORM Agent（持久层契约）**：维护 `backend/app/database.py`、`backend/app/models.py` 与 `seed_service.py`，保障 SQLite WAL 持久化、MySQL 方言兼容以及 100% 表/字段中文 `comment`。
3. **Backend & AI Agent（接口与智能体编排）**：维护 `order_tools.py`、`ai_service.py`、`notify_service.py`、`ticket_service.py`、路由及 `backend/mock_feishu/`，严守 OpenAI 兼容工具调用与三态通知状态机。
4. **Frontend UI Agent（界面与交互工程）**：维护 `frontend/` Vue 3 应用，遵循 `emil-design-eng` 动效曲线、亮/暗双主题语义变量、防重复点击与零 Emoji 矢量图标。
5. **QA & Harness Agent（质量护栏与对抗审查）**：维护 `tests/harness/` 静态门禁、`tests/backend/` pytest 用例与 `tests/e2e/ego_adversarial.mjs`（`ego-browser` + `page.cdp()`）对抗验证及截图取证。
