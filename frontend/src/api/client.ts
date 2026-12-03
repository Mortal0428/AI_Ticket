/**
 * 前后端 API 通信客户端与强类型定义。
 * 严格禁止在此模块中引用或读取任何大模型密钥。
 */

export interface PublicTicket {
  ticket_no: string;
  customer_name: string;
  description: string;
  submitted_order_id: string;
  status: string;
  public_reply: string;
  created_at: string;
  updated_at: string;
}

export interface AnalysisProgress {
  task_key: string;
  stage: string;
  stage_label: string;
  progress_percent: number;
  elapsed_ms: number;
  estimated_total_ms: number;
  active_tool: string;
  done: boolean;
  failed: boolean;
  error_message: string;
}

export interface ToolCallRecord {
  id: number;
  analysis_round: number;
  tool_name: string;
  arguments_json: string;
  result_json: string;
  duration_ms: number;
  created_at: string;
}

export interface NotificationRecord {
  id: number;
  trigger_source: string;
  target_url: string;
  payload_json: string;
  status: 'success' | 'failed' | 'unknown';
  http_status: number | null;
  error_message: string;
  created_at: string;
}

export interface AuditEventRecord {
  id: number;
  event_type: string;
  actor: string;
  detail_json: string;
  created_at: string;
}

export interface DepartmentRouteRule {
  category: string;
  department_name: string;
  default_assignee: string;
}

export interface AdminTicketSummary {
  id: number;
  ticket_no: string;
  customer_name: string;
  customer_email: string;
  description: string;
  submitted_order_id: string;
  status: '待处理' | '处理中' | '已解决';
  department: string;
  assignee: string;
  public_reply: string;
  analysis_status: 'pending' | 'success' | 'failed';
  analysis_error: string;
  ai_category: string;
  ai_priority: string;
  ai_summary: string;
  ai_suggestion: string;
  ai_reason: string;
  ai_provider_used: string;
  ai_model_used: string;
  analysis_round: number;
  notify_status: 'not_required' | 'success' | 'failed' | 'unknown';
  notify_error: string;
  is_seed_data: boolean;
  created_at: string;
  updated_at: string;
}

export interface AdminTicketDetail extends AdminTicketSummary {
  tool_calls: ToolCallRecord[];
  notifications: NotificationRecord[];
  audit_events: AuditEventRecord[];
}

export interface AIConfigSnapshot {
  active_profile: 'env_default' | 'mimo_flash' | 'mimo_pro' | 'ollama';
  ollama_model: string;
  enable_ollama_fallback: boolean;
  env_model_base_url: string;
  env_model_name: string;
  env_key_ready: boolean;
  mimo_key_ready: boolean;
  ollama_base_url: string;
  available_ollama_models: string[];
}

export interface ProbeChannel {
  channel: string;
  model: string;
  reachable: boolean;
  latency_ms: number;
  detail: string;
  detected_models: string[];
}

export interface ConnectivityReport {
  checked_at: string;
  channels: ProbeChannel[];
}

export interface OllamaModelsResult {
  reachable: boolean;
  models: string[];
  chat_models: string[];
  detail: string;
}

/**
 * 生成用于单次前端提交防重复点击的幂等键 UUID。
 *
 * @returns string 随机生成的 UUID 字符串
 * @route internal://frontend/src/api/client.ts/generateIdempotencyKey
 * @throws 无异常
 */
export function generateIdempotencyKey(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  return `idem-${Date.now()}-${Math.random().toString(16).slice(2, 10)}`;
}

/**
 * 统一 HTTP JSON 请求封装，自动解析后端错误消息。
 *
 * @param url 请求路径
 * @param options fetch 原生配置项
 * @returns Promise<T> 反序列化后的响应对象
 * @route internal://frontend/src/api/client.ts/requestJson
 * @throws Error 当 HTTP 状态非 2xx 时抛出含可读中文提示的异常
 */
async function requestJson<T>(url: string, options: RequestInit = {}): Promise<T> {
  const resp = await fetch(url, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(options.headers || {})
    }
  });

  if (!resp.ok) {
    let errText = `请求失败（HTTP ${resp.status}）`;
    try {
      const body = await resp.json();
      if (body && typeof body.detail === 'string') {
        errText = body.detail;
      } else if (body && Array.isArray(body.detail)) {
        errText = body.detail.map((d: { msg?: string }) => d.msg || '').filter(Boolean).join('; ') || errText;
      }
    } catch {
      // 保留默认状态错误描述
    }
    throw new Error(errText);
  }
  return (await resp.json()) as T;
}

