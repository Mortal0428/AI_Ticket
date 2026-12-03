/**
 * 全局工单流转持久化 Store。
 *
 * 解决两大核心体验痛点：
 * 1. 用户提交工单等待中切换至管理端再切回时，进行中的请求、进度条、表单草稿与回执全部持久保留；
 * 2. 将本机用户提交过的公开工单保存在 localStorage 中并按“姓名 + 邮箱”自动归类，供侧边栏快速回查。
 */

import { computed, reactive, watch } from 'vue';
import {
  createPublicTicket,
  fetchAdminProgress,
  fetchPublicProgress,
  generateIdempotencyKey,
  lookupPublicTicket,
  reanalyzeAdminTicket,
  type AdminTicketDetail,
  type AnalysisProgress,
  type PublicTicket
} from '../api/client';

export interface CustomerHistoryItem {
  ticket_no: string;
  customer_name: string;
  customer_email: string;
  description: string;
  submitted_order_id: string;
  status: string;
  created_at: string;
}

export interface CustomerHistoryGroup {
  group_key: string;
  customer_name: string;
  customer_email: string;
  items: CustomerHistoryItem[];
}

const DRAFT_STORAGE_KEY = 'ai_ticket_customer_draft_v2';
const HISTORY_STORAGE_KEY = 'ai_ticket_customer_history_v2';
const LAST_LOOKUP_STORAGE_KEY = 'ai_ticket_last_lookup_v2';

/**
 * 安全读取 JSON 格式本地缓存，异常时返回回退默认值。
 *
 * @param key localStorage 存储键
 * @param fallback 默认回退值
 * @returns T 解析后的数据
 * @route internal://frontend/src/stores/ticketFlowStore.ts/safeLoadJson
 * @throws 无异常
 */
function safeLoadJson<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key);
    if (!raw) return fallback;
    return JSON.parse(raw) as T;
  } catch {
    return fallback;
  }
}

/**
 * 安全写入 JSON 数据至 localStorage。
 *
 * @param key localStorage 存储键
 * @param value 待序列化对象
 * @returns void
 * @route internal://frontend/src/stores/ticketFlowStore.ts/safeSaveJson
 * @throws 无异常
 */
function safeSaveJson(key: string, value: unknown): void {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // 忽略隐私浏览或配额限制
  }
}

const savedDraft = safeLoadJson(DRAFT_STORAGE_KEY, {
  customer_name: '',
  customer_email: '',
  order_id: '',
  description: ''
});

const savedLookup = safeLoadJson<{
  ticket_no: string;
  email: string;
  result: PublicTicket | null;
}>(LAST_LOOKUP_STORAGE_KEY, {
  ticket_no: '',
  email: '',
  result: null
});

export const ticketFlowState = reactive({
  submitForm: {
    customer_name: savedDraft.customer_name || '',
    customer_email: savedDraft.customer_email || '',
    order_id: savedDraft.order_id || '',
    description: savedDraft.description || ''
  },
  idempotencyKey: generateIdempotencyKey(),
  submitting: false,
  submitProgress: null as AnalysisProgress | null,
  createdTicket: null as PublicTicket | null,
  submitError: '',

  lookupForm: {
    ticket_no: savedLookup.ticket_no || '',
    email: savedLookup.email || ''
  },
  searching: false,
  lookupResult: savedLookup.result as PublicTicket | null,
  lookupError: '',

  historyItems: safeLoadJson<CustomerHistoryItem[]>(HISTORY_STORAGE_KEY, []),

  // 管理端重新分析实时进度状态（按 ticket_no 索引，切工单不丢失）
  reanalyzingTicketNo: '',
  reanalyzeProgressMap: {} as Record<string, AnalysisProgress>
});

watch(
  () => ({ ...ticketFlowState.submitForm }),
  (val) => {
    safeSaveJson(DRAFT_STORAGE_KEY, val);
  },
  { deep: true }
);

watch(
  () => ticketFlowState.historyItems,
  (val) => {
    safeSaveJson(HISTORY_STORAGE_KEY, val);
  },
  { deep: true }
);

watch(
  () => ({
    ticket_no: ticketFlowState.lookupForm.ticket_no,
    email: ticketFlowState.lookupForm.email,
    result: ticketFlowState.lookupResult
  }),
  (val) => {
    safeSaveJson(LAST_LOOKUP_STORAGE_KEY, val);
  },
  { deep: true }
);

/**
 * 按“姓名 + 邮箱”归一化归类本机提交过的工单历史记录。
 */
