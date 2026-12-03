"""AI Ticket 智能工单系统核心与对抗自动化测试套件（pytest）。

覆盖考题全部红线与核心边界：
1. 飞书通知三态（成功终态锁定不重发、失败记录原因可重试、超时标记结果未知且不自动重发）；
2. 用户端编号+邮箱查询权限隔离与物理 DTO 脱敏；
3. 提交防连点幂等键 vs 同内容二次建单；
4. 只读工具 query_order / query_payment 对 A1001 / A1002 / A9999 的精确返回；
5. 模型断线时原工单安全保存且标记失败，恢复后重分析成功；
6. 扩展仿真数据灌入与纯净基线一键还原。
"""

import json
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.schemas import AIAnalysisStructuredOutput
from app.services.ai_service import AIAnalysisError, AIAnalysisOutcome, RecordedToolCall
from app.services.order_tools import execute_tool_call, query_order, query_payment


def _make_mock_ai_fn(category: str, priority: str, summary: str, suggestion: str, call_order_id: str | None = None):
    """构造用于单元测试的隔离模型函数（调用真实只读工具执行器并返回结构化结果）。

    @param category: str 目标 AI 分类
    @param priority: str 目标优先级
    @param summary: str 目标问题摘要
    @param suggestion: str 目标处理建议
    @param call_order_id: str | None 可选模拟调用真实 query_payment 工具的订单号
    @returns: Callable 异步替换函数
    @route: internal://tests/backend/test_ticket_system.py/_make_mock_ai_fn
    @throws: 无异常
    """

    async def _fake_ai(db, customer_name: str, customer_email: str, submitted_order_id: str, description: str) -> AIAnalysisOutcome:
        """测试替身：真实触发只读工具并将结果写入工具轨迹。

        @param db: Session 数据库会话
        @param customer_name: str 客户姓名
        @param customer_email: str 客户邮箱
        @param submitted_order_id: str 订单号
        @param description: str 问题描述
        @returns: AIAnalysisOutcome 结构化结果
        @route: internal://tests/backend/test_ticket_system.py/_fake_ai
        @throws: 无异常
        """
        calls: list[RecordedToolCall] = []
        if call_order_id:
            args, res, dur = execute_tool_call(db, "query_payment", json.dumps({"order_id": call_order_id}))
            calls.append(
                RecordedToolCall(
                    tool_name="query_payment",
                    arguments_json=json.dumps(args, ensure_ascii=False),
                    result_json=json.dumps(res, ensure_ascii=False),
                    duration_ms=dur,
                )
            )
        return AIAnalysisOutcome(
            output=AIAnalysisStructuredOutput(
                category=category,  # type: ignore[arg-type]
                priority=priority,  # type: ignore[arg-type]
                summary=summary,
                suggestion=suggestion,
            ),
            provider_used="test_harness",
            model_used="mimo-v2.6-flash",
            tool_calls=calls,
        )

    return _fake_ai


