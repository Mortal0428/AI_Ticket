# 前后端与 Mock 服务 API 契约 (API Specification)

## 1. 用户端公开接口（物理剥离 AI/工具/通知字段）
- `POST /api/tickets`：提交工单（支持请求头 `X-Idempotency-Key` 防连点），返回 `PublicTicketResponse`。
- `POST /api/tickets/lookup`（兼容 `GET /api/tickets/lookup`）：凭 `ticket_no` + `email` 查询进度；不匹配统一返回 HTTP 404。

## 2. 管理端接口
- `GET /api/admin/tickets`：支持 `status`、`priority`、`category`、`keyword` 筛选列表。
- `GET /api/admin/tickets/{ticket_no}`：获取全息详情（含 `tool_calls`、`notifications`、`audit_events`）。
- `PATCH /api/admin/tickets/{ticket_no}`：修改 `status`（`待处理/处理中/已解决`）、`assignee`、`public_reply`。
- `POST /api/admin/tickets/{ticket_no}/reanalyze`：重新调用真实模型分析；若通知曾成功则绝不重发。
- `POST /api/admin/tickets/{ticket_no}/retry-notify`：仅对高优且尚未成功的工单手动重试通知；若已成功返回 HTTP 409。
- `GET /api/admin/departments`：获取三组默认部门与负责人信息。
- `GET /api/admin/ai-config` & `PUT /api/admin/ai-config`：查看/切换模型档位与 Ollama 兜底开关（绝不透出明文 Key）。
- `POST /api/admin/ai-config/probe`：探测 `.env` 主通道、MiMo Flash/Pro 与本地 Ollama 连通性。
- `POST /api/admin/testdata/seed` & `POST /api/admin/testdata/reset`：一键灌入扩展仿真数据集 / 还原纯净验收基线。

## 3. 独立飞书 Mock 服务接口（宿主机 `9000` 端口）
- `POST /webhook`：接收飞书标准格式 `{"msg_type":"text","content":{"text":"..."}}`。
- `GET /messages`：返回 `{"mode":"...","count":N,"messages":[...]}`。
- `POST /mode`：切换 `{"mode":"ok" | "fail" | "timeout"}`。
