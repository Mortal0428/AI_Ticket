"""真实大模型分析编排服务（OpenAI 兼容 API + Tool Calling + 连通性探测）。

严禁使用写死关键词逻辑替代真实大模型分析；
模型不可达、缺密钥或多次格式校验失败时抛出明确异常并保留原始工单。
"""

import json
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import httpx
from openai import AsyncOpenAI
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.config import ResolvedModelEndpoint, runtime_ai_config, settings
from app.schemas import AIAnalysisStructuredOutput, ProbeChannelResult
from app.services.order_tools import TOOL_DEFINITIONS, execute_tool_call
from app.services.progress_tracker import progress_tracker

SYSTEM_PROMPT = """你是企业级智能工单系统的 AI 分诊助手。你必须严格依据客户输入以及只读工具（query_order、query_payment）的真实返回结果进行分析，严禁任何猜测或编造。

【固定输出枚举】
1. category（必须严格三选一）：
   - "技术问题"
   - "支付与退款"
   - "其他"
2. priority（必须严格三选一）：
   - "高"：仅限以下两类情况：
     (a) 大范围系统故障（影响多个用户/全站/批量服务不可用）；
     (b) 经 query_payment 工具真实核实后确认存在 2 笔及以上成功扣款（重复扣款）。
   - "中"：包括：
     (a) 普通物流与发货进度查询（归入"其他"类别）；
     (b) 信息不足、无法确认具体原因的情况（禁止臆断为高优先级，并在 suggestion 中明确注明“需人工核实”）；
     (c) 客户声称重复扣款，但调用 query_payment 后核实只有 1 笔成功支付或订单不存在（不得判为高优先级，应在 suggestion 中明确注明“需人工核实”）；
     (d) 其余未列明情形默认判为"中"。
   - "低"：普通产品咨询、售前优惠/报价咨询、开票政策咨询等（归入"其他"类别，严禁编造具体价格或折扣）。

【强制工具调用规范】
1. 无论是独立“订单号”字段还是问题描述文本中出现订单号（如 A1001、A1002、A9999），只要涉及订单、物流、发货、支付、扣款或退款，必须先调用 query_order 和/或 query_payment 核实真实数据后再下结论。
2. 涉及扣款/多扣钱/重复支付时，必须调用 query_payment 核实实际成功支付笔数。
3. 若问题涉及订单/物流/扣款但未提供任何订单号，请在 suggestion 中注明“需向客户索取订单号”且不得判高优先级。
4. 若工具返回“订单不存在”，必须如实说明订单不存在，严禁编造订单状态、金额或支付记录。
5. 严禁在 suggestion 或 summary 中声称“已为您退款”或“已完成退款”，你只能建议“由售后人员核实后按流程处理”。

【输出格式要求】
完成所有必要的工具查询后，最终回复必须是一个纯 JSON 对象（不要使用 Emoji，不要包含多余解释），格式如下：
{
  "category": "技术问题 | 支付与退款 | 其他",
  "priority": "高 | 中 | 低",
  "reason": "80字以内的分类与定级依据，明确写出为何归入该类别及该优先级（如引用工具核实的支付笔数或信息完整度）",
  "summary": "50字以内的客观问题摘要",
  "suggestion": "结合工具核实结果的清晰处理建议"
}"""


@dataclass
class RecordedToolCall:
    """单次工具调用记录快照。"""

    tool_name: str
    arguments_json: str
    result_json: str
    duration_ms: int


@dataclass
class AIAnalysisOutcome:
    """单次 AI 分析成功结果与关联轨迹。"""

    output: AIAnalysisStructuredOutput
    provider_used: str
    model_used: str
    tool_calls: list[RecordedToolCall]


class AIAnalysisError(Exception):
    """大模型不可达、鉴权失败或输出持续不合法时抛出的领域异常。"""

    pass


def _extract_json_payload(raw_text: str) -> dict[str, Any]:
    """从大模型原始回复文本中剥离思考标签与 Markdown 围栏并解析为 JSON 字典。

    @param raw_text: str 大模型返回的原始文本内容
    @returns: dict[str, Any] 解析得到的 JSON 对象
    @route: internal://backend/app/services/ai_service.py/_extract_json_payload
    @throws: ValueError 当文本中不包含合法 JSON 对象时抛出异常
    """
    cleaned = re.sub(r"<think>.*?</think>", "", raw_text or "", flags=re.DOTALL).strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    else:
        brace_match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if brace_match:
            cleaned = brace_match.group(0).strip()

    parsed = json.loads(cleaned)
    if not isinstance(parsed, dict):
        raise ValueError("模型输出 JSON 根结构不是对象")
    return parsed


