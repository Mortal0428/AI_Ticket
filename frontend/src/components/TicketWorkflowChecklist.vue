<script setup lang="ts">
import { computed, ref } from 'vue';
import SvgIcon from './SvgIcon.vue';
import type { AdminTicketDetail, NotificationRecord, ToolCallRecord } from '../api/client';

type StepState = 'done' | 'running' | 'error' | 'warning' | 'skipped' | 'pending';

interface WorkflowStepItem {
  index: number;
  title: string;
  state: StepState;
  badgeText: string;
  summary: string;
  highlightText?: string;
  timeText?: string;
}

const props = withDefaults(
  defineProps<{
    detail: AdminTicketDetail;
    reanalyzing?: boolean;
  }>(),
  {
    reanalyzing: false
  }
);

const expanded = ref<boolean>(true);

/**
 * 格式化时间字符串为简洁本地时间文本。
 *
 * @param iso ISO 时间字符串
 * @returns string 本地化日期时间文本
 * @route internal://frontend/src/components/TicketWorkflowChecklist.vue/formatStepTime
 * @throws 无异常
 */
function formatStepTime(iso?: string): string {
  if (!iso) return '';
  try {
    return new Date(iso).toLocaleString('zh-CN');
  } catch {
    return iso;
  }
}

/**
 * 查找工单审计日志中最近一次指定类型事件的发生时间。
 *
 * @param detail 工单全息详情对象
 * @param eventType 目标审计事件类型标识
 * @returns string 最近一次事件时间（未命中返回空字符串）
 * @route internal://frontend/src/components/TicketWorkflowChecklist.vue/findLastAuditTime
 * @throws 无异常
 */
function findLastAuditTime(detail: AdminTicketDetail, eventType: string): string {
  const matched = [...(detail.audit_events || [])].reverse().find((ev) => ev.event_type === eventType);
  return matched ? formatStepTime(matched.created_at) : '';
}

/**
 * 汇总大模型在工单分析阶段调用的只读业务工具清单。
 *
 * @param toolCalls 工具调用记录数组
 * @returns string 可读的工具调用汇总文案
 * @route internal://frontend/src/components/TicketWorkflowChecklist.vue/summarizeTools
 * @throws 无异常
 */
function summarizeTools(toolCalls: ToolCallRecord[]): string {
  if (!toolCalls || toolCalls.length === 0) {
    return '工具核实：本次问题未涉及订单或支付工具查询';
  }
  const uniqueNames = Array.from(new Set(toolCalls.map((item) => item.tool_name)));
  return `已调用只读工具 ${toolCalls.length} 次：${uniqueNames.join('、')}`;
}

/**
 * 获取通知记录中最近一次成功或任意尝试的时间。
 *
 * @param notifications 通知记录数组
 * @param onlySuccess 是否仅筛选成功记录
 * @returns string 本地化时间文本
 * @route internal://frontend/src/components/TicketWorkflowChecklist.vue/findNotifyTime
 * @throws 无异常
 */
function findNotifyTime(notifications: NotificationRecord[], onlySuccess: boolean): string {
  const matched = [...(notifications || [])]
    .reverse()
    .find((item) => (onlySuccess ? item.status === 'success' : true));
  return matched ? formatStepTime(matched.created_at) : '';
}

/**
 * 基于工单全息详情与实时重分析状态构造 6 步全流程 TodoList 数据。
 *
 * @param detail 工单全息详情对象
 * @param isReanalyzing 当前是否处于重新分析进行中
 * @returns WorkflowStepItem[] 严格对齐核心业务链路的 6 个步骤列表
 * @route internal://frontend/src/components/TicketWorkflowChecklist.vue/buildWorkflowSteps
 * @throws 无异常
 */
