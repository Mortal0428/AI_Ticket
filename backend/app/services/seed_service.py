"""系统预置基线数据与扩展仿真数据集管理服务。

确保考题必选基线数据（A1001、A1002 与三组部门负责人）在每次启动时幂等就绪，
同时支持在管理端一键灌入大量仿真数据集用于演示与压测，以及一键还原纯净验收基线。
"""

import json
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models import (
    DepartmentRoute,
    MockOrder,
    MockPayment,
    NotificationLog,
    Ticket,
    TicketAuditEvent,
    ToolCallLog,
)

BASELINE_DEPARTMENTS = [
    ("技术问题", "技术组", "陈工"),
    ("支付与退款", "售后组", "林悦"),
    ("其他", "客服组", "周明"),
]


def ensure_baseline_data(db: Session) -> None:
    """幂等初始化考题必选的三组部门路由及 A1001 / A1002 模拟订单支付数据。

    @param db: Session SQLAlchemy 数据库会话
    @returns: None
    @route: internal://backend/app/services/seed_service.py/ensure_baseline_data
    @throws: Exception 数据库写入失败时回滚并向上抛出
    """
    for category, dept_name, assignee in BASELINE_DEPARTMENTS:
        existing_route = db.scalar(select(DepartmentRoute).where(DepartmentRoute.category == category))
        if existing_route is None:
            db.add(
                DepartmentRoute(
                    category=category,
                    department_name=dept_name,
                    default_assignee=assignee,
                )
            )

    order_a1001 = db.get(MockOrder, "A1001")
    if order_a1001 is None:
        order_a1001 = MockOrder(
            order_id="A1001",
            status="已发货",
            customer_hint="标准订单客户",
            item_summary="智能办公套件标准版",
            is_baseline=True,
        )
        db.add(order_a1001)
        db.flush()
        db.add(
            MockPayment(
                order_id="A1001",
                amount_cents=19900,
                currency="CNY",
                status="success",
                paid_at="2026-12-01 10:15:00",
                is_baseline=True,
            )
        )

    order_a1002 = db.get(MockOrder, "A1002")
    if order_a1002 is None:
        order_a1002 = MockOrder(
            order_id="A1002",
            status="待发货",
            customer_hint="重复扣款核实样本订单",
            item_summary="智能办公套件专业版",
            is_baseline=True,
        )
        db.add(order_a1002)
        db.flush()
        db.add_all(
            [
                MockPayment(
                    order_id="A1002",
                    amount_cents=29900,
                    currency="CNY",
                    status="success",
                    paid_at="2026-12-02 14:20:11",
                    is_baseline=True,
                ),
                MockPayment(
                    order_id="A1002",
                    amount_cents=29900,
                    currency="CNY",
                    status="success",
                    paid_at="2026-12-02 14:20:45",
                    is_baseline=True,
                ),
            ]
        )

    # 严格确保 A9999 不存在，以保证考题要求“订单不存在”可稳定验证
    order_a9999 = db.get(MockOrder, "A9999")
    if order_a9999 is not None:
        db.delete(order_a9999)

    db.commit()