def _build_user_prompt(
    customer_name: str,
    customer_email: str,
    submitted_order_id: str,
    description: str,
) -> str:
    """组装传入大模型的工单上下文信息。

    @param customer_name: str 客户姓名
    @param customer_email: str 客户邮箱
    @param submitted_order_id: str 客户单独填写的可选订单号
    @param description: str 客户问题描述正文
    @returns: str 结构化用户提示词
    @route: internal://backend/app/services/ai_service.py/_build_user_prompt
    @throws: 无异常
    """
    order_text = submitted_order_id.strip() if submitted_order_id.strip() else "（未在独立输入框填写，请检查问题描述中是否提及订单号）"
    return (
        f"客户姓名：{customer_name}\n"
        f"客户邮箱：{customer_email}\n"
        f"独立订单号字段：{order_text}\n"
        f"问题描述正文：{description}\n\n"
        "请根据上述信息判断是否需要调用 query_order / query_payment 工具核实订单或支付记录，最后严格输出 JSON 结果。"
    )


async def _run_single_endpoint(
    db: Session,
    endpoint: ResolvedModelEndpoint,
    user_prompt: str,
    progress_key: str | None = None,
) -> AIAnalysisOutcome:
    """面向单个 OpenAI 兼容模型端点执行多轮 Tool Calling 与结构化解析。

    @param db: Session SQLAlchemy 数据库会话（供工具只读查询使用）
    @param endpoint: ResolvedModelEndpoint 目标模型端点配置
    @param user_prompt: str 组装好的工单上下文提示词
    @param progress_key: str | None 可选实时进度追踪键
    @returns: AIAnalysisOutcome 结构化分析结论与工具调用列表
    @route: internal://backend/app/services/ai_service.py/_run_single_endpoint
    @throws: AIAnalysisError 当端点未配置密钥、网络断线或输出持续不合法时抛出
    """
    if endpoint.profile != "ollama" and endpoint.profile != "ollama_fallback" and not endpoint.api_key:
        raise AIAnalysisError(f"模型通道 [{endpoint.profile}] 未配置有效的 MODEL_API_KEY / MIMO_API_KEY")

    progress_tracker.advance_stage(
        progress_key,
        stage="connecting_llm",
        stage_label=f"正在调用模型 {endpoint.model_name} 进行意图与优先级研判",
        min_pct=18,
        max_pct=45,
    )

    client = AsyncOpenAI(
        base_url=endpoint.base_url,
        api_key=endpoint.api_key or "ollama",
        timeout=35.0,
        max_retries=0,
    )

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]
    recorded_tools: list[RecordedToolCall] = []
    repair_attempted = False

    try:
        for _step in range(6):
            completion = await client.chat.completions.create(
                model=endpoint.model_name,
                messages=messages,  # type: ignore[arg-type]
                tools=TOOL_DEFINITIONS,  # type: ignore[arg-type]
                tool_choice="auto",
                temperature=0.1,
            )
            choice = completion.choices[0]
            msg = choice.message

            if msg.tool_calls:
                assistant_msg: dict[str, Any] = {
                    "role": "assistant",
                    "content": msg.content or "",
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.function.name,
                                "arguments": tc.function.arguments,
                            },
                        }
                        for tc in msg.tool_calls
                    ],
                }
                messages.append(assistant_msg)

                for tc in msg.tool_calls:
                    progress_tracker.advance_stage(
                        progress_key,
                        stage="tool_calling",
                        stage_label=f"正在执行只读核实工具 {tc.function.name}",
                        min_pct=48,
                        max_pct=74,
                        active_tool=tc.function.name,
                    )
                    parsed_args, tool_result, duration_ms = execute_tool_call(
                        db, tc.function.name, tc.function.arguments
                    )
                    args_str = json.dumps(parsed_args, ensure_ascii=False)
                    res_str = json.dumps(tool_result, ensure_ascii=False)
                    recorded_tools.append(
                        RecordedToolCall(
                            tool_name=tc.function.name,
                            arguments_json=args_str,
                            result_json=res_str,
                            duration_ms=duration_ms,
                        )
                    )
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "content": res_str,
                        }
                    )
                progress_tracker.advance_stage(
                    progress_key,
                    stage="synthesizing",
                    stage_label="工具数据核实完成，正在生成分诊结论与处理建议",
                    min_pct=75,
                    max_pct=88,
                )
                continue

            raw_content = (msg.content or "").strip()
            try:
                parsed_json = _extract_json_payload(raw_content)
                structured = AIAnalysisStructuredOutput.model_validate(parsed_json)
                return AIAnalysisOutcome(
                    output=structured,
                    provider_used=endpoint.profile,
                    model_used=endpoint.model_name,
                    tool_calls=recorded_tools,
                )
            except (json.JSONDecodeError, ValidationError, ValueError) as parse_exc:
                if not repair_attempted:
                    repair_attempted = True
                    messages.append({"role": "assistant", "content": raw_content})
                    messages.append(
                        {
                            "role": "user",
                            "content": (
                                f"你的输出不符合 JSON 契约（错误：{parse_exc}）。"
                                "请立即仅输出合法 JSON，category 只能为 技术问题/支付与退款/其他，priority 只能为 高/中/低。"
                            ),
                        }
                    )
                    continue
                raise AIAnalysisError(f"模型输出结构化校验失败: {parse_exc}") from parse_exc

        raise AIAnalysisError("模型工具调用轮次超过上限，未能收敛生成最终分析结论")
    except AIAnalysisError:
        raise
    except Exception as exc:
        raise AIAnalysisError(f"调用模型 [{endpoint.model_name} @ {endpoint.base_url}] 失败: {exc}") from exc
    finally:
        await client.close()


