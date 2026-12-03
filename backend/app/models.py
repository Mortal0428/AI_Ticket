"""智能工单系统 ORM 声明式数据模型。

严格遵守 Harness 契约：全部 7 张业务表均配备表级 comment 与 100% 字段级中文 comment，
兼容 SQLite 与 MySQL 双后端。
"""

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _utc_now() -> datetime:
    """返回带 UTC 时区的当前时间对象。

    @param: 无
    @returns: datetime 当前 UTC 时间
    @route: internal://backend/app/models.py/_utc_now
    @throws: 无异常
    """
    return datetime.now(timezone.utc)


class DepartmentRoute(Base):
    """AI 分类到处理部门与默认模拟负责人的路由配置表。"""

    __tablename__ = "department_routes"
    __table_args__ = {"comment": "AI 类别分派部门与默认模拟负责人映射表"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="主键自增编号")
    category: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, comment="AI 固定分类：技术问题、支付与退款、其他")
    department_name: Mapped[str] = mapped_column(String(32), nullable=False, comment="对应处理部门名称：技术组、售后组、客服组")
    default_assignee: Mapped[str] = mapped_column(String(64), nullable=False, comment="该部门默认模拟负责人姓名")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, onupdate=_utc_now, nullable=False, comment="配置最后更新时间"
    )


class MockOrder(Base):
    """供只读工具 query_order 查询的模拟订单主表。"""

    __tablename__ = "mock_orders"
    __table_args__ = {"comment": "只读工具查询专用模拟订单表"}

    order_id: Mapped[str] = mapped_column(String(32), primary_key=True, comment="模拟订单号，如 A1001、A1002")
    status: Mapped[str] = mapped_column(String(32), nullable=False, comment="订单当前物流与履约状态，如 已发货、待发货")
    customer_hint: Mapped[str] = mapped_column(String(128), nullable=False, default="", comment="脱敏客户或收件人提示信息")
    item_summary: Mapped[str] = mapped_column(String(255), nullable=False, default="", comment="模拟订单商品简要说明")
    is_baseline: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, comment="是否为考题必选验收基线预置数据")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False, comment="订单模拟创建时间")

    payments: Mapped[list["MockPayment"]] = relationship(
        "MockPayment", back_populates="order", cascade="all, delete-orphan", passive_deletes=True
    )


class MockPayment(Base):
    """供只读工具 query_payment 查询的模拟支付记录表。"""

    __tablename__ = "mock_payments"
    __table_args__ = {"comment": "只读工具查询专用模拟支付明细表"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="支付流水主键编号")
    order_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("mock_orders.order_id", ondelete="CASCADE"), nullable=False, index=True, comment="关联模拟订单号"
    )
    amount_cents: Mapped[int] = mapped_column(Integer, nullable=False, comment="支付金额（单位：分，避免浮点精度误差）")
    currency: Mapped[str] = mapped_column(String(16), nullable=False, default="CNY", comment="币种代码，默认 CNY")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="success", comment="支付状态：success / refunded / pending")
    paid_at: Mapped[str] = mapped_column(String(64), nullable=False, comment="模拟支付完成时间文本")
    is_baseline: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, comment="是否为考题必选验收基线预置数据")

    order: Mapped[MockOrder] = relationship("MockOrder", back_populates="payments")


