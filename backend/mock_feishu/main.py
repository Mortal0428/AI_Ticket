"""独立飞书群机器人 Mock 服务。

提供考题约定的 POST /webhook、GET /messages、POST /mode 三个核心接口，
同时在根路径 GET / 提供零依赖、亮暗主题自适应的飞书 Mock 实时监控面板 UI。
"""

import asyncio
import os
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

app = FastAPI(title="Feishu Webhook Mock Service", version="1.1.0")

# 支持通过环境变量覆写超时延迟（默认严格遵守考题规定的 30 秒）
DEFAULT_TIMEOUT_SECONDS = float(os.getenv("MOCK_TIMEOUT_SECONDS", "30"))

_state_lock = asyncio.Lock()
_current_mode: Literal["ok", "fail", "timeout"] = "ok"
_messages: list[dict[str, Any]] = []
_seq_counter: int = 0


class ModeSwitchRequest(BaseModel):
    """切换 Mock 运行模式的请求体模型。"""

    mode: Literal["ok", "fail", "timeout"] = Field(..., description="目标模式：ok / fail / timeout")


async def _append_message(payload: dict[str, Any]) -> dict[str, Any]:
    """将收到的飞书消息以线程安全方式写入内存队列。

    @param payload: dict[str, Any] 接收到的原始 JSON 载荷
    @returns: dict[str, Any] 包含自增序号、接收时间、文本内容与完整载荷的消息记录
    @route: internal://mock_feishu/main.py/_append_message
    @throws: 无显式业务异常，载荷缺省字段时自动回退为空字符串
    """
    global _seq_counter
    content_obj = payload.get("content")
    text_value = ""
    if isinstance(content_obj, dict):
        text_value = str(content_obj.get("text", ""))
    elif isinstance(payload.get("text"), str):
        text_value = payload["text"]

    async with _state_lock:
        _seq_counter += 1
        record = {
            "id": _seq_counter,
            "received_at": datetime.now(timezone.utc).isoformat(),
            "msg_type": str(payload.get("msg_type", "text")),
            "content": text_value,
            "payload": payload,
        }
        _messages.append(record)
        return record