function buildWorkflowSteps(detail: AdminTicketDetail, isReanalyzing: boolean): WorkflowStepItem[] {
  const orderNote = detail.submitted_order_id ? ` · 关联订单号：${detail.submitted_order_id}` : '';

  const step1: WorkflowStepItem = {
    index: 1,
    title: '客户提交问题',
    state: 'done',
    badgeText: '已完成',
    summary: `提交人：${detail.customer_name}（${detail.customer_email}）${orderNote}`,
    timeText: formatStepTime(detail.created_at)
  };

  let step2: WorkflowStepItem;
  if (isReanalyzing) {
    step2 = {
      index: 2,
      title: 'AI 分析并按需查询订单',
      state: 'running',
      badgeText: '分析中',
      summary: '正在重新连接大模型并按需调用只读订单与支付工具...'
    };
  } else if (detail.analysis_status === 'failed') {
    step2 = {
      index: 2,
      title: 'AI 分析并按需查询订单',
      state: 'error',
      badgeText: '调用失败',
      summary: `错误原因：${detail.analysis_error || '模型服务调用异常'}`,
      highlightText: '原工单已安全保存；恢复模型通道后可点击右上角“重新分析”完成补全。',
      timeText: findLastAuditTime(detail, 'ai_analysis_failed')
    };
  } else if (detail.analysis_status === 'success') {
    const modelLabel = detail.ai_model_used || detail.ai_provider_used || '已配置模型';
    step2 = {
      index: 2,
      title: 'AI 分析并按需查询订单',
      state: 'done',
      badgeText: `第 ${detail.analysis_round} 轮完成`,
      summary: `模型 ${modelLabel} 判定为「${detail.ai_category || '未分类'}」/ 优先级「${detail.ai_priority || '未知'}」`,
      highlightText: summarizeTools(detail.tool_calls),
      timeText: findLastAuditTime(detail, 'ai_analyzed')
    };
  } else {
    step2 = {
      index: 2,
      title: 'AI 分析并按需查询订单',
      state: 'pending',
      badgeText: '待分析',
      summary: '工单已落库，等待大模型执行分类定级与按需工具核验。'
    };
  }

  const hasAssignedDept = Boolean(detail.department && detail.department !== '待分派');
  const step3: WorkflowStepItem = hasAssignedDept
    ? {
        index: 3,
        title: '系统分配处理部门',
        state: 'done',
        badgeText: '已分配',
        summary: '已依据类别匹配派单规则并确认当前责任归属。',
        highlightText: `已分配至：${detail.department} · 负责人：${detail.assignee || '待指派'}`
      }
    : {
        index: 3,
        title: '系统分配处理部门',
        state: 'pending',
        badgeText: '待分派',
        summary: '模型分析未完成，尚未自动分派；可在下方管理员表单中手动指派部门与负责人。'
      };

  let step4: WorkflowStepItem;
  if (detail.notify_status === 'success') {
    step4 = {
      index: 4,
      title: '高优先级工单发送飞书通知',
      state: 'done',
      badgeText: '已发送（锁定）',
      summary: '已成功向飞书告警通道推送工单信息，终态永久锁定以防重发。',
      timeText: findNotifyTime(detail.notifications, true)
    };
  } else if (detail.notify_status === 'failed') {
    step4 = {
      index: 4,
      title: '高优先级工单发送飞书通知',
      state: 'error',
      badgeText: '发送失败',
      summary: detail.notify_error || '飞书 Webhook 通知失败，可在下方通知面板点击“重试通知”。',
      timeText: findNotifyTime(detail.notifications, false)
    };
  } else if (detail.notify_status === 'unknown') {
    step4 = {
      index: 4,
      title: '高优先级工单发送飞书通知',
      state: 'warning',
      badgeText: '结果未知',
      summary: detail.notify_error || '通知请求超时，系统已禁止自动重发；请人工核实接收端后再决定是否重试。',
      timeText: findNotifyTime(detail.notifications, false)
    };
  } else if (detail.ai_priority && detail.ai_priority !== '高') {
    step4 = {
      index: 4,
      title: '高优先级工单发送飞书通知',
      state: 'skipped',
      badgeText: '无需通知',
      summary: `当前工单优先级为「${detail.ai_priority}」，按规则不触发飞书高优通知。`
    };
  } else {
    step4 = {
      index: 4,
      title: '高优先级工单发送飞书通知',
      state: 'pending',
      badgeText: '待判定',
      summary: '等待工单完成优先级判定后决定是否触发飞书告警。'
    };
  }

  const hasReply = Boolean(detail.public_reply && detail.public_reply.trim());
  let step5: WorkflowStepItem;
  if (detail.status === '已解决') {
    step5 = {
      index: 5,
      title: '管理员处理',
      state: 'done',
      badgeText: '已解决',
      summary: `处理人：${detail.assignee || '未指派'} · ${hasReply ? '已保存公开回复' : '状态已置为已解决'}`,
      timeText: findLastAuditTime(detail, 'admin_updated') || formatStepTime(detail.updated_at)
    };
  } else if (detail.status === '处理中') {
    step5 = {
      index: 5,
      title: '管理员处理',
      state: 'running',
      badgeText: '处理中',
      summary: `处理人：${detail.assignee || '未指派'} · ${hasReply ? '已填写阶段性公开回复' : '正在跟进核实，尚未标记已解决'}`,
      timeText: findLastAuditTime(detail, 'admin_updated')
    };
  } else {
    step5 = {
      index: 5,
      title: '管理员处理',
      state: 'pending',
      badgeText: '待处理',
      summary: `等待 ${detail.department || '对应处理组'}（${detail.assignee || '待指派'}）在下方处理并更新状态。`
    };
  }

  const step6: WorkflowStepItem =
    hasReply || detail.status === '已解决'
      ? {
          index: 6,
          title: '客户查看进度',
          state: 'done',
          badgeText: '回复已就绪',
          summary: hasReply
            ? '最新处理状态与管理员公开回复已生效，客户可凭工单编号 + 邮箱查看。'
            : '工单已办结，客户可凭工单编号 + 邮箱查看最终已解决状态。'
        }
      : {
          index: 6,
          title: '客户查看进度',
          state: 'running',
          badgeText: '可查基础状态',
          summary: '客户已可凭工单编号 + 邮箱查询受理状态；待填写公开回复后同步对外展示。'
        };

  return [step1, step2, step3, step4, step5, step6];
}