def seed_extended_testdata(db: Session) -> dict[str, int]:
    """一键灌入扩展仿真订单与多场景历史工单数据，用于功能压测与分页筛选演示。

    @param db: Session SQLAlchemy 数据库会话
    @returns: dict[str, int] 当前总订单数与总工单数统计
    @route: internal://backend/app/services/seed_service.py/seed_extended_testdata
    @throws: Exception 数据库事务异常时自动回滚
    """
    ensure_baseline_data(db)

    extended_orders = [
        ("B2001", "已签收", "杭州企业客户", "企业版年度授权 x10", [(199900, "success")]),
        ("B2002", "待发货", "上海个人用户", "无线演示器 Pro", [(24900, "success"), (24900, "success")]),
        ("B2003", "运输中", "北京高校实验室", "智能传感器开发套件", [(89900, "success")]),
        ("B2004", "已取消", "深圳个人用户", "蓝牙机械键盘", [(39900, "refunded")]),
        ("B2005", "待支付", "广州渠道商", "企业网关硬件版", [(129900, "pending")]),
        ("B2006", "已发货", "南京研发中心", "便携显示器 15.6 寸", [(109900, "success")]),
        ("B2007", "异常滞留", "成都物流中转站", "桌面扩展坞", [(32900, "success")]),
        ("B2008", "待发货", "苏州电商客户", "智能工单桌面终端", [(59900, "success"), (59900, "success")]),
        ("B2009", "已签收", "武汉个人用户", "人体工学支架", [(16900, "success")]),
        ("B2010", "退款处理中", "西安企业客户", "多人协作订阅包", [(79900, "success")]),
        ("B2011", "已发货", "天津个人用户", "降噪会议麦克风", [(45900, "success")]),
        ("B2012", "待发货", "重庆企业客户", "智能标签打印机", [(68800, "success")]),
    ]

    for oid, status, hint, summary, pays in extended_orders:
        if db.get(MockOrder, oid) is None:
            db.add(
                MockOrder(
                    order_id=oid,
                    status=status,
                    customer_hint=hint,
                    item_summary=summary,
                    is_baseline=False,
                )
            )
            db.flush()
            for idx, (cents, p_status) in enumerate(pays, start=1):
                db.add(
                    MockPayment(
                        order_id=oid,
                        amount_cents=cents,
                        currency="CNY",
                        status=p_status,
                        paid_at=f"2026-12-01 09:0{idx}:00",
                        is_baseline=False,
                    )
                )

    seed_tickets = [
        (
            "TK-SEED-0001",
            "张敏",
            "zhangmin@demo.test",
            "全公司登录控制台报 502 错误，大面积同事无法打开后台页面",
            "",
            "处理中",
            "技术组",
            "陈工",
            "技术问题",
            "高",
            "大范围控制台 502 故障影响多用户访问",
            "立即核查网关与后端实例健康状态并回复影响范围。",
            "success",
            "",
            "已定位网关节点异常，正在恢复中。",
        ),
        (
            "TK-SEED-0002",
            "李磊",
            "lilei@demo.test",
            "订单 B2002 刚刚好像被扣了两笔款，请帮忙核实",
            "B2002",
            "待处理",
            "售后组",
            "林悦",
            "支付与退款",
            "高",
            "订单 B2002 核实存在两笔 249 元成功支付记录",
            "已通过支付记录核实存在 2 笔重复扣款，请人工核对账单并按财务流程处理原路退回。",
            "failed",
            "模拟网关 HTTP 500 错误（测试样本）",
            "",
        ),
        (
            "TK-SEED-0003",
            "王芳",
            "wangfang@demo.test",
            "订单 B2003 现在发到哪里了？预计几天能签收？",
            "B2003",
            "已解决",
            "客服组",
            "周明",
            "其他",
            "中",
            "客户咨询订单 B2003 物流进展",
            "查询订单状态为运输中，请向客户同步物流单号及预计签收时效。",
            "not_required",
            "",
            "您好，您的订单 B2003 目前处于正常运输中，预计明日送达。",
        ),
        (
            "TK-SEED-0004",
            "赵强",
            "zhaoqiang@demo.test",
            "请问贵司企业版支持私有化部署吗？20人团队怎么报价？",
            "",
            "待处理",
            "客服组",
            "周明",
            "其他",
            "低",
            "售前咨询企业版私有化部署与团队报价方式",
            "向客户提供官方企业方案介绍并转接商务顾问对接正式报价，不得口头承诺折扣。",
            "not_required",
            "",
            "",
        ),
        (
            "TK-SEED-0005",
            "孙婷",
            "sunting@demo.test",
            "导出工单报表时页面偶发提示网络超时，无法确认订单是否相关",
            "",
            "待处理",
            "技术组",
            "陈工",
            "技术问题",
            "中",
            "报表导出偶发超时，上下文信息不足",
            "信息不足以确认故障范围，需人工核实浏览器报错与复现账号后排查。",
            "not_required",
            "",
            "",
        ),
        (
            "TK-SEED-0006",
            "周杰",
            "zhoujie@demo.test",
            "订单 B2008 支付页面卡顿导致两次扣款，请尽快确认",
            "B2008",
            "处理中",
            "售后组",
            "林悦",
            "支付与退款",
            "高",
            "订单 B2008 核实存在两笔 599 元扣款",
            "已核实存在两笔成功支付记录，请尽快联系财务人工核实退款。",
            "unknown",
            "通知请求超时（超过8秒），结果未知，未自动重发，请人工确认飞书侧后再决定是否重试",
            "",
        ),
        (
            "TK-SEED-0007",
            "陈晨",
            "chenchen@demo.test",
            "我昨天买的扩展坞物流滞留了，订单号 B2007",
            "B2007",
            "待处理",
            "客服组",
            "周明",
            "其他",
            "中",
            "订单 B2007 物流异常滞留查询",
            "订单状态显示异常滞留，需客服联系承运商人工核实滞留原因。",
            "not_required",
            "",
            "",
        ),
        (
            "TK-SEED-0008",
            "林娜",
            "linna@demo.test",
            "你们支持开发票吗？普票和专票分别怎么申请？",
            "",
            "已解决",
            "客服组",
            "周明",
            "其他",
            "低",
            "普通产品开票政策咨询",
            "回复标准开票入口与所需资质说明即可。",
            "not_required",
            "",
            "支持电子普票与增值税专票，可在订单完成页提交开票抬头。",
        ),
    ]

    now = datetime.now(timezone.utc)
    for idx, item in enumerate(seed_tickets):
        (
            t_no,
            name,
            email,
            desc,
            oid,
            st,
            dept,
            assignee,
            cat,
            prio,
            summ,
            sugg,
            n_st,
            n_err,
            reply,
        ) = item
        if db.scalar(select(Ticket).where(Ticket.ticket_no == t_no)) is None:
            t = Ticket(
                ticket_no=t_no,
                customer_name=name,
                customer_email=email,
                description=desc,
                submitted_order_id=oid,
                status=st,
                department=dept,
                assignee=assignee,
                public_reply=reply,
                analysis_status="success",
                analysis_error="",
                ai_category=cat,
                ai_priority=prio,
                ai_summary=summ,
                ai_suggestion=sugg,
                ai_reason=f"仿真数据归类：{cat}（优先级：{prio}），分派至 {dept}（{assignee}）。",
                ai_provider_used="seed_dataset",
                ai_model_used="seed-simulation",
                analysis_round=1,
                notify_status=n_st,
                notify_error=n_err,
                is_seed_data=True,
                created_at=now - timedelta(minutes=(len(seed_tickets) - idx) * 15),
                updated_at=now - timedelta(minutes=(len(seed_tickets) - idx) * 10),
            )
            db.add(t)
            db.flush()
            if oid:
                db.add(
                    ToolCallLog(
                        ticket_id=t.id,
                        analysis_round=1,
                        tool_name="query_payment",
                        arguments_json=json.dumps({"order_id": oid}, ensure_ascii=False),
                        result_json=json.dumps({"order_id": oid, "note": "仿真样本调用记录"}, ensure_ascii=False),
                        duration_ms=4,
                    )
                )
            if n_st != "not_required":
                db.add(
                    NotificationLog(
                        ticket_id=t.id,
                        trigger_source="auto",
                        target_url="http://mock_feishu:9000/webhook",
                        payload_json=json.dumps({"msg_type": "text", "content": {"text": f"[{t_no}] {summ}"}}, ensure_ascii=False),
                        status=n_st,
                        http_status=200 if n_st == "success" else (500 if n_st == "failed" else None),
                        error_message=n_err,
                    )
                )
            db.add(
                TicketAuditEvent(
                    ticket_id=t.id,
                    event_type="seed_created",
                    actor="seed_service",
                    detail_json=json.dumps({"ticket_no": t_no, "category": cat, "priority": prio}, ensure_ascii=False),
                )
            )

    db.commit()
    return {
        "orders_count": int(db.scalar(select(func.count()).select_from(MockOrder)) or 0),
        "tickets_count": int(db.scalar(select(func.count()).select_from(Ticket)) or 0),
    }


def reset_to_baseline(db: Session) -> dict[str, int]:
    """一键清空工单及非基线仿真订单，恢复纯净的考官验收基线环境。

    @param db: Session SQLAlchemy 数据库会话
    @returns: dict[str, int] 重置后的基线订单数与工单数（应为 2 与 0）
    @route: internal://backend/app/services/seed_service.py/reset_to_baseline
    @throws: Exception 数据库删除操作异常时自动回滚
    """
    db.execute(delete(TicketAuditEvent))
    db.execute(delete(NotificationLog))
    db.execute(delete(ToolCallLog))
    db.execute(delete(Ticket))
    db.execute(delete(MockPayment).where(MockPayment.is_baseline.is_(False)))
    db.execute(delete(MockOrder).where(MockOrder.is_baseline.is_(False)))
    db.commit()
    ensure_baseline_data(db)
    return {
        "orders_count": int(db.scalar(select(func.count()).select_from(MockOrder)) or 0),
        "tickets_count": int(db.scalar(select(func.count()).select_from(Ticket)) or 0),
    }