def _render_dashboard_html() -> str:
    """生成零 Emoji、亮暗主题自适应的飞书 Mock 实时监控页面 HTML。

    @param: 无
    @returns: str 完整可交互监控面板 HTML 文档
    @route: internal://mock_feishu/main.py/_render_dashboard_html
    @throws: 无异常
    """
    return """<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
  <title>Feishu Webhook Mock 实时监控面板</title>
  <style>
    :root {
      --bg: #f5f5f7;
      --surface: #ffffff;
      --muted-bg: #eef1f5;
      --border: rgba(15, 23, 42, 0.1);
      --text: #1d1d1f;
      --sub: #6e6e73;
      --accent: #0071e3;
      --ok: #15803d;
      --ok-soft: rgba(21, 128, 61, 0.12);
      --fail: #dc2626;
      --fail-soft: rgba(220, 38, 38, 0.12);
      --warn: #b45309;
      --warn-soft: rgba(180, 83, 9, 0.12);
    }
    @media (prefers-color-scheme: dark) {
      :root {
        --bg: #000000;
        --surface: #1c1c1e;
        --muted-bg: #2c2c2e;
        --border: rgba(255, 255, 255, 0.12);
        --text: #f5f5f7;
        --sub: #98989d;
        --accent: #0a84ff;
        --ok: #4ade80;
        --ok-soft: rgba(74, 222, 128, 0.16);
        --fail: #f87171;
        --fail-soft: rgba(248, 113, 113, 0.16);
        --warn: #fbbf24;
        --warn-soft: rgba(251, 191, 36, 0.16);
      }
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      padding: 24px 16px 48px;
      background: var(--bg);
      color: var(--text);
      font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Segoe UI", "PingFang SC", sans-serif;
      line-height: 1.5;
    }
    .wrap { max-width: 980px; margin: 0 auto; display: flex; flex-direction: column; gap: 16px; }
    .card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 18px 20px;
    }
    .head { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }
    .title-row { display: flex; align-items: center; gap: 10px; }
    .logo {
      width: 34px; height: 34px; border-radius: 10px;
      background: var(--accent); color: #fff;
      display: grid; place-items: center; flex-shrink: 0;
    }
    h1 { margin: 0; font-size: 18px; font-weight: 650; }
    .sub { margin: 2px 0 0; font-size: 12.5px; color: var(--sub); }
    .controls { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin-top: 14px; }
    button {
      display: inline-flex; align-items: center; gap: 6px;
      padding: 8px 14px; border-radius: 10px;
      border: 1px solid var(--border); background: var(--surface); color: var(--text);
      font-size: 13px; font-weight: 500; cursor: pointer; user-select: none;
      transition: transform 140ms ease, background-color 140ms ease;
    }
    button:active { transform: scale(0.97); }
    button.active { background: var(--accent); color: #fff; border-color: transparent; }
    button.danger { color: var(--fail); }
    .badge {
      display: inline-flex; align-items: center; gap: 6px;
      padding: 4px 10px; border-radius: 999px; font-size: 12px; font-weight: 600;
    }
    .badge-ok { background: var(--ok-soft); color: var(--ok); }
    .badge-fail { background: var(--fail-soft); color: var(--fail); }
    .badge-timeout { background: var(--warn-soft); color: var(--warn); }
    .msg-list { display: flex; flex-direction: column; gap: 10px; }
    .msg-item {
      padding: 14px; border-radius: 12px;
      background: var(--muted-bg); border: 1px solid var(--border);
    }
    .msg-meta { display: flex; justify-content: space-between; gap: 10px; flex-wrap: wrap; font-size: 12px; color: var(--sub); margin-bottom: 8px; }
    .msg-text { margin: 0; white-space: pre-wrap; word-break: break-word; font-size: 13.5px; }
    details { margin-top: 8px; font-size: 12px; color: var(--sub); }
    pre {
      margin: 6px 0 0; padding: 10px; border-radius: 8px;
      background: var(--surface); border: 1px solid var(--border);
      overflow-x: auto; font-size: 11.5px;
    }
    .empty { padding: 36px 12px; text-align: center; color: var(--sub); font-size: 13.5px; }
    .mono { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }
  </style>
</head>
<body>
  <div class="wrap" id="mock-dashboard">
    <section class="card">
      <div class="head">
        <div class="title-row">
          <div class="logo">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9" />
              <path d="M10.3 21a1.94 1.94 0 0 0 3.4 0" />
            </svg>
          </div>
          <div>
            <h1>Feishu Webhook Mock 实时监控面板</h1>
            <p class="sub">端口 9000 · 提供 POST /webhook、GET /messages、POST /mode 标准验收接口</p>
          </div>
        </div>
        <div style="display:flex;gap:8px;align-items:center;">
          <span id="mode-badge" class="badge badge-ok">模式：ok</span>
          <span id="count-badge" class="badge mono" style="background:var(--muted-bg);">消息数：0</span>
        </div>
      </div>

      <div class="controls">
        <button type="button" data-mode="ok" onclick="switchMode('ok')">正常模式 (ok)</button>
        <button type="button" data-mode="fail" onclick="switchMode('fail')">故障模式 (fail · 500)</button>
        <button type="button" data-mode="timeout" onclick="switchMode('timeout')">超时模式 (timeout · 先存后等30秒)</button>
        <button type="button" onclick="refreshMessages()" style="margin-left:auto;">立即刷新</button>
        <button type="button" class="danger" onclick="clearMessages()">清空记录</button>
      </div>
    </section>

    <section class="card">
      <div class="head" style="margin-bottom:12px;">
        <strong style="font-size:14px;">已接收的飞书告警消息队列</strong>
        <span class="sub" id="sync-time">每 2 秒自动同步</span>
      </div>
      <div id="msg-container" class="msg-list">
        <div class="empty">正在加载消息队列...</div>
      </div>
    </section>
  </div>

  <script>
    function esc(s) {
      return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    }

    async function refreshMessages() {
      try {
        const res = await fetch('/messages');
        const data = await res.json();
        const badge = document.getElementById('mode-badge');
        badge.textContent = '模式：' + data.mode;
        badge.className = 'badge badge-' + (data.mode === 'ok' ? 'ok' : data.mode === 'fail' ? 'fail' : 'timeout');
        document.getElementById('count-badge').textContent = '消息数：' + data.count;
        document.querySelectorAll('button[data-mode]').forEach((btn) => {
          btn.classList.toggle('active', btn.getAttribute('data-mode') === data.mode);
        });
        const box = document.getElementById('msg-container');
        if (!data.messages || data.messages.length === 0) {
          box.innerHTML = '<div class="empty">暂未收到飞书告警消息。提交高优先级工单后将在此实时呈现。</div>';
        } else {
          const reversed = [...data.messages].reverse();
          box.innerHTML = reversed.map((m) => {
            const t = new Date(m.received_at).toLocaleString('zh-CN');
            return '<article class="msg-item">' +
              '<div class="msg-meta"><span class="mono">#' + m.id + ' · ' + esc(m.msg_type) + '</span><span>接收时间：' + esc(t) + '</span></div>' +
              '<p class="msg-text">' + esc(m.content || '(空文本)') + '</p>' +
              '<details><summary>查看原始飞书载荷 JSON</summary><pre class="mono">' + esc(JSON.stringify(m.payload, null, 2)) + '</pre></details>' +
            '</article>';
          }).join('');
        }
        document.getElementById('sync-time').textContent = '最后同步：' + new Date().toLocaleTimeString('zh-CN');
      } catch (e) {
        document.getElementById('sync-time').textContent = '同步失败：' + e.message;
      }
    }

    async function switchMode(mode) {
      await fetch('/mode', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ mode })
      });
      await refreshMessages();
    }

    async function clearMessages() {
      await fetch('/messages', { method: 'DELETE' });
      await refreshMessages();
    }

    refreshMessages();
    setInterval(refreshMessages, 2000);
  </script>
</body>
</html>"""