/**
 * 用户端：提交新工单（携带单次意图幂等键防连点）。
 *
 * @param payload 姓名、邮箱、可选订单号与问题描述
 * @param idempotencyKey 单次提交防连点 UUID
 * @returns Promise<PublicTicket> 脱敏后的工单公开视图
 * @route POST /api/tickets
 * @throws Error 校验或网络失败时抛出可读异常
 */
export function createPublicTicket(
  payload: { customer_name: string; customer_email: string; order_id: string; description: string },
  idempotencyKey: string
): Promise<PublicTicket> {
  return requestJson<PublicTicket>('/api/tickets', {
    method: 'POST',
    headers: { 'X-Idempotency-Key': idempotencyKey },
    body: JSON.stringify(payload)
  });
}

/**
 * 用户端：轮询提交工单时的脱敏阶段进度。
 *
 * @param taskKey 本次提单幂等键
 * @returns Promise<AnalysisProgress> 脱敏后的进度状态
 * @route GET /api/tickets/progress/{taskKey}
 * @throws Error 网络异常时抛出
 */
export function fetchPublicProgress(taskKey: string): Promise<AnalysisProgress> {
  return requestJson<AnalysisProgress>(`/api/tickets/progress/${encodeURIComponent(taskKey)}`);
}

/**
 * 用户端：凭工单编号与提交邮箱查询工单进度与公开回复。
 *
 * @param ticket_no 工单编号
 * @param email 提交工单时的邮箱
 * @returns Promise<PublicTicket> 脱敏后的工单公开视图
 * @route POST /api/tickets/lookup
 * @throws Error 编号或邮箱不匹配时抛出 404 异常
 */
export function lookupPublicTicket(ticket_no: string, email: string): Promise<PublicTicket> {
  return requestJson<PublicTicket>('/api/tickets/lookup', {
    method: 'POST',
    body: JSON.stringify({ ticket_no, email })
  });
}

/**
 * 管理端：按条件筛选查询工单列表。
 *
 * @param params 可选状态、优先级、类别与关键字筛选参数
 * @returns Promise<AdminTicketSummary[]> 工单列表
 * @route GET /api/admin/tickets
 * @throws Error 请求异常时抛出
 */
export function fetchAdminTickets(params: {
  status?: string;
  priority?: string;
  category?: string;
  keyword?: string;
}): Promise<AdminTicketSummary[]> {
  const qs = new URLSearchParams();
  if (params.status) qs.set('status', params.status);
  if (params.priority) qs.set('priority', params.priority);
  if (params.category) qs.set('category', params.category);
  if (params.keyword) qs.set('keyword', params.keyword);
  const query = qs.toString();
  return requestJson<AdminTicketSummary[]>(`/api/admin/tickets${query ? `?${query}` : ''}`);
}

/**
 * 管理端：获取单张工单的全息详情（含工具调用、通知记录与审计事件）。
 *
 * @param ticketNo 工单编号
 * @returns Promise<AdminTicketDetail> 全息工单详情
 * @route GET /api/admin/tickets/{ticketNo}
 * @throws Error 工单不存在时抛出异常
 */
export function fetchAdminTicketDetail(ticketNo: string): Promise<AdminTicketDetail> {
  return requestJson<AdminTicketDetail>(`/api/admin/tickets/${encodeURIComponent(ticketNo)}`);
}

/**
 * 管理端：修改工单状态、处理部门、负责人或公开回复。
 *
 * @param ticketNo 工单编号
 * @param payload 待更新字段
 * @returns Promise<AdminTicketDetail> 更新后的全息工单详情
 * @route PATCH /api/admin/tickets/{ticketNo}
 * @throws Error 更新失败时抛出异常
 */
export function updateAdminTicket(
  ticketNo: string,
  payload: { status?: string; department?: string; assignee?: string; public_reply?: string }
): Promise<AdminTicketDetail> {
  return requestJson<AdminTicketDetail>(`/api/admin/tickets/${encodeURIComponent(ticketNo)}`, {
    method: 'PATCH',
    body: JSON.stringify(payload)
  });
}

/**
 * 管理端：触发任意工单重新分析。
 *
 * @param ticketNo 工单编号
 * @returns Promise<AdminTicketDetail> 重新分析后的全息工单详情
 * @route POST /api/admin/tickets/{ticketNo}/reanalyze
 * @throws Error 请求异常时抛出
 */
