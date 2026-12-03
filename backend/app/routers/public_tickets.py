"""用户端公开 API 路由：提交工单与凭编号+邮箱隐私查询。"""

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import (
    AnalysisProgressResponse,
    PublicTicketCreateRequest,
    PublicTicketLookupRequest,
    PublicTicketResponse,
)
from app.services.progress_tracker import progress_tracker
from app.services.ticket_service import create_and_process_ticket, lookup_public_ticket

router = APIRouter(prefix="/api/tickets", tags=["用户端公开接口"])


@router.post("", response_model=PublicTicketResponse, status_code=201)
async def submit_ticket(
    payload: PublicTicketCreateRequest,
    x_idempotency_key: str | None = Header(default=None, alias="X-Idempotency-Key"),
    db: Session = Depends(get_db),
) -> PublicTicketResponse:
    """客户提交新工单，支持 X-Idempotency-Key 防重复点击，返回严格脱敏公开视图。

    @param payload: PublicTicketCreateRequest 姓名、邮箱、可选订单号与问题描述
    @param x_idempotency_key: str | None 请求头幂等键，防止网络卡顿或连点生成重复工单
    @param db: Session SQLAlchemy 数据库会话
    @returns: PublicTicketResponse 仅含公开状态与工单编号的安全 DTO
    @route: POST /api/tickets
    @throws: HTTPException 参数校验失败（422）或并发冲突（500）
    """
    ticket = await create_and_process_ticket(db, payload, idempotency_key=x_idempotency_key)
    return PublicTicketResponse.model_validate(ticket)


@router.post("/lookup", response_model=PublicTicketResponse)
def lookup_ticket_post(
    payload: PublicTicketLookupRequest,
    db: Session = Depends(get_db),
) -> PublicTicketResponse:
    """客户凭工单编号 + 提交时邮箱查询工单进度与管理员公开回复。

    @param payload: PublicTicketLookupRequest 包含 ticket_no 与 email
    @param db: Session SQLAlchemy 数据库会话
    @returns: PublicTicketResponse 仅含原始问题、处理状态与公开回复的脱敏视图
    @route: POST /api/tickets/lookup
    @throws: HTTPException 工单编号或邮箱不匹配时抛出 HTTP 404
    """
    ticket = lookup_public_ticket(db, payload.ticket_no, str(payload.email))
    return PublicTicketResponse.model_validate(ticket)


@router.get("/lookup", response_model=PublicTicketResponse)
def lookup_ticket_get(
    ticket_no: str = Query(..., description="工单编号"),
    email: str = Query(..., description="提交工单时的邮箱"),
    db: Session = Depends(get_db),
) -> PublicTicketResponse:
    """兼容 GET 方式的工单进度查询接口（同样强制编号+邮箱双核验与物理脱敏）。

    @param ticket_no: str 工单编号
    @param email: str 提交工单时的邮箱
    @param db: Session SQLAlchemy 数据库会话
    @returns: PublicTicketResponse 脱敏工单视图
    @route: GET /api/tickets/lookup
    @throws: HTTPException 工单编号或邮箱不匹配时抛出 HTTP 404
    """
    ticket = lookup_public_ticket(db, ticket_no, email)
    return PublicTicketResponse.model_validate(ticket)


@router.get("/progress/{task_key}", response_model=AnalysisProgressResponse)
def get_public_submit_progress(task_key: str) -> AnalysisProgressResponse:
    """查询用户提交工单时的脱敏阶段进度（绝不暴露 AI 模型、工具调用或内部错误详情）。

    @param task_key: str 前端本次提交的幂等追踪键
    @returns: AnalysisProgressResponse 脱敏后的阶段进度对象
    @route: GET /api/tickets/progress/{task_key}
    @throws: 无异常
    """
    data = progress_tracker.get_progress(task_key.strip(), public_safe=True)
    return AnalysisProgressResponse(**data)  # type: ignore[arg-type]
