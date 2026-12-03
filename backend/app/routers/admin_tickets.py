"""管理端 API 路由：工单管理、重新分析、通知重试、大模型控制面板与测试数据工具。"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import runtime_ai_config
from app.database import get_db
from app.models import DepartmentRoute
from app.schemas import (
    AIConfigResponse,
    AIConfigUpdateRequest,
    AdminTicketDetailResponse,
    AdminTicketSummaryResponse,
    AdminTicketUpdateRequest,
    AnalysisProgressResponse,
    ConnectivityProbeResponse,
    DepartmentRouteResponse,
    OllamaModelsResponse,
    TestDataActionResponse,
)
from app.services.ai_service import list_ollama_models, probe_all_channels
from app.services.progress_tracker import progress_tracker
from app.services.seed_service import reset_to_baseline, seed_extended_testdata
from app.services.ticket_service import (
    get_admin_ticket_detail,
    list_admin_tickets,
    reanalyze_ticket,
    retry_ticket_notification,
    update_ticket_admin,
)

router = APIRouter(prefix="/api/admin", tags=["管理端接口"])


@router.get("/tickets", response_model=list[AdminTicketSummaryResponse])
def admin_list_tickets(
    status: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    category: str | None = Query(default=None),
    keyword: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[AdminTicketSummaryResponse]:
    """获取管理端工单列表（支持按状态、优先级、分类与关键字筛选）。

    @param status: str | None 工单状态过滤
    @param priority: str | None 优先级过滤
    @param category: str | None 类别过滤
    @param keyword: str | None 关键字模糊搜索
    @param db: Session SQLAlchemy 数据库会话
    @returns: list[AdminTicketSummaryResponse] 工单摘要列表
    @route: GET /api/admin/tickets
    @throws: 无异常
    """
    tickets = list_admin_tickets(db, status=status, priority=priority, category=category, keyword=keyword)
    return [AdminTicketSummaryResponse.model_validate(t) for t in tickets]


@router.get("/tickets/{ticket_no}", response_model=AdminTicketDetailResponse)
def admin_get_ticket(ticket_no: str, db: Session = Depends(get_db)) -> AdminTicketDetailResponse:
    """获取单张工单的完整详情、工具调用记录、通知记录与审计时间线。

    @param ticket_no: str 唯一工单编号
    @param db: Session SQLAlchemy 数据库会话
    @returns: AdminTicketDetailResponse 全息详情响应模型
    @route: GET /api/admin/tickets/{ticket_no}
    @throws: HTTPException 工单不存在时抛出 HTTP 404
    """
    ticket = get_admin_ticket_detail(db, ticket_no)
    return AdminTicketDetailResponse.model_validate(ticket)


@router.patch("/tickets/{ticket_no}", response_model=AdminTicketDetailResponse)
def admin_patch_ticket(
    ticket_no: str,
    payload: AdminTicketUpdateRequest,
    db: Session = Depends(get_db),
) -> AdminTicketDetailResponse:
    """管理员修改工单状态、负责人或填写公开回复。

    @param ticket_no: str 唯一工单编号
    @param payload: AdminTicketUpdateRequest 待修改字段
    @param db: Session SQLAlchemy 数据库会话
    @returns: AdminTicketDetailResponse 更新后的全息工单详情
    @route: PATCH /api/admin/tickets/{ticket_no}
    @throws: HTTPException 工单不存在（404）或状态值非法（422）
    """
    ticket = update_ticket_admin(db, ticket_no, payload)
    return AdminTicketDetailResponse.model_validate(ticket)


@router.post("/tickets/{ticket_no}/reanalyze", response_model=AdminTicketDetailResponse)
async def admin_reanalyze_ticket(ticket_no: str, db: Session = Depends(get_db)) -> AdminTicketDetailResponse:
    """重新调用真实大模型分析指定工单（已成功发过通知者绝不重发）。

    @param ticket_no: str 唯一工单编号
    @param db: Session SQLAlchemy 数据库会话
    @returns: AdminTicketDetailResponse 重新分析后的全息工单详情
    @route: POST /api/admin/tickets/{ticket_no}/reanalyze
    @throws: HTTPException 工单不存在时抛出 HTTP 404
    """
    ticket = await reanalyze_ticket(db, ticket_no)
    return AdminTicketDetailResponse.model_validate(ticket)


@router.get("/tickets/{ticket_no}/progress", response_model=AnalysisProgressResponse)
def admin_get_reanalyze_progress(ticket_no: str) -> AnalysisProgressResponse:
    """获取管理端重新分析的实时阶段进度与预计总耗时。

    @param ticket_no: str 唯一工单编号
    @returns: AnalysisProgressResponse 包含当前阶段、正在调用工具与百分比的进度数据
    @route: GET /api/admin/tickets/{ticket_no}/progress
    @throws: 无异常
    """
    data = progress_tracker.get_progress(ticket_no.strip().upper(), public_safe=False)
    return AnalysisProgressResponse(**data)  # type: ignore[arg-type]


@router.post("/tickets/{ticket_no}/retry-notify", response_model=AdminTicketDetailResponse)
async def admin_retry_notify(ticket_no: str, db: Session = Depends(get_db)) -> AdminTicketDetailResponse:
    """管理员手动重试发送失败或结果未知的高优先级工单飞书通知。

    @param ticket_no: str 唯一工单编号
    @param db: Session SQLAlchemy 数据库会话
    @returns: AdminTicketDetailResponse 重试后的全息工单详情
    @route: POST /api/admin/tickets/{ticket_no}/retry-notify
    @throws: HTTPException 不存在（404）、非高优（400）或已成功通知（409）
    """
    ticket = await retry_ticket_notification(db, ticket_no)
    return AdminTicketDetailResponse.model_validate(ticket)


@router.get("/departments", response_model=list[DepartmentRouteResponse])
def admin_list_departments(db: Session = Depends(get_db)) -> list[DepartmentRouteResponse]:
    """查询系统预置的部门与模拟负责人映射规则。

    @param db: Session SQLAlchemy 数据库会话
    @returns: list[DepartmentRouteResponse] 部门映射配置列表
    @route: GET /api/admin/departments
    @throws: 无异常
    """
    routes = list(db.scalars(select(DepartmentRoute).order_by(DepartmentRoute.id.asc())).all())
    return [DepartmentRouteResponse.model_validate(r) for r in routes]


@router.get("/ai-config", response_model=AIConfigResponse)
async def admin_get_ai_config() -> AIConfigResponse:
    """读取脱敏后的运行时大模型切换与兜底配置，并自动同步当前主机已安装 Ollama 模型。

    @param: 无
    @returns: AIConfigResponse 脱敏配置状态
    @route: GET /api/admin/ai-config
    @throws: 无异常
    """
    await list_ollama_models(timeout_sec=2.0)
    return AIConfigResponse(**runtime_ai_config.get_snapshot())  # type: ignore[arg-type]


@router.get("/ollama/models", response_model=OllamaModelsResponse)
async def admin_list_ollama_models() -> OllamaModelsResponse:
    """实时探测并返回当前电脑 Ollama 已安装的全部模型列表。

    @param: 无
    @returns: OllamaModelsResponse Ollama 可用模型清单
    @route: GET /api/admin/ollama/models
    @throws: 无异常
    """
    res = await list_ollama_models(timeout_sec=4.0)
    return OllamaModelsResponse(**res)


@router.put("/ai-config", response_model=AIConfigResponse)
def admin_update_ai_config(payload: AIConfigUpdateRequest) -> AIConfigResponse:
    """切换运行时大模型档位（默认 env / MiMo Flash / MiMo Pro / 本地 Ollama）与兜底开关。

    @param payload: AIConfigUpdateRequest 更新参数
    @returns: AIConfigResponse 更新后的脱敏配置快照
    @route: PUT /api/admin/ai-config
    @throws: HTTPException 参数枚举非法时返回 422
    """
    snap = runtime_ai_config.update(
        active_profile=payload.active_profile,
        ollama_model=payload.ollama_model,
        enable_ollama_fallback=payload.enable_ollama_fallback,
    )
    return AIConfigResponse(**snap)  # type: ignore[arg-type]


@router.post("/ai-config/probe", response_model=ConnectivityProbeResponse)
async def admin_probe_ai_channels() -> ConnectivityProbeResponse:
    """实时探测当前配置的主模型、小米 MiMo Flash/Pro 与本地 Ollama 服务连通性。

    @param: 无
    @returns: ConnectivityProbeResponse 各通道连通状态与响应耗时报告
    @route: POST /api/admin/ai-config/probe
    @throws: 无异常
    """
    report = await probe_all_channels()
    return ConnectivityProbeResponse(**report)


@router.post("/testdata/seed", response_model=TestDataActionResponse)
def admin_seed_testdata(db: Session = Depends(get_db)) -> TestDataActionResponse:
    """一键灌入扩展仿真订单与多场景历史工单数据，用于界面展示与过滤压测。

    @param db: Session SQLAlchemy 数据库会话
    @returns: TestDataActionResponse 操作结果与当前记录数统计
    @route: POST /api/admin/testdata/seed
    @throws: 无异常
    """
    counts = seed_extended_testdata(db)
    return TestDataActionResponse(
        message="已成功灌入扩展仿真测试数据集（包含 12 条仿真订单与 8 条多态演示工单）",
        orders_count=counts["orders_count"],
        tickets_count=counts["tickets_count"],
    )


@router.post("/testdata/reset", response_model=TestDataActionResponse)
def admin_reset_testdata(db: Session = Depends(get_db)) -> TestDataActionResponse:
    """一键重置数据库回纯净的考官验收基线（仅保留 A1001/A1002 与部门配置，清空工单）。

    @param db: Session SQLAlchemy 数据库会话
    @returns: TestDataActionResponse 重置结果统计
    @route: POST /api/admin/testdata/reset
    @throws: 无异常
    """
    counts = reset_to_baseline(db)
    return TestDataActionResponse(
        message="已重置为纯净验收基线（仅保留 A1001 / A1002 模拟订单与部门配置）",
        orders_count=counts["orders_count"],
        tickets_count=counts["tickets_count"],
    )