export function reanalyzeAdminTicket(ticketNo: string): Promise<AdminTicketDetail> {
  return requestJson<AdminTicketDetail>(`/api/admin/tickets/${encodeURIComponent(ticketNo)}/reanalyze`, {
    method: 'POST'
  });
}

/**
 * 管理端：轮询指定工单重新分析的实时阶段进度。
 *
 * @param ticketNo 工单编号
 * @returns Promise<AnalysisProgress> 实时阶段与工具进度
 * @route GET /api/admin/tickets/{ticketNo}/progress
 * @throws Error 请求异常时抛出
 */
export function fetchAdminProgress(ticketNo: string): Promise<AnalysisProgress> {
  return requestJson<AnalysisProgress>(`/api/admin/tickets/${encodeURIComponent(ticketNo)}/progress`);
}

/**
 * 管理端：查询部门路由与默认模拟负责人映射规则。
 *
 * @returns Promise<DepartmentRouteRule[]> 部门映射规则列表
 * @route GET /api/admin/departments
 * @throws Error 请求异常时抛出
 */
export function fetchDepartments(): Promise<DepartmentRouteRule[]> {
  return requestJson<DepartmentRouteRule[]>('/api/admin/departments');
}

/**
 * 管理端：手动重试发送失败或结果未知的通知。
 *
 * @param ticketNo 工单编号
 * @returns Promise<AdminTicketDetail> 重试后的全息工单详情
 * @route POST /api/admin/tickets/{ticketNo}/retry-notify
 * @throws Error 已成功发送或状态不符时抛出异常
 */
export function retryAdminNotify(ticketNo: string): Promise<AdminTicketDetail> {
  return requestJson<AdminTicketDetail>(`/api/admin/tickets/${encodeURIComponent(ticketNo)}/retry-notify`, {
    method: 'POST'
  });
}

/**
 * 管理端：读取运行时 AI 模型配置快照（脱敏，无密钥）。
 *
 * @returns Promise<AIConfigSnapshot> 当前配置快照
 * @route GET /api/admin/ai-config
 * @throws Error 请求异常时抛出
 */
export function fetchAIConfig(): Promise<AIConfigSnapshot> {
  return requestJson<AIConfigSnapshot>('/api/admin/ai-config');
}

/**
 * 管理端：更新运行时模型档位、Ollama 模型或兜底开关。
 *
 * @param payload 待修改的运行配置
 * @returns Promise<AIConfigSnapshot> 更新后的配置快照
 * @route PUT /api/admin/ai-config
 * @throws Error 请求异常时抛出
 */
export function updateAIConfig(payload: {
  active_profile?: AIConfigSnapshot['active_profile'];
  ollama_model?: string;
  enable_ollama_fallback?: boolean;
}): Promise<AIConfigSnapshot> {
  return requestJson<AIConfigSnapshot>('/api/admin/ai-config', {
    method: 'PUT',
    body: JSON.stringify(payload)
  });
}

/**
 * 管理端：触发全部模型通道连通性探测。
 *
 * @returns Promise<ConnectivityReport> 连通性探测报告
 * @route POST /api/admin/ai-config/probe
 * @throws Error 请求异常时抛出
 */
export function probeAIChannels(): Promise<ConnectivityReport> {
  return requestJson<ConnectivityReport>('/api/admin/ai-config/probe', { method: 'POST' });
}

/**
 * 管理端：实时刷新当前主机 Ollama 已安装的全部模型清单。
 *
 * @returns Promise<OllamaModelsResult> 动态探测的模型列表
 * @route GET /api/admin/ollama/models
 * @throws Error 请求异常时抛出
 */
export function fetchOllamaModels(): Promise<OllamaModelsResult> {
  return requestJson<OllamaModelsResult>('/api/admin/ollama/models');
}

/**
 * 管理端：一键灌入扩展仿真测试数据。
 *
 * @returns Promise<{message: string, orders_count: number, tickets_count: number}> 操作结果
 * @route POST /api/admin/testdata/seed
 * @throws Error 请求异常时抛出
 */
export function seedTestData(): Promise<{ message: string; orders_count: number; tickets_count: number }> {
  return requestJson('/api/admin/testdata/seed', { method: 'POST' });
}

/**
 * 管理端：一键重置为纯净考官验收基线。
 *
 * @returns Promise<{message: string, orders_count: number, tickets_count: number}> 操作结果
 * @route POST /api/admin/testdata/reset
 * @throws Error 请求异常时抛出
 */
export function resetTestData(): Promise<{ message: string; orders_count: number; tickets_count: number }> {
  return requestJson('/api/admin/testdata/reset', { method: 'POST' });
}