def test_01_notify_success_no_duplicate_on_reanalyze_and_manual_retry(
    app_client: tuple[TestClient, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """验证高优通知发送成功后，无论重新分析还是手动重试都绝不重复发送。

    @param app_client: tuple[TestClient, str] 测试客户端与 Mock 服务地址
    @param monkeypatch: pytest.MonkeyPatch 替换器
    @returns: None
    @route: tests://test_01_notify_success_no_duplicate_on_reanalyze_and_manual_retry
    @throws: AssertionError 任意断言不满足时抛出
    """
    client, mock_url = app_client
    monkeypatch.setattr(
        "app.services.ticket_service.analyze_ticket_with_ai",
        _make_mock_ai_fn("支付与退款", "高", "订单 A1002 核实存在两笔扣款", "核实后按售后流程处理", "A1002"),
    )

    resp = client.post(
        "/api/tickets",
        headers={"X-Idempotency-Key": "idem-case-01"},
        json={
            "customer_name": "张三",
            "customer_email": "zhangsan@example.com",
            "order_id": "A1002",
            "description": "订单 A1002 被扣款两次，请核实",
        },
    )
    assert resp.status_code == 201
    ticket_no = resp.json()["ticket_no"]

    # 确认 Mock 恰好收到 1 条且包含 5 要素
    msgs_1 = httpx.get(f"{mock_url}/messages", timeout=5.0).json()
    assert msgs_1["count"] == 1
    text = msgs_1["messages"][0]["content"]
    assert ticket_no in text
    assert "高" in text
    assert "售后组" in text
    assert "林悦" in text

    # 重新分析：仍为高优，但不得重复发送
    re_resp = client.post(f"/api/admin/tickets/{ticket_no}/reanalyze")
    assert re_resp.status_code == 200
    assert re_resp.json()["notify_status"] == "success"
    msgs_2 = httpx.get(f"{mock_url}/messages", timeout=5.0).json()
    assert msgs_2["count"] == 1

    # 手动重试：必须被 HTTP 409 明确拦截，且 Mock 条数保持为 1
    retry_resp = client.post(f"/api/admin/tickets/{ticket_no}/retry-notify")
    assert retry_resp.status_code == 409
    msgs_3 = httpx.get(f"{mock_url}/messages", timeout=5.0).json()
    assert msgs_3["count"] == 1


def test_02_notify_fail_then_manual_retry_succeeds(
    app_client: tuple[TestClient, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """验证 Mock 返回 fail（HTTP 500）时记录失败原因，切回 ok 手动重试后恰好新增 1 条。

    @param app_client: tuple[TestClient, str] 测试客户端与 Mock 服务地址
    @param monkeypatch: pytest.MonkeyPatch 替换器
    @returns: None
    @route: tests://test_02_notify_fail_then_manual_retry_succeeds
    @throws: AssertionError 断言失败时抛出
    """
    client, mock_url = app_client
    httpx.post(f"{mock_url}/mode", json={"mode": "fail"}, timeout=5.0)

    monkeypatch.setattr(
        "app.services.ticket_service.analyze_ticket_with_ai",
        _make_mock_ai_fn("支付与退款", "高", "订单 A1002 重复扣款", "核实后人工处理", "A1002"),
    )

    resp = client.post(
        "/api/tickets",
        json={
            "customer_name": "李四",
            "customer_email": "lisi@example.com",
            "order_id": "",
            "description": "订单 A1002 被扣款两次",
        },
    )
    assert resp.status_code == 201
    ticket_no = resp.json()["ticket_no"]

    detail_fail = client.get(f"/api/admin/tickets/{ticket_no}").json()
    assert detail_fail["notify_status"] == "failed"
    assert "500" in detail_fail["notify_error"]
    assert httpx.get(f"{mock_url}/messages", timeout=5.0).json()["count"] == 0

    # 切回正常模式并手动重试
    httpx.post(f"{mock_url}/mode", json={"mode": "ok"}, timeout=5.0)
    retry_resp = client.post(f"/api/admin/tickets/{ticket_no}/retry-notify")
    assert retry_resp.status_code == 200
    assert retry_resp.json()["notify_status"] == "success"
    assert httpx.get(f"{mock_url}/messages", timeout=5.0).json()["count"] == 1


def test_03_notify_timeout_marks_unknown_and_no_auto_retry(
    app_client: tuple[TestClient, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """验证 Mock 在 timeout 模式下（先保存再延迟返回），后端超时记录为 unknown 且不自动重发。

    @param app_client: tuple[TestClient, str] 测试客户端与 Mock 服务地址
    @param monkeypatch: pytest.MonkeyPatch 替换器
    @returns: None
    @route: tests://test_03_notify_timeout_marks_unknown_and_no_auto_retry
    @throws: AssertionError 断言失败时抛出
    """
    client, mock_url = app_client
    httpx.post(f"{mock_url}/mode", json={"mode": "timeout"}, timeout=5.0)

    monkeypatch.setattr(
        "app.services.ticket_service.analyze_ticket_with_ai",
        _make_mock_ai_fn("支付与退款", "高", "订单 A1002 超时通知验证", "售后核实", "A1002"),
    )

    started = time.perf_counter()
    resp = client.post(
        "/api/tickets",
        json={
            "customer_name": "王五",
            "customer_email": "wangwu@example.com",
            "order_id": "A1002",
            "description": "订单 A1002 被扣款两次",
        },
    )
    elapsed = time.perf_counter() - started
    assert resp.status_code == 201
    # 后端必须在超时阈值附近快速返回，绝不能死等 30 秒
    assert elapsed < 2.3

    ticket_no = resp.json()["ticket_no"]
    detail = client.get(f"/api/admin/tickets/{ticket_no}").json()
    assert detail["notify_status"] == "unknown"
    assert "结果未知" in detail["notify_error"]
    assert len(detail["notifications"]) == 1

    # Mock 端因先保存后延迟，此时消息应已保存且只有 1 条（证明未自动重发）
    time.sleep(1.8)
    msgs = httpx.get(f"{mock_url}/messages", timeout=5.0).json()
    assert msgs["count"] == 1


def test_04_public_lookup_privacy_and_wrong_email_rejected(
    app_client: tuple[TestClient, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """验证正确编号 + 错误邮箱拦截（404），以及正确邮箱返回值物理剥离所有内部 AI/工具/通知字段。

    @param app_client: tuple[TestClient, str] 测试客户端与 Mock 服务地址
    @param monkeypatch: pytest.MonkeyPatch 替换器
    @returns: None
    @route: tests://test_04_public_lookup_privacy_and_wrong_email_rejected
    @throws: AssertionError 断言失败时抛出
    """
    client, _ = app_client
    monkeypatch.setattr(
        "app.services.ticket_service.analyze_ticket_with_ai",
        _make_mock_ai_fn("其他", "低", "产品优惠咨询", "按官方公开定价说明回复，不得编造折扣"),
    )

    create_resp = client.post(
        "/api/tickets",
        json={
            "customer_name": "赵六",
            "customer_email": "zhaoliu@example.com",
            "order_id": "",
            "description": "批量采购有优惠吗？",
        },
    )
    assert create_resp.status_code == 201
    ticket_no = create_resp.json()["ticket_no"]

    # 管理员填写公开回复与改状态
    patch_resp = client.patch(
        f"/api/admin/tickets/{ticket_no}",
        json={"status": "处理中", "public_reply": "您好，企业批量采购请提供数量以便报价。"},
    )
    assert patch_resp.status_code == 200

    # 正确编号 + 错误邮箱 -> 404
    bad_lookup = client.post(
        "/api/tickets/lookup",
        json={"ticket_no": ticket_no, "email": "attacker@other.com"},
    )
    assert bad_lookup.status_code == 404

    # 正确编号 + 正确邮箱（含大小写归一化）-> 成功且严禁透出任何内部字段
    good_lookup = client.post(
        "/api/tickets/lookup",
        json={"ticket_no": ticket_no, "email": "ZhaoLiu@Example.com"},
    )
    assert good_lookup.status_code == 200
    body = good_lookup.json()
    assert body["status"] == "处理中"
    assert "企业批量采购" in body["public_reply"]
    for forbidden in (
        "ai_category",
        "ai_priority",
        "ai_summary",
        "ai_suggestion",
        "department",
        "assignee",
        "tool_calls",
        "notifications",
    ):
        assert forbidden not in body


def test_05_idempotency_double_click_vs_same_content_new_ticket(
    app_client: tuple[TestClient, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """验证相同 X-Idempotency-Key 防连点只建 1 单，而换新键提交相同内容正常建第 2 单。

    @param app_client: tuple[TestClient, str] 测试客户端与 Mock 服务地址
    @param monkeypatch: pytest.MonkeyPatch 替换器
    @returns: None
    @route: tests://test_05_idempotency_double_click_vs_same_content_new_ticket
    @throws: AssertionError 断言失败时抛出
    """
    client, _ = app_client
    monkeypatch.setattr(
        "app.services.ticket_service.analyze_ticket_with_ai",
        _make_mock_ai_fn("其他", "低", "普通咨询", "标准回复"),
    )

    payload = {
        "customer_name": "周七",
        "customer_email": "zhouqi@example.com",
        "order_id": "",
        "description": "批量采购有优惠吗？",
    }
    r1 = client.post("/api/tickets", headers={"X-Idempotency-Key": "same-click-uuid"}, json=payload)
    r2 = client.post("/api/tickets", headers={"X-Idempotency-Key": "same-click-uuid"}, json=payload)
    assert r1.status_code == 201 and r2.status_code == 201
    assert r1.json()["ticket_no"] == r2.json()["ticket_no"]

    # 内容完全相同但为新的提交意图（新幂等键）-> 必须正常建第 2 张工单
    r3 = client.post("/api/tickets", headers={"X-Idempotency-Key": "new-submit-uuid"}, json=payload)
    assert r3.status_code == 201
    assert r3.json()["ticket_no"] != r1.json()["ticket_no"]

    all_tickets = client.get("/api/admin/tickets").json()
    assert len(all_tickets) == 2


def test_06_order_tools_readonly_baseline_and_missing_order(app_client: tuple[TestClient, str]) -> None:
    """验证只读工具 query_order 与 query_payment 对 A1001、A1002、A9999 的精确返回。

    @param app_client: tuple[TestClient, str] 测试客户端与 Mock 服务地址
    @returns: None
    @route: tests://test_06_order_tools_readonly_baseline_and_missing_order
    @throws: AssertionError 断言失败时抛出
    """
    _client, _ = app_client
    with SessionLocal() as db:
        o1 = query_order(db, "a1001")
        p1 = query_payment(db, "A1001")
        assert o1["found"] is True and o1["status"] == "已发货"
        assert p1["found"] is True and p1["payment_count"] == 1 and p1["total_amount_yuan"] == 199.0

        o2 = query_order(db, "A1002")
        p2 = query_payment(db, "A1002")
        assert o2["found"] is True and o2["status"] == "待发货"
        assert p2["found"] is True and p2["payment_count"] == 2 and p2["total_amount_yuan"] == 598.0

        o9 = query_order(db, "A9999")
        p9 = query_payment(db, "A9999")
        assert o9["found"] is False and "不存在" in o9["message"]
        assert p9["found"] is False and "不存在" in p9["message"]


def test_07_model_offline_persists_ticket_then_reanalyze_recovers(
    app_client: tuple[TestClient, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """验证模型断线时原工单依然持久化保存并展示分析失败，恢复后重分析成功且调用工具。

    @param app_client: tuple[TestClient, str] 测试客户端与 Mock 服务地址
    @param monkeypatch: pytest.MonkeyPatch 替换器
    @returns: None
    @route: tests://test_07_model_offline_persists_ticket_then_reanalyze_recovers
    @throws: AssertionError 断言失败时抛出
    """
    client, _ = app_client

    async def _broken_ai(*_args, **_kwargs):
        raise AIAnalysisError("连接 http://127.0.0.1:1/v1 失败: Connection refused")

    monkeypatch.setattr("app.services.ticket_service.analyze_ticket_with_ai", _broken_ai)

    resp = client.post(
        "/api/tickets",
        json={
            "customer_name": "孙八",
            "customer_email": "sunba@example.com",
            "order_id": "A1001",
            "description": "订单 A1001 什么时候到？",
        },
    )
    assert resp.status_code == 201
    ticket_no = resp.json()["ticket_no"]

    failed_detail = client.get(f"/api/admin/tickets/{ticket_no}").json()
    assert failed_detail["analysis_status"] == "failed"
    assert "Connection refused" in failed_detail["analysis_error"]

    # 恢复模型连通并重新分析
    monkeypatch.setattr(
        "app.services.ticket_service.analyze_ticket_with_ai",
        _make_mock_ai_fn("其他", "中", "订单 A1001 物流进度查询", "已查询订单 A1001 状态为已发货", "A1001"),
    )
    ok_detail = client.post(f"/api/admin/tickets/{ticket_no}/reanalyze").json()
    assert ok_detail["analysis_status"] == "success"
    assert ok_detail["department"] == "客服组"
    assert ok_detail["ai_priority"] == "中"
    assert ok_detail["notify_status"] == "not_required"
    assert len(ok_detail["tool_calls"]) == 1


def test_08_testdata_seed_and_reset_baseline(app_client: tuple[TestClient, str]) -> None:
    """验证一键灌入扩展仿真数据与一键重置恢复纯净基线功能。

    @param app_client: tuple[TestClient, str] 测试客户端与 Mock 服务地址
    @returns: None
    @route: tests://test_08_testdata_seed_and_reset_baseline
    @throws: AssertionError 断言失败时抛出
    """
    client, _ = app_client
    seed_resp = client.post("/api/admin/testdata/seed")
    assert seed_resp.status_code == 200
    seed_data = seed_resp.json()
    assert seed_data["orders_count"] >= 14
    assert seed_data["tickets_count"] >= 8

    reset_resp = client.post("/api/admin/testdata/reset")
    assert reset_resp.status_code == 200
    reset_data = reset_resp.json()
    assert reset_data["orders_count"] == 2
    assert reset_data["tickets_count"] == 0


def test_09_admin_department_ai_reason_and_progress(
    app_client: tuple[TestClient, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """验证 ai_reason 落库、管理员修改部门以及用户/管理端进度查询接口脱敏隔离。

    @param app_client: tuple[TestClient, str] 测试客户端与 Mock 服务地址
    @param monkeypatch: pytest.MonkeyPatch 替换器
    @returns: None
    @route: tests://test_09_admin_department_ai_reason_and_progress
    @throws: AssertionError 断言失败时抛出
    """
    client, _ = app_client
    monkeypatch.setattr(
        "app.services.ticket_service.analyze_ticket_with_ai",
        _make_mock_ai_fn("技术问题", "中", "导出报表超时", "需人工核实复现环境"),
    )

    resp = client.post(
        "/api/tickets",
        headers={"X-Idempotency-Key": "idem-progress-09"},
        json={
            "customer_name": "测试进度",
            "customer_email": "prog@example.com",
            "order_id": "",
            "description": "导出报表有时报超时，不确定原因",
        },
    )
    assert resp.status_code == 201
    ticket_no = resp.json()["ticket_no"]

    # 1. 公共进度查询必须脱敏且不含工具名称或错误细节
    pub_prog = client.get("/api/tickets/progress/idem-progress-09")
    assert pub_prog.status_code == 200
    pub_data = pub_prog.json()
    assert pub_data["done"] is True
    assert pub_data["progress_percent"] == 100
    assert pub_data["active_tool"] == ""

    # 2. 管理端详情含非空 ai_reason，且支持调整部门与负责人
    det = client.get(f"/api/admin/tickets/{ticket_no}").json()
    assert det["ai_reason"]
    patch_resp = client.patch(
        f"/api/admin/tickets/{ticket_no}",
        json={"department": "客服组", "assignee": "周明"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["department"] == "客服组"
    assert patch_resp.json()["assignee"] == "周明"

    # 3. 管理端重新分析进度接口可查且包含完成状态
    re_resp = client.post(f"/api/admin/tickets/{ticket_no}/reanalyze")
    assert re_resp.status_code == 200
    adm_prog = client.get(f"/api/admin/tickets/{ticket_no}/progress")
    assert adm_prog.status_code == 200
    assert adm_prog.json()["done"] is True


def test_10_mock_feishu_ui_dashboard_and_contract(app_client: tuple[TestClient, str]) -> None:
    """验证独立飞书 Mock 服务根路径监控 UI 可访问且原验收 JSON 接口契约完好。

    @param app_client: tuple[TestClient, str] 测试客户端与 Mock 服务地址
    @returns: None
    @route: tests://test_10_mock_feishu_ui_dashboard_and_contract
    @throws: AssertionError 断言失败时抛出
    """
    _client, mock_url = app_client
    dash = httpx.get(f"{mock_url}/", timeout=5.0)
    assert dash.status_code == 200
    assert "Feishu Webhook Mock" in dash.text

    hook = httpx.post(
        f"{mock_url}/webhook",
        json={"msg_type": "text", "content": {"text": "UI 监控联调测试告警"}},
        timeout=5.0,
    )
    assert hook.status_code == 200
    assert hook.json() == {"code": 0, "msg": "success"}
    msgs = httpx.get(f"{mock_url}/messages", timeout=5.0).json()
    assert msgs["count"] == 1
    assert "UI 监控联调测试告警" in msgs["messages"][0]["content"]


def test_11_dynamic_ollama_models_endpoint(
    app_client: tuple[TestClient, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """验证动态 Ollama 模型列表接口与自定义模型名配置切换（绝非硬编码固定列表）。

    @param app_client: tuple[TestClient, str] 测试客户端与 Mock 服务地址
    @param monkeypatch: pytest.MonkeyPatch 替换器
    @returns: None
    @route: tests://test_11_dynamic_ollama_models_endpoint
    @throws: AssertionError 断言失败时抛出
    """
    client, _ = app_client

    async def _fake_list_ollama(timeout_sec: float = 2.5):
        from app.config import runtime_ai_config

        models = ["llama3.2:latest", "qwen2.5:7b", "bge-m3:latest"]
        runtime_ai_config.set_detected_ollama_models(models)
        return {
            "reachable": True,
            "models": models,
            "chat_models": ["llama3.2:latest", "qwen2.5:7b"],
            "detail": "已发现 3 个本机模型",
        }

    monkeypatch.setattr("app.routers.admin_tickets.list_ollama_models", _fake_list_ollama)

    models_resp = client.get("/api/admin/ollama/models")
    assert models_resp.status_code == 200
    assert models_resp.json()["models"] == ["llama3.2:latest", "qwen2.5:7b", "bge-m3:latest"]

    cfg_resp = client.get("/api/admin/ai-config")
    assert cfg_resp.status_code == 200
    avail = cfg_resp.json()["available_ollama_models"]
    assert "llama3.2:latest" in avail and "qwen2.5:7b" in avail

    upd_resp = client.put("/api/admin/ai-config", json={"ollama_model": "custom-model:latest"})
    assert upd_resp.status_code == 200
    assert upd_resp.json()["ollama_model"] == "custom-model:latest"
    assert "custom-model:latest" in upd_resp.json()["available_ollama_models"]