async def analyze_ticket_with_ai(
    db: Session,
    customer_name: str,
    customer_email: str,
    submitted_order_id: str,
    description: str,
    progress_key: str | None = None,
) -> AIAnalysisOutcome:
    """分析工单并按开关策略决定是否启用 Ollama 兜底（默认严格模式不兜底）。

    @param db: Session SQLAlchemy 数据库会话
    @param customer_name: str 客户姓名
    @param customer_email: str 客户邮箱
    @param submitted_order_id: str 客户独立填写的订单号
    @param description: str 问题描述文本
    @param progress_key: str | None 可选进度追踪键
    @returns: AIAnalysisOutcome 模型分析结果及工具调用记录
    @route: internal://backend/app/services/ai_service.py/analyze_ticket_with_ai
    @throws: AIAnalysisError 当主模型失败且未开启兜底（或兜底同样失败）时抛出异常
    """
    user_prompt = _build_user_prompt(customer_name, customer_email, submitted_order_id, description)
    primary = runtime_ai_config.resolve_primary_endpoint()

    try:
        return await _run_single_endpoint(db, primary, user_prompt, progress_key=progress_key)
    except AIAnalysisError as primary_err:
        if runtime_ai_config.enable_ollama_fallback and primary.profile != "ollama":
            fallback = runtime_ai_config.resolve_ollama_endpoint()
            try:
                return await _run_single_endpoint(db, fallback, user_prompt, progress_key=progress_key)
            except AIAnalysisError as fallback_err:
                raise AIAnalysisError(
                    f"主通道失败（{primary_err}），Ollama 兜底也失败（{fallback_err}）"
                ) from fallback_err
        raise


async def _probe_openai_chat_endpoint(channel_name: str, base_url: str, api_key: str, model_name: str) -> ProbeChannelResult:
    """使用轻量请求探测 OpenAI 兼容聊天通道连通性，不返回任何密钥。

    @param channel_name: str 通道展示名称
    @param base_url: str 接口根路径
    @param api_key: str 接口访问密钥
    @param model_name: str 目标模型名
    @returns: ProbeChannelResult 单通道连通性探测结果
    @route: internal://backend/app/services/ai_service.py/_probe_openai_chat_endpoint
    @throws: 无异常（所有连接失败均收敛进 reachable=False）
    """
    if not api_key:
        return ProbeChannelResult(
            channel=channel_name,
            model=model_name,
            reachable=False,
            latency_ms=0,
            detail="未配置对应 API 密钥",
        )
    started = time.perf_counter()
    client = AsyncOpenAI(base_url=base_url, api_key=api_key, timeout=10.0, max_retries=0)
    try:
        resp = await client.chat.completions.create(
            model=model_name,
            messages=[{"role": "user", "content": "ping"}],
            max_tokens=8,
        )
        latency = int((time.perf_counter() - started) * 1000)
        actual = getattr(resp, "model", model_name) or model_name
        return ProbeChannelResult(
            channel=channel_name,
            model=actual,
            reachable=True,
            latency_ms=latency,
            detail="连通正常",
        )
    except Exception as exc:
        latency = int((time.perf_counter() - started) * 1000)
        return ProbeChannelResult(
            channel=channel_name,
            model=model_name,
            reachable=False,
            latency_ms=latency,
            detail=f"连接失败: {type(exc).__name__}",
        )
    finally:
        await client.close()