export const groupedCustomerHistory = computed<CustomerHistoryGroup[]>(() => {
  const map = new Map<string, CustomerHistoryGroup>();
  for (const item of ticketFlowState.historyItems) {
    const cleanName = item.customer_name.trim();
    const cleanEmail = item.customer_email.trim().toLowerCase();
    const groupKey = `${cleanName}::${cleanEmail}`;
    let group = map.get(groupKey);
    if (!group) {
      group = {
        group_key: groupKey,
        customer_name: cleanName,
        customer_email: cleanEmail,
        items: []
      };
      map.set(groupKey, group);
    }
    group.items.push(item);
  }
  return Array.from(map.values());
});

/**
 * 将公开工单记录写入或刷新至本地“姓名 + 邮箱”历史归档。
 *
 * @param ticket 脱敏工单对象
 * @param email 提交时使用的客户邮箱
 * @returns void
 * @route internal://frontend/src/stores/ticketFlowStore.ts/upsertHistoryRecord
 * @throws 无异常
 */
export function upsertHistoryRecord(ticket: PublicTicket, email: string): void {
  const cleanEmail = email.trim().toLowerCase();
  const nextItem: CustomerHistoryItem = {
    ticket_no: ticket.ticket_no,
    customer_name: ticket.customer_name.trim(),
    customer_email: cleanEmail,
    description: ticket.description,
    submitted_order_id: ticket.submitted_order_id || '',
    status: ticket.status,
    created_at: ticket.created_at
  };
  const filtered = ticketFlowState.historyItems.filter((it) => it.ticket_no !== ticket.ticket_no);
  ticketFlowState.historyItems = [nextItem, ...filtered].slice(0, 100);
}

/**
 * 在全局 Store 作用域执行工单提交并启动实时进度轮询（切换路由不中断）。
 *
 * @param onNotify 可选全局 Toast 回调
 * @returns Promise<PublicTicket | null> 成功返回公开工单视图，失败返回 null
 * @route POST /api/tickets
 * @throws 无异常（错误信息写入 submitError 并触发 Toast）
 */
export async function submitTicketInStore(
  onNotify?: (kind: 'success' | 'error' | 'info', text: string) => void
): Promise<PublicTicket | null> {
  if (ticketFlowState.submitting) return null;

  const activeKey = ticketFlowState.idempotencyKey;
  const emailSnapshot = ticketFlowState.submitForm.customer_email.trim();
  ticketFlowState.submitError = '';
  ticketFlowState.createdTicket = null;
  ticketFlowState.submitting = true;
  ticketFlowState.submitProgress = {
    task_key: activeKey,
    stage: 'queued',
    stage_label: '正在提交工单并建立跟踪编号',
    progress_percent: 12,
    elapsed_ms: 0,
    estimated_total_ms: 6500,
    active_tool: '',
    done: false,
    failed: false,
    error_message: ''
  };

  let polling = true;
  const pollTimer = window.setInterval(async () => {
    if (!polling) return;
    try {
      const prog = await fetchPublicProgress(activeKey);
      if (polling) {
        ticketFlowState.submitProgress = prog;
      }
    } catch {
      // 忽略瞬时轮询网络抖动
    }
  }, 550);

  try {
    const res = await createPublicTicket(
      {
        customer_name: ticketFlowState.submitForm.customer_name,
        customer_email: emailSnapshot,
        order_id: ticketFlowState.submitForm.order_id,
        description: ticketFlowState.submitForm.description
      },
      activeKey
    );
    polling = false;
    window.clearInterval(pollTimer);
    ticketFlowState.submitProgress = {
      task_key: activeKey,
      stage: 'completed',
      stage_label: '工单已受理完成',
      progress_percent: 100,
      elapsed_ms: ticketFlowState.submitProgress?.elapsed_ms ?? 1000,
      estimated_total_ms: ticketFlowState.submitProgress?.estimated_total_ms ?? 6500,
      active_tool: '',
      done: true,
      failed: false,
      error_message: ''
    };
    ticketFlowState.createdTicket = res;
    ticketFlowState.lookupForm.ticket_no = res.ticket_no;
    ticketFlowState.lookupForm.email = emailSnapshot;
    upsertHistoryRecord(res, emailSnapshot);
    ticketFlowState.idempotencyKey = generateIdempotencyKey();
    onNotify?.('success', `工单已提交，编号：${res.ticket_no}`);
    return res;
  } catch (err) {
    polling = false;
    window.clearInterval(pollTimer);
    ticketFlowState.submitError = err instanceof Error ? err.message : '提交失败，请稍后重试';
    onNotify?.('error', ticketFlowState.submitError);
    return null;
  } finally {
    polling = false;
    window.clearInterval(pollTimer);
    ticketFlowState.submitting = false;
  }
}

/**
 * 凭编号与邮箱查询工单进度，并同步刷新本地历史记录中的最新状态。
 *
 * @param ticketNo 可选指定工单编号（不传则读取表单）
 * @param email 可选指定邮箱（不传则读取表单）
 * @returns Promise<PublicTicket | null> 成功返回公开视图，失败返回 null
 * @route POST /api/tickets/lookup
 * @throws 无异常
 */
