"""只读业务工具集（query_order 与 query_payment）。

仅允许从系统预置的 mock_orders 与 mock_payments 数据表中只读查询，
严禁写入或编造任何不存在的订单与支付流水。
"""

import json
import time
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import MockOrder, MockPayment

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "query_order",
            "description": "根据订单号只读查询订单状态与商品摘要信息；若不存在则返回订单不存在。",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {
                        "type": "string",
                        "description": "订单号，例如 A1001、A1002、A9999",
                    }
                },
                "required": ["order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_payment",
            "description": "根据订单号只读查询该订单名下的全部支付记录（笔数、金额与状态）；用于核实是否真实存在重复扣款。",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {
                        "type": "string",
                        "description": "订单号，例如 A1001、A1002、A9999",
                    }
                },
                "required": ["order_id"],
            },
        },
    },
]


def query_order(db: Session, order_id: str) -> dict[str, Any]:
    """只读查询指定订单号的订单状态与商品信息。

    @param db: Session SQLAlchemy 数据库会话
    @param order_id: str 待查询的订单号
    @returns: dict[str, Any] 订单查询结果字典（含 found 标记、status 或“订单不存在”提示）
    @route: internal://backend/app/services/order_tools.py/query_order
    @throws: 无异常（订单号为空或不存在时返回 found=False 结构）
    """
    clean_id = (order_id or "").strip().upper()
    if not clean_id:
        return {"found": False, "order_id": "", "message": "未提供有效订单号，无法查询"}

    order = db.get(MockOrder, clean_id)
    if order is None:
        return {"found": False, "order_id": clean_id, "message": "订单不存在"}

    return {
        "found": True,
        "order_id": order.order_id,
        "status": order.status,
        "item_summary": order.item_summary,
        "customer_hint": order.customer_hint,
        "message": f"订单 {order.order_id} 当前状态为：{order.status}",
    }


def query_payment(db: Session, order_id: str) -> dict[str, Any]:
    """只读查询指定订单号的支付流水记录，用于核实是否存在重复扣款。

    @param db: Session SQLAlchemy 数据库会话
    @param order_id: str 待查询的订单号
    @returns: dict[str, Any] 支付明细结果字典（含成功支付笔数 payment_count 与单笔金额列表）
    @route: internal://backend/app/services/order_tools.py/query_payment
    @throws: 无异常（订单不存在时返回 found=False 与“订单不存在”）
    """
    clean_id = (order_id or "").strip().upper()
    if not clean_id:
        return {
            "found": False,
            "order_id": "",
            "message": "未提供有效订单号，无法查询支付记录",
            "payment_count": 0,
            "payments": [],
        }

    order = db.get(MockOrder, clean_id)
    if order is None:
        return {
            "found": False,
            "order_id": clean_id,
            "message": "订单不存在",
            "payment_count": 0,
            "payments": [],
        }

    rows = list(
        db.scalars(
            select(MockPayment).where(MockPayment.order_id == clean_id).order_by(MockPayment.id.asc())
        ).all()
    )
    success_rows = [r for r in rows if r.status == "success"]
    total_cents = sum(r.amount_cents for r in success_rows)

    payments_detail = [
        {
            "payment_id": r.id,
            "amount_yuan": round(r.amount_cents / 100.0, 2),
            "currency": r.currency,
            "status": r.status,
            "paid_at": r.paid_at,
        }
        for r in rows
    ]

    return {
        "found": True,
        "order_id": clean_id,
        "payment_count": len(success_rows),
        "total_amount_yuan": round(total_cents / 100.0, 2),
        "payments": payments_detail,
        "message": f"订单 {clean_id} 共查询到 {len(success_rows)} 笔成功支付记录",
    }


def execute_tool_call(db: Session, tool_name: str, raw_arguments: str) -> tuple[dict[str, Any], dict[str, Any], int]:
    """根据模型请求的工具名与参数 JSON 执行只读工具并统计耗时。

    @param db: Session SQLAlchemy 数据库会话
    @param tool_name: str 模型请求的工具名
    @param raw_arguments: str 模型输出的 JSON 格式入参字符串
    @returns: tuple[dict[str, Any], dict[str, Any], int] (解析后的参数字典, 工具返回字典, 耗时毫秒)
    @route: internal://backend/app/services/order_tools.py/execute_tool_call
    @throws: 无异常（参数畸形或未知工具均返回结构化错误提示供模型认知）
    """
    started = time.perf_counter()
    try:
        parsed_args = json.loads(raw_arguments or "{}")
        if not isinstance(parsed_args, dict):
            parsed_args = {}
    except json.JSONDecodeError:
        parsed_args = {"raw": raw_arguments}

    order_id = str(parsed_args.get("order_id", "")).strip()

    if tool_name == "query_order":
        result = query_order(db, order_id)
    elif tool_name == "query_payment":
        result = query_payment(db, order_id)
    else:
        result = {"found": False, "error": f"不支持的只读工具: {tool_name}"}

    duration_ms = max(1, int((time.perf_counter() - started) * 1000))
    return parsed_args, result, duration_ms