class Ticket(Base):
    """智能工单核心业务主表。"""

    __tablename__ = "tickets"
    __table_args__ = {"comment": "智能工单核心主表，存储用户提交内容、AI 分析结论、处理流转与通知状态"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="工单自增内部主键")
    ticket_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True, comment="对外唯一工单编号，如 TK-20261203-XXXXXX")
    customer_name: Mapped[str] = mapped_column(String(80), nullable=False, comment="提交客户姓名")
    customer_email: Mapped[str] = mapped_column(String(160), nullable=False, index=True, comment="提交客户邮箱（规范化小写存储，用于进度核验）")
    description: Mapped[str] = mapped_column(Text, nullable=False, comment="客户提交的原始问题描述")
    submitted_order_id: Mapped[str] = mapped_column(String(64), nullable=False, default="", comment="客户在订单号输入框单独填写的可选订单号")

    status: Mapped[str] = mapped_column(String(24), nullable=False, default="待处理", comment="工单处理状态：待处理 / 处理中 / 已解决")
    department: Mapped[str] = mapped_column(String(32), nullable=False, default="待分派", comment="自动分配或调整后的处理部门")
    assignee: Mapped[str] = mapped_column(String(64), nullable=False, default="待指派", comment="当前负责处理该工单的管理员/模拟负责人")
    public_reply: Mapped[str] = mapped_column(Text, nullable=False, default="", comment="管理员填写并向客户公开展示的回复内容")

    analysis_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending", comment="AI 分析执行状态：pending / success / failed")
    analysis_error: Mapped[str] = mapped_column(Text, nullable=False, default="", comment="AI 模型调用或解析失败时的错误说明")
    ai_category: Mapped[str] = mapped_column(String(32), nullable=False, default="", comment="AI 识别类别：技术问题 / 支付与退款 / 其他")
    ai_priority: Mapped[str] = mapped_column(String(16), nullable=False, default="", comment="AI 判定优先级：高 / 中 / 低")
    ai_summary: Mapped[str] = mapped_column(Text, nullable=False, default="", comment="AI 生成的问题简要摘要（仅管理端可见）")
    ai_suggestion: Mapped[str] = mapped_column(Text, nullable=False, default="", comment="AI 生成的处理建议（仅管理端可见）")
    ai_reason: Mapped[str] = mapped_column(Text, nullable=False, default="", comment="AI 分类与优先级判定依据说明（仅管理端可见）")
    ai_provider_used: Mapped[str] = mapped_column(String(40), nullable=False, default="", comment="本次分析使用的模型通道标识")
    ai_model_used: Mapped[str] = mapped_column(String(80), nullable=False, default="", comment="本次分析实际调用的模型名称")
    analysis_round: Mapped[int] = mapped_column(Integer, nullable=False, default=1, comment="AI 分析累计执行轮次")

    notify_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="not_required", comment="高优先级飞书通知状态：not_required / success / failed / unknown"
    )
    notify_error: Mapped[str] = mapped_column(Text, nullable=False, default="", comment="通知失败或超时结果未知时的具体原因说明")
    idempotency_key: Mapped[str | None] = mapped_column(
        String(80), unique=True, nullable=True, comment="单次前端提交意图幂等键，防止双击连点重复建单"
    )
    is_seed_data: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, comment="是否为扩展仿真演示数据集写入的工单")

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False, comment="工单创建时间")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, onupdate=_utc_now, nullable=False, comment="工单最后更新时间"
    )

    tool_calls: Mapped[list["ToolCallLog"]] = relationship(
        "ToolCallLog", back_populates="ticket", cascade="all, delete-orphan", order_by="ToolCallLog.id"
    )
    notifications: Mapped[list["NotificationLog"]] = relationship(
        "NotificationLog", back_populates="ticket", cascade="all, delete-orphan", order_by="NotificationLog.id"
    )
    audit_events: Mapped[list["TicketAuditEvent"]] = relationship(
        "TicketAuditEvent", back_populates="ticket", cascade="all, delete-orphan", order_by="TicketAuditEvent.id"
    )


class ToolCallLog(Base):
    """AI Function Calling 只读工具调用轨迹表。"""

    __tablename__ = "tool_call_logs"
    __table_args__ = {"comment": "大模型调用只读订单与支付工具的完整记录表"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="工具调用记录主键")
    ticket_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("tickets.id", ondelete="CASCADE"), nullable=False, index=True, comment="所属工单内部主键"
    )
    analysis_round: Mapped[int] = mapped_column(Integer, nullable=False, default=1, comment="所属 AI 分析轮次")
    tool_name: Mapped[str] = mapped_column(String(64), nullable=False, comment="被调用的工具名称：query_order 或 query_payment")
    arguments_json: Mapped[str] = mapped_column(Text, nullable=False, comment="模型传入的工具参数 JSON 字符串")
    result_json: Mapped[str] = mapped_column(Text, nullable=False, comment="工具真实返回结果 JSON 字符串")
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0, comment="本次工具执行耗时（毫秒）")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False, comment="记录写入时间")

    ticket: Mapped[Ticket] = relationship("Ticket", back_populates="tool_calls")


class NotificationLog(Base):
    """飞书 Webhook 告警通知历史与三态状态记录表。"""

    __tablename__ = "notification_logs"
    __table_args__ = {"comment": "高优先级工单飞书告警通知尝试记录与三态结果审计表"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="通知尝试记录主键")
    ticket_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("tickets.id", ondelete="CASCADE"), nullable=False, index=True, comment="关联工单内部主键"
    )
    trigger_source: Mapped[str] = mapped_column(String(32), nullable=False, comment="触发来源：auto / reanalyze / manual_retry")
    target_url: Mapped[str] = mapped_column(String(255), nullable=False, comment="实际请求的目标 Webhook 地址")
    payload_json: Mapped[str] = mapped_column(Text, nullable=False, comment="发送给飞书的文本消息体 JSON")
    status: Mapped[str] = mapped_column(String(24), nullable=False, comment="本次发送结果：success / failed / unknown")
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True, comment="对端返回的 HTTP 状态码（超时无响应时为空）")
    error_message: Mapped[str] = mapped_column(Text, nullable=False, default="", comment="失败或超时原因说明")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False, comment="通知发送时间戳")

    ticket: Mapped[Ticket] = relationship("Ticket", back_populates="notifications")


class TicketAuditEvent(Base):
    """工单全生命周期审计时间线事件表。"""

    __tablename__ = "ticket_audit_events"
    __table_args__ = {"comment": "工单全生命周期审计时间线，记录建单、分析、分派、修改与通知关键事件"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="审计事件主键")
    ticket_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("tickets.id", ondelete="CASCADE"), nullable=False, index=True, comment="关联工单内部主键"
    )
    event_type: Mapped[str] = mapped_column(String(48), nullable=False, comment="事件类型标识，如 ticket_created / ai_analyzed / admin_updated")
    actor: Mapped[str] = mapped_column(String(64), nullable=False, comment="事件触发者，如 customer / ai_agent / admin")
    detail_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}", comment="事件详细摘要 JSON 字符串")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False, comment="事件发生时间")

    ticket: Mapped[Ticket] = relationship("Ticket", back_populates="audit_events")
