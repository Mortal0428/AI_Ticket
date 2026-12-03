# SKILL.md - 项目工程技能库与自进化资产

> 本文件承载 **Harness 组件①（渐进式技能路由）** 与 **组件⑤（反馈循环自进化沉淀）**。

## Skill 01: `declarative_orm_with_comment`
- **技能描述**：使用 SQLAlchemy 2.0 声明式语法定义模型，兼容 SQLite 与 MySQL。
- **硬性约束**：每个表必须定义 `__table_args__ = {"comment": "..."}`，每个字段必须声明非空 `comment="..."`。

## Skill 02: `strict_tool_grounded_llm`
- **技能描述**：基于 OpenAI 兼容 `tools` API 调度只读业务工具，并在提示词与 Pydantic 校验层抑制幻觉。
- **硬性约束**：涉及订单/扣款/物流时必须真实执行工具；未核实多笔扣款不得判高优；严禁在失败时用写死关键词替代模型。

## Skill 03: `three_state_idempotent_notifier`
- **技能描述**：面向外部 Webhook 的三态通知引擎（`success` / `failed` / `unknown`）。
- **硬性约束**：单次请求超时严格 `<= 8s`（满足 `<= 10s`）；一旦存在 `success` 终态记录，任何重分析与手动重试均须阻断；超时记为 `unknown` 且禁止自动重发。

## Skill 04: `public_admin_dto_isolation`
- **技能描述**：通过独立的 Pydantic Response 模型物理隔离用户端与管理端响应字段。
- **硬性约束**：用户查询返回体在序列化阶段即剥离 `ai_category`、`ai_priority`、`ai_summary`、`ai_suggestion`、工具调用与通知记录。

## Skill 05: `ego_cdp_adversarial_probe`
- **技能描述**：使用 `ego-browser nodejs` 与 `page.cdp()` 对前后端系统执行 Console/PageError 零容错、网络响应脱敏与高频连点对抗验证。
- **硬性约束**：每轮使用独立 `.mjs` 脚本文件并遵循 PowerShell UTF-8 文件导入执行规范，关键状态必须截图归档至 `tests/screenshots/`。
