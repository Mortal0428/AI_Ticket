"""工单全生命周期编排服务。

涵盖用户建单（支持 X-Idempotency-Key 防双击连点）、只读脱敏查询、
自动分派部门与负责人、模型分析与断线保留、重新分析、手动重试通知及管理员编辑。
"""

import json
import secrets
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.models import DepartmentRoute, Ticket, TicketAuditEvent, ToolCallLog
from app.schemas import AdminTicketUpdateRequest, PublicTicketCreateRequest
from app.services.ai_service import AIAnalysisError, analyze_ticket_with_ai
from app.services.notify_service import has_successful_notification, send_urgent_notification
from app.services.progress_tracker import progress_tracker


def _generate_ticket_no() -> str:
    """生成系统唯一工单编号（格式 TK-YYYYMMDD-XXXXXX）。

    @param: 无
    @returns: str 唯一工单编号字符串
    @route: internal://backend/app/services/ticket_service.py/_generate_ticket_no
    @throws: 无异常
    """
    date_part = datetime.now(timezone.utc).strftime("%Y%m%d")
    rand_part = secrets.token_hex(3).upper()
    return f"TK-{date_part}-{rand_part}"


def _resolve_department_and_assignee(db: Session, category: str) -> tuple[str, str]:
    """根据 AI 类别查询并分配处理部门与默认模拟负责人。

    @param db: Session SQLAlchemy 数据库会话
    @param category: str AI 识别的类别名称
    @returns: tuple[str, str] (处理部门名称, 默认负责人姓名)
    @route: internal://backend/app/services/ticket_service.py/_resolve_department_and_assignee
    @throws: 无异常（未匹配时回退至客服组默认值）
    """
    route = db.scalar(select(DepartmentRoute).where(DepartmentRoute.category == category))
    if route is not None:
        return route.department_name, route.default_assignee
    return "客服组", "周明"


def _add_audit_event(db: Session, ticket_id: int, event_type: str, actor: str, detail: dict[str, object]) -> None:
    """写入一条工单审计时间线事件（不单独提交事务）。

    @param db: Session SQLAlchemy 数据库会话
    @param ticket_id: int 工单内部主键
    @param event_type: str 事件类型标识
    @param actor: str 操作触发者标识
    @param detail: dict[str, object] 详情字典
    @returns: None
    @route: internal://backend/app/services/ticket_service.py/_add_audit_event
    @throws: 无异常
    """
    db.add(
        TicketAuditEvent(
            ticket_id=ticket_id,
            event_type=event_type,
            actor=actor,
            detail_json=json.dumps(detail, ensure_ascii=False),
        )
    )


def _build_fallback_reason(category: str, priority: str, tool_calls_count: int) -> str:
    """当大模型未显式返回 reason 字段时，依据客观分析事实生成可读判定依据。

    @param category: str AI 分类结果
    @param priority: str AI 优先级结果
    @param tool_calls_count: int 本轮实际执行的工具调用次数
    @returns: str 客观判定依据文本
    @route: internal://backend/app/services/ticket_service.py/_build_fallback_reason
    @throws: 无异常
    """
    tool_note = f"已调用 {tool_calls_count} 次只读业务工具核实" if tool_calls_count > 0 else "未涉及订单工具调用，依据问题语义直接研判"
    return f"归入「{category}」并定为「{priority}」优先级（{tool_note}）。"