const steps = computed<WorkflowStepItem[]>(() => buildWorkflowSteps(props.detail, props.reanalyzing));

const completedCount = computed<number>(
  () => steps.value.filter((item) => item.state === 'done' || item.state === 'skipped').length
);

/**
 * 将步骤状态枚举映射为 SvgIcon 名称。
 *
 * @param state 步骤当前状态
 * @returns 'check' | 'loader' | 'alert' | 'clock' 对应矢量图标名
 * @route internal://frontend/src/components/TicketWorkflowChecklist.vue/resolveStepIcon
 * @throws 无异常
 */
function resolveStepIcon(state: StepState): 'check' | 'loader' | 'alert' | 'clock' {
  if (state === 'done' || state === 'skipped') return 'check';
  if (state === 'running') return 'loader';
  if (state === 'error' || state === 'warning') return 'alert';
  return 'clock';
}

/**
 * 将步骤状态枚举映射为右侧徽章样式类名。
 *
 * @param state 步骤当前状态
 * @returns string CSS 徽章类名
 * @route internal://frontend/src/components/TicketWorkflowChecklist.vue/resolveBadgeClass
 * @throws 无异常
 */
function resolveBadgeClass(state: StepState): string {
  if (state === 'done') return 'badge-success';
  if (state === 'running') return 'badge-accent';
  if (state === 'error') return 'badge-failed';
  if (state === 'warning' || state === 'pending') return 'badge-pending';
  return 'badge-neutral';
}
</script>

<template>
  <section class="checklist-card" data-testid="admin-workflow-checklist">
    <button
      type="button"
      class="checklist-head"
      data-testid="btn-toggle-checklist"
      :aria-expanded="expanded"
      @click="expanded = !expanded"
    >
      <div class="head-left">
        <span class="head-icon">
          <SvgIcon name="layers" :size="15" />
        </span>
        <div class="head-titles">
          <span class="head-title">工单全流程 TodoList（{{ detail.ticket_no }}）</span>
          <span class="head-sub">提交 -> AI 分析查单 -> 部门派单 -> 飞书告警 -> 人工处理 -> 客户查看</span>
        </div>
      </div>

      <div class="head-right">
        <span class="badge badge-accent" data-testid="workflow-progress-count">
          已完成 {{ completedCount }} / 6 步
        </span>
        <SvgIcon
          name="chevron-right"
          :size="15"
          class="chevron-icon"
          :class="{ 'chevron-rotated': expanded }"
        />
      </div>
    </button>

    <ol v-show="expanded" class="step-list">
      <li
        v-for="step in steps"
        :key="step.index"
        class="step-item"
        :class="`state-${step.state}`"
        :data-testid="`workflow-step-${step.index}`"
      >
        <div class="step-rail" aria-hidden="true">
          <span class="step-dot" :class="`dot-${step.state}`">
            <SvgIcon
              :name="resolveStepIcon(step.state)"
              :size="12"
              :class="{ 'spin-icon': step.state === 'running' }"
            />
          </span>
          <span v-if="step.index < 6" class="step-line" />
        </div>

        <div class="step-body">
          <div class="step-top">
            <span class="step-title">{{ step.index }}. {{ step.title }}</span>
            <div class="step-top-meta">
              <span v-if="step.timeText" class="step-time muted-note">{{ step.timeText }}</span>
              <span class="badge" :class="resolveBadgeClass(step.state)">{{ step.badgeText }}</span>
            </div>
          </div>

          <p class="step-summary">{{ step.summary }}</p>

          <div
            v-if="step.highlightText"
            class="step-highlight"
            :class="{ 'highlight-error': step.state === 'error' }"
          >
            {{ step.highlightText }}
          </div>
        </div>
      </li>
    </ol>
  </section>