async def list_ollama_models(timeout_sec: float = 2.5) -> dict[str, Any]:
    """实时查询当前宿主机 Ollama 已安装的全部模型列表（优先排序对话模型并更新缓存）。

    @param timeout_sec: float 请求超时秒数，默认 2.5 秒防止阻塞配置加载
    @returns: dict[str, Any] 包含 reachable、models（全部模型）、chat_models（对话模型）与 detail 的字典
    @route: internal://backend/app/services/ai_service.py/list_ollama_models
    @throws: 无异常（网络不可达时返回 reachable=False）
    """
    base_root = settings.OLLAMA_BASE_URL.rstrip("/")
    if base_root.endswith("/v1"):
        base_root = base_root[:-3]
    tags_url = f"{base_root}/api/tags"

    try:
        async with httpx.AsyncClient(timeout=timeout_sec) as client:
            resp = await client.get(tags_url)
            if resp.status_code != 200:
                return {
                    "reachable": False,
                    "models": [],
                    "chat_models": [],
                    "detail": f"Ollama 返回 HTTP {resp.status_code}",
                }
            data = resp.json()
            raw_names = [str(item.get("name", "")).strip() for item in data.get("models", []) if item.get("name")]
            chat_models = [m for m in raw_names if not any(k in m.lower() for k in ("embed", "bge-"))]
            embed_models = [m for m in raw_names if any(k in m.lower() for k in ("embed", "bge-"))]
            sorted_models = [*chat_models, *embed_models]
            runtime_ai_config.set_detected_ollama_models(sorted_models)
            return {
                "reachable": True,
                "models": sorted_models,
                "chat_models": chat_models,
                "detail": f"已发现 {len(sorted_models)} 个本机模型",
            }
    except Exception as exc:
        return {
            "reachable": False,
            "models": [],
            "chat_models": [],
            "detail": f"未能连接 Ollama: {type(exc).__name__}",
        }


async def _probe_ollama_endpoint() -> ProbeChannelResult:
    """探测本机或宿主机 Ollama 服务连通性并读取已加载模型清单。

    @param: 无
    @returns: ProbeChannelResult Ollama 探测结果与本地模型列表
    @route: internal://backend/app/services/ai_service.py/_probe_ollama_endpoint
    @throws: 无异常（失败信息安全封装在 detail 中）
    """
    started = time.perf_counter()
    res = await list_ollama_models(timeout_sec=5.0)
    latency = int((time.perf_counter() - started) * 1000)
    if res["reachable"]:
        models = list(res["models"])
        return ProbeChannelResult(
            channel="ollama_local",
            model=runtime_ai_config.ollama_model,
            reachable=True,
            latency_ms=latency,
            detail=f"连通正常，检测到 {len(models)} 个本地模型",
            detected_models=models,
        )
    return ProbeChannelResult(
        channel="ollama_local",
        model=runtime_ai_config.ollama_model,
        reachable=False,
        latency_ms=latency,
        detail=str(res["detail"]),
    )


async def probe_all_channels() -> dict[str, Any]:
    """统一探测当前环境默认模型、小米 MiMo Flash/Pro 与本地 Ollama 的连通性。

    @param: 无
    @returns: dict[str, Any] 包含检查时间与各通道结果列表的脱敏报告
    @route: internal://backend/app/services/ai_service.py/probe_all_channels
    @throws: 无异常
    """
    channels = [
        await _probe_openai_chat_endpoint(
            "env_default",
            settings.MODEL_BASE_URL,
            settings.MODEL_API_KEY or settings.MIMO_API_KEY,
            settings.MODEL_NAME,
        ),
        await _probe_openai_chat_endpoint(
            "mimo_flash",
            settings.MIMO_BASE_URL,
            settings.MIMO_API_KEY,
            "mimo-v2.6-flash",
        ),
        await _probe_openai_chat_endpoint(
            "mimo_pro",
            settings.MIMO_BASE_URL,
            settings.MIMO_API_KEY,
            "mimo-v2.6-pro",
        ),
        await _probe_ollama_endpoint(),
    ]
    return {
        "checked_at": datetime.now(timezone.utc),
        "channels": channels,
    }