async def _run_analysis_and_dispatch(
    db: Session,
    ticket: Ticket,
    round_no: int,
    trigger_source: str,
    progress_key: str | None = None,
) -> None:
    """执行指定轮次的真实大模型分析、工具日志持久化、部门分派、进度上报及按需飞书通知。

    @param db: Session SQLAlchemy 数据库会话
    @param ticket: Ticket 目标工单实体
    @param round_no: int 当前分析轮次编号
    @param trigger_source: str 触发来源（'auto' 或 'reanalyze'）
    @param progress_key: str | None 可选进度追踪键
    @returns: None
    @route: internal://backend/app/services/ticket_service.py/_run_analysis_and_dispatch
    @throws: 无异常（模型调用异常被捕获并持久化至 analysis_error，确保原工单不丢失）
    """
    try:
        try:
            outcome = await analyze_ticket_with_ai(
                db=db,
                customer_name=ticket.customer_name,
                customer_email=ticket.customer_email,
                submitted_order_id=ticket.submitted_order_id,
                description=ticket.description,
                progress_key=progress_key,
            )
        except TypeError:
            # 兼容单元测试 monkeypatch 未声明 progress_key 参数的替身函数
            outcome = await analyze_ticket_with_ai(
                db=db,
                customer_name=ticket.customer_name,
                customer_email=ticket.customer_email,
                submitted_order_id=ticket.submitted_order_id,
                description=ticket.description,
            )
    except AIAnalysisError as exc:
        ticket.analysis_status = "failed"
        ticket.analysis_error = str(exc)
        _add_audit_event(
            db,
            ticket.id,
            "ai_analysis_failed",
            "ai_agent",
            {"round": round_no, "error": str(exc)},
        )
        db.commit()
        db.refresh(ticket)
        progress_tracker.finish_task(progress_key, failed=True, error_message=str(exc))
        return

    for tc in outcome.tool_calls:
        db.add(
            ToolCallLog(
                ticket_id=ticket.id,
                analysis_round=round_no,
                tool_name=tc.tool_name,
                arguments_json=tc.arguments_json,
                result_json=tc.result_json,
                duration_ms=tc.duration_ms,
            )
        )

    dept, default_assignee = _resolve_department_and_assignee(db, outcome.output.category)
    reason_text = (getattr(outcome.output, "reason", "") or "").strip()
    if not reason_text:
        reason_text = _build_fallback_reason(outcome.output.category, outcome.output.priority, len(outcome.tool_calls))

    ticket.analysis_status = "success"
    ticket.analysis_error = ""
    ticket.ai_category = outcome.output.category
    ticket.ai_priority = outcome.output.priority
    ticket.ai_summary = outcome.output.summary
    ticket.ai_suggestion = outcome.output.suggestion
    ticket.ai_reason = reason_text
    ticket.ai_provider_used = outcome.provider_used
    ticket.ai_model_used = outcome.model_used
    ticket.department = dept
    if trigger_source == "auto" or ticket.assignee == "待指派":
        ticket.assignee = default_assignee

    _add_audit_event(
        db,
        ticket.id,
        "ai_analyzed",
        "ai_agent",
        {
            "round": round_no,
            "category": outcome.output.category,
            "priority": outcome.output.priority,
            "reason": reason_text,
            "department": dept,
            "assignee": ticket.assignee,
            "model": outcome.model_used,
            "tool_calls_count": len(outcome.tool_calls),
        },
    )
    db.commit()

    progress_tracker.advance_stage(
        progress_key,
        stage="notifying",
        stage_label="正在完成部门派单与告警状态检查",
        min_pct=88,
        max_pct=97,
    )

    if outcome.output.priority == "高":
        src = "reanalyze" if trigger_source == "reanalyze" else "auto"
        await send_urgent_notification(db, ticket, src)
    else:
        if has_successful_notification(db, ticket.id):
            ticket.notify_status = "success"
        elif ticket.notify_status not in ("failed", "unknown"):
            ticket.notify_status = "not_required"
        db.commit()

    db.refresh(ticket)
    progress_tracker.finish_task(progress_key, failed=False)