</template>

<style scoped>
.checklist-card {
  border-radius: 12px;
  background-color: var(--bg-surface-muted);
  border: 1px solid var(--border-subtle);
  overflow: hidden;
}

.checklist-head {
  width: 100%;
  padding: 12px 14px;
  border: none;
  background: transparent;
  color: var(--text-primary);
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  text-align: left;
  cursor: pointer;
  transition: background-color 150ms ease;
}

@media (hover: hover) and (pointer: fine) {
  .checklist-head:hover {
    background-color: var(--bg-surface);
  }
}

.head-left {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.head-icon {
  width: 28px;
  height: 28px;
  border-radius: 8px;
  background-color: var(--accent-soft);
  color: var(--accent-primary);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.head-titles {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.head-title {
  font-size: 13.5px;
  font-weight: 600;
  color: var(--text-primary);
}

.head-sub {
  font-size: 11.5px;
  color: var(--text-muted);
}

.head-right {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.chevron-icon {
  color: var(--text-muted);
  transition: transform 180ms var(--ease-out);
}

.chevron-rotated {
  transform: rotate(90deg);
}

.step-list {
  list-style: none;
  margin: 0;
  padding: 6px 14px 14px;
  border-top: 1px solid var(--border-subtle);
  display: flex;
  flex-direction: column;
}

.step-item {
  display: grid;
  grid-template-columns: 24px 1fr;
  gap: 10px;
}

.step-rail {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding-top: 8px;
}

.step-dot {
  width: 22px;
  height: 22px;
  border-radius: 999px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  border: 1px solid transparent;
}

.dot-done {
  background-color: var(--status-success-soft);
  color: var(--status-success);
  border-color: var(--status-success);
}

.dot-running {
  background-color: var(--accent-soft);
  color: var(--accent-primary);
  border-color: var(--accent-primary);
}

.dot-error {
  background-color: var(--status-danger-soft);
  color: var(--status-danger);
  border-color: var(--status-danger);
}

.dot-warning,
.dot-pending {
  background-color: var(--status-warning-soft);
  color: var(--status-warning);
  border-color: var(--status-warning);
}

.dot-skipped {
  background-color: var(--status-neutral-soft);
  color: var(--status-neutral);
  border-color: var(--border-strong);
}

.step-line {
  width: 1.5px;
  flex: 1;
  min-height: 14px;
  margin: 4px 0 -4px;
  background-color: var(--border-subtle);
}

.step-body {
  padding: 6px 0 10px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.step-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.step-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-primary);
}

.step-top-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.step-time {
  font-size: 11.5px;
  color: var(--text-muted);
}

.step-summary {
  margin: 0;
  font-size: 12.5px;
  color: var(--text-secondary);
  line-height: 1.45;
  word-break: break-word;
}

.step-highlight {
  margin-top: 2px;
  padding: 6px 10px;
  border-radius: 8px;
  background-color: var(--bg-surface);
  border: 1px solid var(--border-subtle);
  font-size: 12px;
  font-weight: 500;
  color: var(--text-primary);
}

.highlight-error {
  background-color: var(--status-danger-soft);
  border-color: transparent;
  color: var(--status-danger);
}

@media (max-width: 640px) {
  .checklist-head {
    flex-direction: column;
    align-items: flex-start;
  }

  .head-right {
    width: 100%;
    justify-content: space-between;
  }
}
</style>