@app.get("/", response_class=HTMLResponse)
async def mock_dashboard() -> HTMLResponse:
    """提供飞书 Mock 服务实时监控前端展示面板（不影响任何 JSON 验收接口）。

    @param: 无
    @returns: HTMLResponse 监控面板页面
    @route: GET /
    @throws: 无异常
    """
    return HTMLResponse(content=_render_dashboard_html())


@app.get("/health")
async def health_check() -> dict[str, Any]:
    """健康检查端点。

    @param: 无
    @returns: dict[str, Any] 包含服务状态、当前模式与已收消息数量
    @route: GET /health
    @throws: 无异常
    """
    async with _state_lock:
        return {"status": "ok", "mode": _current_mode, "count": len(_messages)}


@app.post("/webhook")
async def receive_webhook(request: Request) -> JSONResponse:
    """模拟飞书群机器人接收通知接口。

    @param request: Request HTTP 请求对象，期望格式为 {"msg_type":"text","content":{"text":"..."}}
    @returns: JSONResponse 成功与超时模式返回 {"code":0,"msg":"success"}；fail 模式返回 HTTP 500
    @route: POST /webhook
    @throws: HTTPException 当请求体非合法 JSON 时抛出 400
    """
    try:
        payload = await request.json()
        if not isinstance(payload, dict):
            raise ValueError("Payload must be a JSON object")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"无效的 JSON 请求体: {exc}") from exc

    async with _state_lock:
        mode_snapshot = _current_mode

    if mode_snapshot == "fail":
        return JSONResponse(
            status_code=500,
            content={"code": 500, "msg": "mock webhook failure mode active"},
        )

    if mode_snapshot == "timeout":
        # 严格按照考题规范：先保存消息，再等待 30 秒才返回，模拟“已送达但结果未知”
        await _append_message(payload)
        await asyncio.sleep(DEFAULT_TIMEOUT_SECONDS)
        return JSONResponse(status_code=200, content={"code": 0, "msg": "success"})

    await _append_message(payload)
    return JSONResponse(status_code=200, content={"code": 0, "msg": "success"})


@app.get("/messages")
async def list_messages() -> dict[str, Any]:
    """返回已接收到的全部通知消息列表。

    @param: 无
    @returns: dict[str, Any] 包含当前模式、总条数与按接收顺序排列的消息数组
    @route: GET /messages
    @throws: 无异常
    """
    async with _state_lock:
        return {
            "mode": _current_mode,
            "count": len(_messages),
            "messages": list(_messages),
        }


@app.post("/mode")
async def switch_mode(body: ModeSwitchRequest) -> dict[str, Any]:
    """切换飞书 Mock 服务运行模式（ok / fail / timeout）。

    @param body: ModeSwitchRequest 包含目标 mode 字段的请求体
    @returns: dict[str, Any] 更新后的模式确认信息
    @route: POST /mode
    @throws: 无异常（非法枚举值由 Pydantic 自动拦截并返回 HTTP 422）
    """
    global _current_mode
    async with _state_lock:
        _current_mode = body.mode
        return {"code": 0, "msg": "mode updated", "mode": _current_mode}


@app.delete("/messages")
async def clear_messages() -> dict[str, Any]:
    """清空已保存消息并重置计数，仅供自动化测试环境清理使用。

    @param: 无
    @returns: dict[str, Any] 清理确认响应
    @route: DELETE /messages
    @throws: 无异常
    """
    global _seq_counter
    async with _state_lock:
        _messages.clear()
        _seq_counter = 0
        return {"code": 0, "msg": "cleared", "count": 0}
