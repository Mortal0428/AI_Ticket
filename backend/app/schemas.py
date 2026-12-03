"""Pydantic v2 请求校验与物理隔离响应契约模型。"""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field, field_validator


class PublicTicketCreateRequest(BaseModel):
    """用户端提交新工单请求体。"""

    customer_name: str = Field(..., min_length=1, max_length=80, description="客户姓名")
    customer_email: EmailStr = Field(..., description="客户邮箱，用于后续查询进度核验")
    order_id: str = Field(default="", max_length=64, description="可选订单号")
    description: str = Field(..., min_length=2, max_length=4000, description="问题描述内容")

    @field_validator("customer_name", "description")
    @classmethod
    def _strip_non_empty(cls, value: str) -> str:
        """去除首尾空白并禁止纯空白提交。

        @param value: str 原始输入文本
        @returns: str 清理后的非空字符串
        @route: internal://backend/app/schemas.py/PublicTicketCreateRequest._strip_non_empty
        @throws: ValueError 当内容为空白字符时抛出校验异常
        """
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("字段内容不能为空白")
        return cleaned

    @field_validator("order_id")
    @classmethod
    def _strip_order_id(cls, value: str) -> str:
        """清理可选订单号字段空白。

        @param value: str 原始订单号输入
        @returns: str 去除空白后的订单号文本
        @route: internal://backend/app/schemas.py/PublicTicketCreateRequest._strip_order_id
        @throws: 无异常
        """
        return value.strip()


class PublicTicketLookupRequest(BaseModel):
    """用户端凭工单编号与邮箱查询工单请求体。"""

    ticket_no: str = Field(..., min_length=3, max_length=40, description="唯一工单编号")
    email: EmailStr = Field(..., description="提交工单时填写的邮箱")


class PublicTicketResponse(BaseModel):
    """用户端响应 DTO：物理剥离 AI 分析、工具调用、部门负责人与通知日志，保护内部信息。"""

    ticket_no: str
    customer_name: str
    description: str
    submitted_order_id: str
    status: str
    public_reply: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ToolCallLogResponse(BaseModel):
    """管理端单条工具调用轨迹视图。"""

    id: int
    analysis_round: int
    tool_name: str
    arguments_json: str
    result_json: str
    duration_ms: int
    created_at: datetime

    model_config = {"from_attributes": True}


class NotificationLogResponse(BaseModel):
    """管理端单条飞书通知尝试记录视图。"""

    id: int
    trigger_source: str
    target_url: str
    payload_json: str
    status: str
    http_status: int | None
    error_message: str
    created_at: datetime

    model_config = {"from_attributes": True}


class AuditEventResponse(BaseModel):
    """管理端单条工单生命周期审计事件视图。"""

    id: int
    event_type: str
    actor: str
    detail_json: str
    created_at: datetime

    model_config = {"from_attributes": True}


class AdminTicketSummaryResponse(BaseModel):
    """管理端工单列表行视图。"""

    id: int
    ticket_no: str
    customer_name: str
    customer_email: str
    description: str
    submitted_order_id: str
    status: str
    department: str
    assignee: str
    public_reply: str
    analysis_status: str
    analysis_error: str
    ai_category: str
    ai_priority: str
    ai_summary: str
    ai_suggestion: str
    ai_reason: str = ""
    ai_provider_used: str
    ai_model_used: str
    analysis_round: int
    notify_status: str
    notify_error: str
    is_seed_data: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AdminTicketDetailResponse(AdminTicketSummaryResponse):
    """管理端工单全息详情视图，包含工具调用、通知日志与审计时间线。"""

    tool_calls: list[ToolCallLogResponse] = Field(default_factory=list)
    notifications: list[NotificationLogResponse] = Field(default_factory=list)
    audit_events: list[AuditEventResponse] = Field(default_factory=list)


class AdminTicketUpdateRequest(BaseModel):
    """管理端工单处理更新请求体。"""

    status: Literal["待处理", "处理中", "已解决"] | None = Field(default=None, description="目标工单状态")
    department: Literal["技术组", "售后组", "客服组"] | None = Field(default=None, description="调整后的处理部门")
    assignee: str | None = Field(default=None, max_length=64, description="调整后的负责人姓名")
    public_reply: str | None = Field(default=None, max_length=4000, description="向客户公开展示的回复内容")


class AnalysisProgressResponse(BaseModel):
    """AI 分析或工单提交实时阶段进度响应模型。"""

    task_key: str
    stage: str
    stage_label: str
    progress_percent: int
    elapsed_ms: int
    estimated_total_ms: int
    active_tool: str = ""
    done: bool = False
    failed: bool = False
    error_message: str = ""


class DepartmentRouteResponse(BaseModel):
    """处理部门与模拟负责人映射视图。"""

    category: str
    department_name: str
    default_assignee: str

    model_config = {"from_attributes": True}


class AIConfigResponse(BaseModel):
    """脱敏后的运行时大模型配置视图（绝对不包含任何密钥明文）。"""

    active_profile: Literal["env_default", "mimo_flash", "mimo_pro", "ollama"]
    ollama_model: str
    enable_ollama_fallback: bool
    env_model_base_url: str
    env_model_name: str
    env_key_ready: bool
    mimo_key_ready: bool
    ollama_base_url: str
    available_ollama_models: list[str]


class AIConfigUpdateRequest(BaseModel):
    """管理端切换模型通道与兜底开关请求体。"""

    active_profile: Literal["env_default", "mimo_flash", "mimo_pro", "ollama"] | None = None
    ollama_model: str | None = Field(default=None, max_length=80)
    enable_ollama_fallback: bool | None = None


class ProbeChannelResult(BaseModel):
    """单个模型通道的连通性探测结果。"""

    channel: str
    model: str
    reachable: bool
    latency_ms: int
    detail: str
    detected_models: list[str] = Field(default_factory=list)


class ConnectivityProbeResponse(BaseModel):
    """全部模型通道的连通性综合探测报告。"""

    checked_at: datetime
    channels: list[ProbeChannelResult]


class OllamaModelsResponse(BaseModel):
    """当前主机 Ollama 动态探测模型清单响应。"""

    reachable: bool
    models: list[str]
    chat_models: list[str]
    detail: str


class TestDataActionResponse(BaseModel):
    """测试数据灌入与重置操作响应。"""

    message: str
    orders_count: int
    tickets_count: int


class AIAnalysisStructuredOutput(BaseModel):
    """大模型必须返回的严格结构化分析结果模型。"""

    category: Literal["技术问题", "支付与退款", "其他"]
    priority: Literal["高", "中", "低"]
    summary: str = Field(..., min_length=2, max_length=500)
    suggestion: str = Field(..., min_length=2, max_length=2000)
    reason: str = Field(default="", max_length=1000)


class ApiEnvelope(BaseModel):
    """统一业务响应封装模型（用于说明与扩展接口）。"""

    code: int = 200
    msg: str = "ok"
    data: Any = None
