<script setup lang="ts">
import { computed, inject, ref } from 'vue';
import AnalysisProgressBar from '../components/AnalysisProgressBar.vue';
import CustomerHistorySidebar from '../components/CustomerHistorySidebar.vue';
import CustomerProgressStepper from '../components/CustomerProgressStepper.vue';
import SvgIcon from '../components/SvgIcon.vue';
import { isCustomerHistoryEnabled } from '../config/features';
import {
  lookupTicketInStore,
  submitTicketInStore,
  ticketFlowState
} from '../stores/ticketFlowStore';

const notify = inject<(kind: 'success' | 'error' | 'info', text: string) => void>('toast');

const historyFeatureEnabled = computed(() => isCustomerHistoryEnabled());
const sidebarCollapsedByUser = ref(false);

/**
 * 格式化 ISO 时间字符串为可读本地时间。
 *
 * @param iso 时间字符串
 * @returns string 本地化时间文本
 * @route internal://frontend/src/views/CustomerPortal.vue/formatTime
 * @throws 无异常
 */
function formatTime(iso: string): string {
  try {
    return new Date(iso).toLocaleString('zh-CN');
  } catch {
    return iso;
  }
}

/**
 * 触发全局 Store 提交工单并保持切页状态持久化与阶段进度动画。
 *
 * @returns Promise<void>
 * @route POST /api/tickets
 * @throws 无异常
 */
async function handleSubmitTicket(): Promise<void> {
  await submitTicketInStore(notify);
}

/**
 * 一键复制刚生成的工单编号至剪贴板。
 *
 * @param ticketNo 目标工单编号
 * @returns Promise<void>
 * @route internal://frontend/src/views/CustomerPortal.vue/copyTicketNo
 * @throws 无异常
 */
async function copyTicketNo(ticketNo: string): Promise<void> {
  try {
    await navigator.clipboard.writeText(ticketNo);
    notify?.('info', `已复制工单编号 ${ticketNo}`);
  } catch {
    notify?.('info', `工单编号：${ticketNo}`);
  }
}

/**
 * 凭工单编号与提交邮箱查询处理进度与管理员公开回复。
 *
 * @returns Promise<void>
 * @route POST /api/tickets/lookup
 * @throws 无异常
 */
async function handleLookupTicket(): Promise<void> {
  await lookupTicketInStore();
}

/**
 * 点击侧边栏历史工单时回填编号与邮箱并实时核验查询最新状态。
 *
 * @param payload 选中记录的编号与邮箱
 * @returns Promise<void>
 * @route internal://frontend/src/views/CustomerPortal.vue/handleSelectHistory
 * @throws 无异常
 */
async function handleSelectHistory(payload: { ticketNo: string; email: string }): Promise<void> {
  const res = await lookupTicketInStore(payload.ticketNo, payload.email);
  if (res) {
    notify?.('info', `已同步工单 ${res.ticket_no} 最新状态`);
  }
}
</script>

