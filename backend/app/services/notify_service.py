"""高优先级工单飞书 Webhook 通知与三态防重发状态机服务。

严格落实考题三态契约：
1. success：终态锁定，之后无论重新分析或手动重试均不再发送；
2. failed：记录失败原因，允许管理员手动重试；
3. unknown（超时 > 8 秒，严禁超过 10 秒）：标记“结果未知”，绝不自动重发，交由管理员核实后再决定是否重试。
"""

import json
from typing import Literal

import httpx
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import NotificationLog, Ticket, TicketAuditEvent


def has_successful_notification(db: Session, ticket_id: int) -> bool:
    """判断指定工单是否已经存在成功发送的飞书通知终态记录。

    @param db: Session SQLAlchemy 数据库会话
    @param ticket_id: int 工单内部主键 ID
    @returns: bool 若存在至少一条 status == 'success' 的通知记录则返回 True
    @route: internal://backend/app/services/notify_service.py/has_successful_notification
    @throws: 无异常
    """
    existing = db.scalar(
        select(NotificationLog.id)
        .where(NotificationLog.ticket_id == ticket_id, NotificationLog.status == "success")
        .limit(1)
    )
    return existing is not None


def _build_feishu_payload(ticket: Ticket) -> dict[str, object]:
    """构造包含 5 项必填要素的标准飞书文本机器人请求体。

    @param ticket: Ticket 目标工单实体
    @returns: dict[str, object] 符合飞书自定义机器人协议的 JSON 字典
    @route: internal://backend/app/services/notify_service.py/_build_feishu_payload
    @throws: 无异常
    """
    text_body = (
        "[高优先级工单紧急告警]\n"
        f"工单编号：{ticket.ticket_no}\n"
        f"问题摘要：{ticket.ai_summary or ticket.description[:80]}\n"
        f"优先级：{ticket.ai_priority or '高'}\n"
        f"处理部门：{ticket.department}\n"
        f"负责人：{ticket.assignee}"
    )
    return {
        "msg_type": "text",
        "content": {"text": text_body},
    }


async def send_urgent_notification(
    db: Session,
    ticket: Ticket,
    trigger_source: Literal["auto", "reanalyze", "manual_retry"],
) -> str:
    """向配置的 Webhook 地址发送高优先级工单告警并记录三态结果。

    @param db: Session SQLAlchemy 数据库会话
    @param ticket: Ticket 触发通知的工单对象
    @param trigger_source: Literal['auto', 'reanalyze', 'manual_retry'] 触发来源标识
    @returns: str 本次通知处理状态：'success' / 'failed' / 'unknown' / 'skipped_already_sent'
    @route: internal://backend/app/services/notify_service.py/send_urgent_notification
    @throws: HTTPException 当已成功发送过通知却被手动重试时抛出 HTTP 409
    """
    if has_successful_notification(db, ticket.id):
        if trigger_source == "manual_retry":
            raise HTTPException(
                status_code=409,
                detail="该工单通知已发送成功，根据防重复发送规则已永久锁定，禁止再次发送",
            )
        ticket.notify_status = "success"
        ticket.notify_error = ""
        db.commit()
        return "skipped_already_sent"

    payload = _build_feishu_payload(ticket)
    payload_json = json.dumps(payload, ensure_ascii=False)
    target_url = settings.FEISHU_WEBHOOK_URL

    final_status = "failed"
    http_status: int | None = None
    error_message = ""

    try:
        # 严格控制单次发送超时不超过 10 秒（默认 8 秒）
        async with httpx.AsyncClient(timeout=settings.FEISHU_TIMEOUT_SECONDS) as client:
            response = await client.post(target_url, json=payload)
            http_status = response.status_code
            if response.status_code == 200:
                try:
                    resp_json = response.json()
                except Exception:
                    resp_json = {}
                if isinstance(resp_json, dict) and resp_json.get("code", 0) == 0:
                    final_status = "success"
                    error_message = ""
                else:
                    final_status = "failed"
                    error_message = f"通知对端返回业务错误: {resp_json}"
            else:
                final_status = "failed"
                error_message = f"通知请求失败，HTTP 状态码 {response.status_code}: {response.text[:200]}"
    except httpx.TimeoutException:
        final_status = "unknown"
        http_status = None
        error_message = (
            f"结果未知：通知请求超过 {settings.FEISHU_TIMEOUT_SECONDS:.0f} 秒未收到响应，"
            "系统未自动重发，请先在接收端核实后再决定是否重试"
        )
    except Exception as exc:
        final_status = "failed"
        http_status = None
        error_message = f"通知网络异常: {exc}"

    db.add(
        NotificationLog(
            ticket_id=ticket.id,
            trigger_source=trigger_source,
            target_url=target_url,
            payload_json=payload_json,
            status=final_status,
            http_status=http_status,
            error_message=error_message,
        )
    )
    ticket.notify_status = final_status
    ticket.notify_error = error_message

    db.add(
        TicketAuditEvent(
            ticket_id=ticket.id,
            event_type="notification_attempt",
            actor="notify_service",
            detail_json=json.dumps(
                {
                    "trigger_source": trigger_source,
                    "status": final_status,
                    "http_status": http_status,
                    "error_message": error_message,
                },
                ensure_ascii=False,
            ),
        )
    )
    db.commit()
    return final_status