export async function lookupTicketInStore(ticketNo?: string, email?: string): Promise<PublicTicket | null> {
  if (ticketFlowState.searching) return null;
  if (ticketNo !== undefined) ticketFlowState.lookupForm.ticket_no = ticketNo;
  if (email !== undefined) ticketFlowState.lookupForm.email = email;

  const targetNo = ticketFlowState.lookupForm.ticket_no.trim();
  const targetEmail = ticketFlowState.lookupForm.email.trim();
  ticketFlowState.lookupError = '';
  ticketFlowState.lookupResult = null;
  ticketFlowState.searching = true;

  try {
    const res = await lookupPublicTicket(targetNo, targetEmail);
    ticketFlowState.lookupResult = res;
    upsertHistoryRecord(res, targetEmail);
    return res;
  } catch (err) {
    ticketFlowState.lookupError = err instanceof Error ? err.message : '查询失败';
    return null;
  } finally {
    ticketFlowState.searching = false;
  }
}

/**
 * 管理端在全局 Store 中触发工单重新分析并轮询阶段进度（切页或切换工单不丢进度）。
 *
 * @param ticketNo 目标工单编号
 * @param onDone 分析结束回调
 * @param onNotify 全局 Toast 回调
 * @returns Promise<AdminTicketDetail | null> 最新工单全息详情
 * @route POST /api/admin/tickets/{ticketNo}/reanalyze
 * @throws 无异常
 */
export async function reanalyzeTicketInStore(
  ticketNo: string,
  onDone?: (updated: AdminTicketDetail) => Promise<void> | void,
  onNotify?: (kind: 'success' | 'error' | 'info', text: string) => void
): Promise<AdminTicketDetail | null> {
  if (ticketFlowState.reanalyzingTicketNo === ticketNo) return null;

  ticketFlowState.reanalyzingTicketNo = ticketNo;
  ticketFlowState.reanalyzeProgressMap[ticketNo] = {
    task_key: ticketNo,
    stage: 'queued',
    stage_label: '正在准备重新分析与工具环境',
    progress_percent: 10,
    elapsed_ms: 0,
    estimated_total_ms: 6500,
    active_tool: '',
    done: false,
    failed: false,
    error_message: ''
  };

  let polling = true;
  const pollTimer = window.setInterval(async () => {
    if (!polling) return;
    try {
      const prog = await fetchAdminProgress(ticketNo);
      if (polling) {
        ticketFlowState.reanalyzeProgressMap[ticketNo] = prog;
      }
    } catch {
      // 忽略瞬时轮询网络异常
    }
  }, 500);

  try {
    const updated = await reanalyzeAdminTicket(ticketNo);
    polling = false;
    window.clearInterval(pollTimer);
    ticketFlowState.reanalyzeProgressMap[ticketNo] = {
      task_key: ticketNo,
      stage: updated.analysis_status === 'failed' ? 'failed' : 'completed',
      stage_label: updated.analysis_status === 'failed' ? '模型分析失败' : '重新分析完成',
      progress_percent: 100,
      elapsed_ms: ticketFlowState.reanalyzeProgressMap[ticketNo]?.elapsed_ms ?? 1000,
      estimated_total_ms: ticketFlowState.reanalyzeProgressMap[ticketNo]?.estimated_total_ms ?? 6500,
      active_tool: '',
      done: true,
      failed: updated.analysis_status === 'failed',
      error_message: updated.analysis_error
    };
    await onDone?.(updated);
    if (updated.analysis_status === 'success') {
      onNotify?.('success', `第 ${updated.analysis_round} 轮重新分析完成`);
    } else {
      onNotify?.('error', `重新分析失败：${updated.analysis_error}`);
    }
    return updated;
  } catch (err) {
    polling = false;
    window.clearInterval(pollTimer);
    const msg = err instanceof Error ? err.message : '重新分析异常';
    onNotify?.('error', msg);
    return null;
  } finally {
    polling = false;
    window.clearInterval(pollTimer);
    if (ticketFlowState.reanalyzingTicketNo === ticketNo) {
      ticketFlowState.reanalyzingTicketNo = '';
    }
  }
}

/**
 * 清除单组（同姓名+邮箱）或全部本地历史记录。
 *
 * @param groupKey 可选分组键；不传则清空全部历史
 * @returns void
 * @route internal://frontend/src/stores/ticketFlowStore.ts/clearCustomerHistory
 * @throws 无异常
 */
export function clearCustomerHistory(groupKey?: string): void {
  if (!groupKey) {
    ticketFlowState.historyItems = [];
    return;
  }
  ticketFlowState.historyItems = ticketFlowState.historyItems.filter(
    (it) => `${it.customer_name.trim()}::${it.customer_email.trim().toLowerCase()}` !== groupKey
  );
}