async def create_and_process_ticket(
    db: Session,
    payload: PublicTicketCreateRequest,
    idempotency_key: str | None = None,
) -> Ticket:
    """创建客户工单（先落库保证容错，再触发 AI 分析、进度追踪与按需通知）。

    @param db: Session SQLAlchemy 数据库会话
    @param payload: PublicTicketCreateRequest 用户端建单入参
    @param idempotency_key: str | None 前端单次提交防连点幂等键
    @returns: Ticket 已持久化并完成首轮分析尝试的工单实体
    @route: internal://backend/app/services/ticket_service.py/create_and_process_ticket
    @throws: HTTPException 当数据库唯一键冲突重试耗尽时抛出 500
    """
    clean_idem = idempotency_key.strip() if idempotency_key and idempotency_key.strip() else None
    if clean_idem:
        existing = db.scalar(select(Ticket).where(Ticket.idempotency_key == clean_idem))
        if existing is not None:
            return existing

    if clean_idem:
        progress_tracker.start_task(clean_idem, stage_label="正在创建工单并准备分诊")

    clean_email = str(payload.customer_email).strip().lower()
    ticket = Ticket(
        ticket_no=_generate_ticket_no(),
        customer_name=payload.customer_name.strip(),
        customer_email=clean_email,
        description=payload.description.strip(),
        submitted_order_id=payload.order_id.strip().upper() if payload.order_id.strip() else "",
        status="待处理",
        department="待分派",
        assignee="待指派",
        analysis_status="pending",
        notify_status="not_required",
        idempotency_key=clean_idem,
        is_seed_data=False,
    )
    db.add(ticket)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if clean_idem:
            existing = db.scalar(select(Ticket).where(Ticket.idempotency_key == clean_idem))
            if existing is not None:
                return existing
        progress_tracker.finish_task(clean_idem, failed=True, error_message="工单创建冲突")
        raise HTTPException(status_code=500, detail="工单创建冲突，请重试")

    db.refresh(ticket)
    _add_audit_event(
        db,
        ticket.id,
        "ticket_created",
        "customer",
        {"ticket_no": ticket.ticket_no, "submitted_order_id": ticket.submitted_order_id},
    )
    db.commit()

    await _run_analysis_and_dispatch(
        db,
        ticket,
        round_no=1,
        trigger_source="auto",
        progress_key=clean_idem,
    )
    return ticket


def lookup_public_ticket(db: Session, ticket_no: str, email: str) -> Ticket:
    """根据工单编号与提交时邮箱双重校验查询工单（不匹配统一返回 404）。

    @param db: Session SQLAlchemy 数据库会话
    @param ticket_no: str 唯一工单编号
    @param email: str 提交时填报的客户邮箱
    @returns: Ticket 校验通过的工单实体
    @route: internal://backend/app/services/ticket_service.py/lookup_public_ticket
    @throws: HTTPException 编号不存在或邮箱不匹配时抛出 HTTP 404
    """
    clean_no = ticket_no.strip().upper()
    clean_email = email.strip().lower()
    ticket = db.scalar(
        select(Ticket).where(
            Ticket.ticket_no == clean_no,
            Ticket.customer_email == clean_email,
        )
    )
    if ticket is None:
        raise HTTPException(status_code=404, detail="未找到匹配的工单，请核对工单编号与提交时邮箱")
    return ticket


def list_admin_tickets(
    db: Session,
    status: str | None = None,
    priority: str | None = None,
    category: str | None = None,
    keyword: str | None = None,
) -> list[Ticket]:
    """按多维度筛选条件查询管理端工单列表。

    @param db: Session SQLAlchemy 数据库会话
    @param status: str | None 可选工单状态过滤
    @param priority: str | None 可选优先级过滤
    @param category: str | None 可选 AI 分类过滤
    @param keyword: str | None 可选关键字搜索（匹配工单号、姓名、邮箱、描述或订单号）
    @returns: list[Ticket] 按创建时间倒序排列的工单列表
    @route: internal://backend/app/services/ticket_service.py/list_admin_tickets
    @throws: 无异常
    """
    stmt = select(Ticket).order_by(Ticket.created_at.desc(), Ticket.id.desc())
    if status:
        stmt = stmt.where(Ticket.status == status)
    if priority:
        stmt = stmt.where(Ticket.ai_priority == priority)
    if category:
        stmt = stmt.where(Ticket.ai_category == category)
    if keyword and keyword.strip():
        kw = f"%{keyword.strip()}%"
        stmt = stmt.where(
            or_(
                Ticket.ticket_no.ilike(kw),
                Ticket.customer_name.ilike(kw),
                Ticket.customer_email.ilike(kw),
                Ticket.description.ilike(kw),
                Ticket.submitted_order_id.ilike(kw),
            )
        )
    return list(db.scalars(stmt).all())


