# 数据库 ORM 契约 (Database Schema)

> 底层默认采用 SQLite（WAL 模式，持久化至容器卷 `/app/data/tickets.db`），通过 SQLAlchemy 2.0 ORM 与 `DATABASE_URL` 环境变量保持对 MySQL 的平滑兼容。所有表与列 100% 携带中文 `comment`。

| 表名 | 业务职责 | 关键字段与约束 |
| :--- | :--- | :--- |
| `department_routes` | AI 类别到处理部门与默认模拟负责人映射 | `category` 唯一索引，`department_name`，`default_assignee` |
| `mock_orders` | 只读工具查询的模拟订单表 | `order_id` 主键（基线 `A1001`、`A1002`），`status`，`is_baseline` |
| `mock_payments` | 只读工具查询的模拟支付明细表 | 外键 `order_id`，`amount_cents`（分），`status`，`paid_at` |
| `tickets` | 智能工单核心主表 | `ticket_no` 唯一索引，`idempotency_key` 可空唯一索引，工单/AI/通知全态字段 |
| `tool_call_logs` | AI Function Calling 调用轨迹表 | 外键 `ticket_id`，`analysis_round`，`tool_name`，`arguments_json`，`result_json` |
| `notification_logs` | 飞书通知发送与三态审计日志表 | 外键 `ticket_id`，`trigger_source`，`status`（`success/failed/unknown`），`http_status`，`error_message` |
| `ticket_audit_events` | 工单全生命周期审计时间线 | 外键 `ticket_id`，`event_type`，`actor`，`detail_json` |