<template>
  <div class="portal-shell">
    <div v-if="historyFeatureEnabled" class="portal-toolbar">
      <button
        type="button"
        class="btn btn-subtle"
        data-testid="btn-toggle-history-sidebar"
        @click="sidebarCollapsedByUser = !sidebarCollapsedByUser"
      >
        <SvgIcon :name="sidebarCollapsedByUser ? 'sidebar' : 'eye-off'" :size="14" />
        <span>{{ sidebarCollapsedByUser ? '显示本地提交归档侧边栏' : '隐藏本地提交归档侧边栏' }}</span>
      </button>
    </div>

    <div
      class="portal-layout"
      :class="{ 'with-sidebar': historyFeatureEnabled && !sidebarCollapsedByUser }"
    >
      <!-- 可解耦：按姓名 + 邮箱归类的本地提交历史侧边栏 -->
      <CustomerHistorySidebar
        v-if="historyFeatureEnabled && !sidebarCollapsedByUser"
        class="sidebar-slot"
        @select-record="handleSelectHistory"
      />

      <div class="portal-grid">
        <!-- 主区左：客户提交工单 -->
        <section class="surface-card card-pad panel-enter" data-testid="customer-submit-card">
          <div class="section-head">
            <div class="section-icon">
              <SvgIcon name="ticket" :size="18" />
            </div>
            <div>
              <h2>提交客服工单</h2>
              <p>提交后生成唯一编号，受理期间切换页面不会丢失当前进度与回执。</p>
            </div>
          </div>

          <form class="form-stack" @submit.prevent="handleSubmitTicket">
            <div class="field-row">
              <label class="field-group">
                <span>姓名 *</span>
                <input
                  v-model="ticketFlowState.submitForm.customer_name"
                  data-testid="input-customer-name"
                  class="field-input"
                  type="text"
                  required
                  placeholder="例如：张伟"
                />
              </label>
              <label class="field-group">
                <span>联系邮箱 *</span>
                <input
                  v-model="ticketFlowState.submitForm.customer_email"
                  data-testid="input-customer-email"
                  class="field-input"
                  type="email"
                  inputmode="email"
                  autocapitalize="none"
                  required
                  placeholder="name@example.com"
                />
              </label>
            </div>

            <label class="field-group">
              <span>订单号（可选，亦可直接写在下方问题描述中）</span>
              <input
                v-model="ticketFlowState.submitForm.order_id"
                data-testid="input-order-id"
                class="field-input"
                type="text"
                autocapitalize="characters"
                placeholder="例如：A1001 或 A1002（可留空）"
              />
            </label>

            <label class="field-group">
              <span>问题描述 *</span>
              <textarea
                v-model="ticketFlowState.submitForm.description"
                data-testid="input-description"
                class="field-textarea"
                required
                placeholder="请描述您遇到的问题，例如：订单 A1002 被扣款两次，请帮忙核实"
              />
            </label>

            <div v-if="ticketFlowState.submitting" class="submit-progress-stack">
              <CustomerProgressStepper
                mode="submitting"
                :progress="ticketFlowState.submitProgress"
              />
              <AnalysisProgressBar
                v-if="ticketFlowState.submitProgress"
                :progress="ticketFlowState.submitProgress"
                title="提交处理中"
                :show-tool-tag="false"
              />
            </div>

            <div v-if="ticketFlowState.submitError" class="alert-box alert-error" data-testid="submit-error">
              <SvgIcon name="alert" :size="16" />
              <span>{{ ticketFlowState.submitError }}</span>
            </div>

            <button
              type="submit"
              data-testid="btn-submit-ticket"
              class="btn btn-primary submit-btn"
              :disabled="ticketFlowState.submitting"
            >
              <SvgIcon
                :name="ticketFlowState.submitting ? 'loader' : 'send'"
                :size="15"
                :class="{ 'spin-icon': ticketFlowState.submitting }"
              />
              <span>{{ ticketFlowState.submitting ? '正在提交并智能受理中...' : '提交工单' }}</span>
            </button>
          </form>

          <div v-if="ticketFlowState.createdTicket" class="receipt-box panel-enter" data-testid="submit-receipt">
            <div class="receipt-top">
              <span class="badge badge-success">建单成功</span>
              <span class="mono receipt-no" data-testid="created-ticket-no">{{ ticketFlowState.createdTicket.ticket_no }}</span>
              <button type="button" class="btn btn-compact" @click="copyTicketNo(ticketFlowState.createdTicket.ticket_no)">
                <SvgIcon name="copy" :size="14" />
                <span>复制编号</span>
              </button>
            </div>
            <p class="receipt-tip">
              请保存工单编号与提交邮箱，可在右侧随时查询最新处理状态与客服公开回复。
            </p>
          </div>
        </section>

        <!-- 主区右：凭编号 + 邮箱查询公开进度 -->
        <section class="surface-card card-pad panel-enter" data-testid="customer-lookup-card">
          <div class="section-head">
            <div class="section-icon">
              <SvgIcon name="search" :size="18" />
            </div>
            <div>
              <h2>查询工单进度</h2>
              <p>仅支持凭工单编号与提交时邮箱双重核验查看本人记录。</p>
            </div>
          </div>

          <form class="form-stack" @submit.prevent="handleLookupTicket">
            <label class="field-group">
              <span>工单编号 *</span>
              <input
                v-model="ticketFlowState.lookupForm.ticket_no"
                data-testid="lookup-ticket-no"
                class="field-input mono"
                type="text"
                autocapitalize="characters"
                required
                placeholder="例如：TK-20261203-XXXXXX"
              />
            </label>

            <label class="field-group">
              <span>提交时填写的邮箱 *</span>
              <input
                v-model="ticketFlowState.lookupForm.email"
                data-testid="lookup-email"
                class="field-input"
                type="email"
                inputmode="email"
                autocapitalize="none"
                required
                placeholder="必须与提交工单时一致"
              />
            </label>

            <button
              type="submit"
              data-testid="btn-lookup-ticket"
              class="btn"
              :disabled="ticketFlowState.searching"
            >
              <SvgIcon
                :name="ticketFlowState.searching ? 'loader' : 'search'"
                :size="15"
                :class="{ 'spin-icon': ticketFlowState.searching }"
              />
              <span>{{ ticketFlowState.searching ? '正在核验查询...' : '查询工单状态' }}</span>
            </button>
          </form>

          <div v-if="ticketFlowState.lookupError" class="alert-box alert-error" data-testid="lookup-error" style="margin-top: 16px;">
            <SvgIcon name="alert" :size="16" />
            <span>{{ ticketFlowState.lookupError }}</span>
          </div>

          <div v-if="ticketFlowState.lookupResult" class="lookup-result panel-enter" data-testid="lookup-result">
            <div class="result-header">
              <span class="mono result-no">{{ ticketFlowState.lookupResult.ticket_no }}</span>
              <span
                class="badge"
                :class="
                  ticketFlowState.lookupResult.status === '已解决'
                    ? 'badge-resolved'
                    : ticketFlowState.lookupResult.status === '处理中'
                      ? 'badge-accent'
                      : 'badge-pending'
                "
                data-testid="lookup-status"
              >
                {{ ticketFlowState.lookupResult.status }}
              </span>
            </div>

            <CustomerProgressStepper
              mode="lookup"
              :ticket-status="ticketFlowState.lookupResult.status"
              :has-public-reply="Boolean(ticketFlowState.lookupResult.public_reply)"
            />

            <div class="result-block">
              <div class="block-label">提交问题</div>
              <p class="block-text">{{ ticketFlowState.lookupResult.description }}</p>
            </div>

            <div class="result-block">
              <div class="block-label">管理员公开回复</div>
              <p class="block-text" data-testid="lookup-reply">
                {{ ticketFlowState.lookupResult.public_reply || '客服人员正在核实处理中，暂未发布公开回复。' }}
              </p>
            </div>

            <div class="result-meta">
              <span>提交时间：{{ formatTime(ticketFlowState.lookupResult.created_at) }}</span>
              <span>最近更新：{{ formatTime(ticketFlowState.lookupResult.updated_at) }}</span>
            </div>
          </div>
        </section>
      </div>
    </div>
  </div>