def get_admin_ticket_detail(db: Session, ticket_no: str) -> Ticket:
    """获取管理端指定工单全息详情（预加载工具调用、通知日志与审计时间线）。

    @param db: Session SQLAlchemy 数据库会话
    @param ticket_no: str 唯一工单编号
    @returns: Ticket 预加载关联子集的工单对象
    @route: internal://backend/app/services/ticket_service.py/get_admin_ticket_detail
    @throws: HTTPException 工单不存在时抛出 HTTP 404
    """
    clean_no = ticket_no.strip().upper()
    ticket = db.scalar(
        select(Ticket)
        .options(
            selectinload(Ticket.tool_calls),
            selectinload(Ticket.notifications),
            selectinload(Ticket.audit_events),
        )
        .where(Ticket.ticket_no == clean_no)
    )
    if ticket is None:
        raise HTTPException(status_code=404, detail=f"工单 {clean_no} 不存在")
    return ticket


def update_ticket_admin(db: Session, ticket_no: str, payload: AdminTicketUpdateRequest) -> Ticket:
    """管理员更新工单状态、处理部门、负责人与对外公开回复。

    @param db: Session SQLAlchemy 数据库会话
    @param ticket_no: str 目标工单编号
    @param payload: AdminTicketUpdateRequest 更新字段请求体
    @returns: Ticket 更新后的全息工单对象
    @route: internal://backend/app/services/ticket_service.py/update_ticket_admin
    @throws: HTTPException 工单不存在时抛出 HTTP 404
    """
    ticket = get_admin_ticket_detail(db, ticket_no)
    changes: dict[str, object] = {}

    if payload.status is not None and payload.status != ticket.status:
        changes["status"] = {"from": ticket.status, "to": payload.status}
        ticket.status = payload.status
    if payload.department is not None and payload.department != ticket.department:
        changes["department"] = {"from": ticket.department, "to": payload.department}
        ticket.department = payload.department
    if payload.assignee is not None:
        clean_assignee = payload.assignee.strip()
        if clean_assignee and clean_assignee != ticket.assignee:
            changes["assignee"] = {"from": ticket.assignee, "to": clean_assignee}
            ticket.assignee = clean_assignee
    if payload.public_reply is not None and payload.public_reply != ticket.public_reply:
        changes["public_reply_updated"] = True
        ticket.public_reply = payload.public_reply.strip()

    if changes:
        _add_audit_event(db, ticket.id, "admin_updated", "admin", changes)
        db.commit()

    return get_admin_ticket_detail(db, ticket.ticket_no)


async def reanalyze_ticket(db: Session, ticket_no: str) -> Ticket:
    """管理员触发任意工单重新分析（上报实时进度；若此前通知曾成功发送，绝不重复发送）。

    @param db: Session SQLAlchemy 数据库会话
    @param ticket_no: str 目标工单编号
    @returns: Ticket 重新分析完成后的工单全息详情
    @route: internal://backend/app/services/ticket_service.py/reanalyze_ticket
    @throws: HTTPException 工单不存在时抛出 HTTP 404
    """
    ticket = get_admin_ticket_detail(db, ticket_no)
    ticket.analysis_round += 1
    ticket.analysis_status = "pending"
    db.commit()
    progress_tracker.start_task(ticket.ticket_no, stage_label=f"启动第 {ticket.analysis_round} 轮重新分析")
    await _run_analysis_and_dispatch(
        db,
        ticket,
        round_no=ticket.analysis_round,
        trigger_source="reanalyze",
        progress_key=ticket.ticket_no,
    )
    return get_admin_ticket_detail(db, ticket.ticket_no)


async def retry_ticket_notification(db: Session, ticket_no: str) -> Ticket:
    """管理员手动重试处于失败或结果未知状态的高优先级工单通知。

    @param db: Session SQLAlchemy 数据库会话
    @param ticket_no: str 目标工单编号
    @returns: Ticket 重试完成后的工单全息详情
    @route: internal://backend/app/services/ticket_service.py/retry_ticket_notification
    @throws: HTTPException 工单不存在（404）、非高优先级（400）或通知已成功发送（409）
    """
    ticket = get_admin_ticket_detail(db, ticket_no)
    if ticket.ai_priority != "高":
        raise HTTPException(status_code=400, detail="仅高优先级工单支持发送或重试紧急通知")
    await send_urgent_notification(db, ticket, trigger_source="manual_retry")
    return get_admin_ticket_detail(db, ticket.ticket_no)