</template>

<style scoped>
.portal-shell {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.portal-toolbar {
  display: flex;
  justify-content: flex-end;
}

.btn-subtle {
  padding: 5px 11px;
  font-size: 12.5px;
  min-height: 32px;
}

.portal-layout {
  display: grid;
  grid-template-columns: 1fr;
  gap: 16px;
  align-items: start;
}

.portal-layout.with-sidebar {
  grid-template-columns: 290px 1fr;
}

.portal-grid {
  display: grid;
  grid-template-columns: 1.08fr 0.92fr;
  gap: 16px;
  align-items: start;
}

@media (max-width: 1080px) {
  .portal-layout.with-sidebar {
    grid-template-columns: 1fr;
  }
  .portal-grid {
    grid-template-columns: 1fr;
  }
}

.card-pad {
  padding: 22px;
}

@media (max-width: 640px) {
  .card-pad {
    padding: 16px;
  }
}

.section-head {
  display: flex;
  gap: 12px;
  align-items: flex-start;
  margin-bottom: 18px;
}

.section-head h2 {
  margin: 0;
  font-size: 17.5px;
  font-weight: 650;
}

.section-head p {
  margin: 4px 0 0;
  font-size: 12.5px;
  color: var(--text-muted);
}

.section-icon {
  width: 36px;
  height: 36px;
  border-radius: 10px;
  background-color: var(--accent-soft);
  color: var(--accent-primary);
  display: grid;
  place-items: center;
  flex-shrink: 0;
}

.form-stack {
  display: flex;
  flex-direction: column;
  gap: 13px;
}

.field-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}

@media (max-width: 600px) {
  .field-row {
    grid-template-columns: 1fr;
  }
}

.field-group {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.field-group span {
  font-size: 13px;
  font-weight: 500;
  color: var(--text-secondary);
}

.submit-btn {
  width: 100%;
  padding: 11px 16px;
}

.submit-progress-stack {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.alert-box {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 12px;
  border-radius: 10px;
  font-size: 13px;
}

.alert-error {
  background-color: var(--status-danger-soft);
  color: var(--status-danger);
}

.receipt-box {
  margin-top: 16px;
  padding: 14px;
  border-radius: 12px;
  background-color: var(--bg-surface-muted);
  border: 1px solid var(--border-subtle);
}

.receipt-top {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.receipt-no {
  font-size: 14px;
  font-weight: 700;
}

.btn-compact {
  padding: 5px 10px;
  font-size: 12px;
  margin-left: auto;
  min-height: 30px;
}

.receipt-tip {
  margin: 8px 0 0;
  font-size: 12.5px;
  color: var(--text-secondary);
}

.lookup-result {
  margin-top: 16px;
  padding: 16px;
  border-radius: 12px;
  background-color: var(--bg-surface-muted);
  border: 1px solid var(--border-subtle);
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.result-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
}

.result-no {
  font-size: 14px;
  font-weight: 700;
}

.result-block .block-label {
  font-size: 12px;
  color: var(--text-muted);
  margin-bottom: 4px;
}

.result-block .block-text {
  margin: 0;
  font-size: 13.5px;
  white-space: pre-wrap;
}

.result-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  font-size: 12px;
  color: var(--text-muted);
  padding-top: 8px;
  border-top: 1px solid var(--border-subtle);
}
</style>
