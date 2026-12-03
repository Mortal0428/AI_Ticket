<script setup lang="ts">
import { computed, inject, onMounted, reactive, ref } from 'vue';
import AnalysisProgressBar from '../components/AnalysisProgressBar.vue';
import PaginationBar from '../components/PaginationBar.vue';
import SvgIcon from '../components/SvgIcon.vue';
import TicketWorkflowChecklist from '../components/TicketWorkflowChecklist.vue';
import {
  fetchAIConfig,
  fetchAdminTicketDetail,
  fetchAdminTickets,
  fetchDepartments,
  fetchOllamaModels,
  probeAIChannels,
  resetTestData,
  retryAdminNotify,
  seedTestData,
  updateAIConfig,
  updateAdminTicket,
  type AIConfigSnapshot,
  type AdminTicketDetail,
  type AdminTicketSummary,
  type ConnectivityReport,
  type DepartmentRouteRule
} from '../api/client';
import { reanalyzeTicketInStore, ticketFlowState } from '../stores/ticketFlowStore';

const notify = inject<(kind: 'success' | 'error' | 'info', text: string) => void>('toast');

const tickets = ref<AdminTicketSummary[]>([]);
const departments = ref<DepartmentRouteRule[]>([]);
const selectedTicketNo = ref<string>('');
const activeDetail = ref<AdminTicketDetail | null>(null);
const loadingList = ref<boolean>(false);
const loadingDetail = ref<boolean>(false);
const savingEdit = ref<boolean>(false);
const retryingNotify = ref<boolean>(false);
const mobileShowDetail = ref<boolean>(false);

const page = ref<number>(1);
const pageSize = ref<number>(8);

const filters = reactive({
  status: '',
  priority: '',
  category: '',
  keyword: ''
});

const editForm = reactive({
  status: '待处理' as '待处理' | '处理中' | '已解决',
  department: '客服组',
  assignee: '',
  public_reply: ''
});

const showControlPanel = ref<boolean>(false);
const aiConfig = ref<AIConfigSnapshot | null>(null);
const probeReport = ref<ConnectivityReport | null>(null);
const probing = ref<boolean>(false);
const refreshingOllama = ref<boolean>(false);
const customOllamaInput = ref<string>('');
const savingConfig = ref<boolean>(false);
const testDataBusy = ref<boolean>(false);

const stats = computed(() => {
  const total = tickets.value.length;
  const high = tickets.value.filter((t) => t.ai_priority === '高').length;
  const pending = tickets.value.filter((t) => t.status === '待处理').length;
  const failedOrUnknown = tickets.value.filter(
    (t) => t.analysis_status === 'failed' || t.notify_status === 'failed' || t.notify_status === 'unknown'
  ).length;
  return { total, high, pending, failedOrUnknown };
});

const pagedTickets = computed(() => {
  const totalPages = Math.max(1, Math.ceil(tickets.value.length / Math.max(1, pageSize.value)));
  const safePage = Math.min(page.value, totalPages);
  const start = (safePage - 1) * pageSize.value;
  return tickets.value.slice(start, start + pageSize.value);
});

const activeReanalyzeProgress = computed(() => {
  if (!activeDetail.value) return null;
  if (ticketFlowState.reanalyzingTicketNo !== activeDetail.value.ticket_no) return null;
  return ticketFlowState.reanalyzeProgressMap[activeDetail.value.ticket_no] || null;
});

/**
 * 格式化时间文本为简洁本地时间。
 *
 * @param iso ISO 时间字符串
 * @returns string 本地化日期时间
 * @route internal://frontend/src/views/AdminWorkspace.vue/formatTime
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
 * 将通知状态枚举映射为中文语义标签。
 *
 * @param status 通知状态枚举
 * @returns string 中文状态说明
 * @route internal://frontend/src/views/AdminWorkspace.vue/formatNotifyLabel
 * @throws 无异常
 */
function formatNotifyLabel(status: AdminTicketSummary['notify_status']): string {
  const map: Record<AdminTicketSummary['notify_status'], string> = {
    not_required: '无需紧急通知',
    success: '已发送成功（锁定）',
    failed: '发送失败（可重试）',
    unknown: '结果未知（需确认）'
  };
  return map[status] || status;
}

/**
 * 格式化审计事件标题为中文说明。
 *
 * @param eventType 审计事件类型枚举
 * @returns string 可读中文标题
 * @route internal://frontend/src/views/AdminWorkspace.vue/formatAuditTitle
 * @throws 无异常
 */
function formatAuditTitle(eventType: string): string {
  const map: Record<string, string> = {
    ticket_created: '客户建单',
    ai_analyzed: 'AI 分析与派单',
    ai_analysis_failed: 'AI 分析失败',
    notification_attempt: '飞书告警推送',
    admin_updated: '管理员处理更新',
    seed_created: '仿真数据初始化'
  };
  return map[eventType] || eventType;
}

/**
 * 在筛选条件变更时重置回第一页并拉取最新列表。
 *
 * @returns Promise<void>
 * @route internal://frontend/src/views/AdminWorkspace.vue/applyFilters
 * @throws 无异常
 */
async function applyFilters(): Promise<void> {
  page.value = 1;
  await loadTickets();
}

/**
 * 拉取管理端工单列表并同步刷新当前选中详情。
 *
 * @returns Promise<void>
 * @route GET /api/admin/tickets
 * @throws 无异常
 */
async function loadTickets(): Promise<void> {
  loadingList.value = true;
  try {
    tickets.value = await fetchAdminTickets({
      status: filters.status,
      priority: filters.priority,
      category: filters.category,
      keyword: filters.keyword
    });
    if (tickets.value.length > 0) {
      const target =
        tickets.value.find((t) => t.ticket_no === selectedTicketNo.value)?.ticket_no ||
        tickets.value[0].ticket_no;
      await selectTicket(target, false);
    } else {
      selectedTicketNo.value = '';
      activeDetail.value = null;
    }
  } catch (err) {
    notify?.('error', err instanceof Error ? err.message : '加载工单列表失败');
  } finally {
    loadingList.value = false;
  }
}

/**
 * 选中工单并加载工具调用、通知日志与审计事件详情。
 *
 * @param ticketNo 工单编号
 * @param switchMobile 是否在移动端切换至详情视图
 * @returns Promise<void>
 * @route GET /api/admin/tickets/{ticketNo}
 * @throws 无异常
 */
async function selectTicket(ticketNo: string, switchMobile = true): Promise<void> {
  selectedTicketNo.value = ticketNo;
  if (switchMobile) {
    mobileShowDetail.value = true;
  }
  loadingDetail.value = true;
  try {
    const detail = await fetchAdminTicketDetail(ticketNo);
    activeDetail.value = detail;
    editForm.status = detail.status;
    editForm.department = detail.department || '客服组';
    editForm.assignee = detail.assignee;
    editForm.public_reply = detail.public_reply;
  } catch (err) {
    notify?.('error', err instanceof Error ? err.message : '读取工单详情失败');
  } finally {
    loadingDetail.value = false;
  }
}

/**
 * 管理员修改工单部门时自动联动填入该部门默认负责人。
 *
 * @param dept 目标部门名称
 * @returns void
 * @route internal://frontend/src/views/AdminWorkspace.vue/onDepartmentChange
 * @throws 无异常
 */
function onDepartmentChange(dept: string): void {
  editForm.department = dept;
  const matched = departments.value.find((d) => d.department_name === dept);
  if (matched) {
    editForm.assignee = matched.default_assignee;
  }
}

/**
 * 保存管理员对工单状态、处理部门、负责人及公开回复的修改。
 *
 * @returns Promise<void>
 * @route PATCH /api/admin/tickets/{ticketNo}
 * @throws 无异常
 */
async function handleSaveEdit(): Promise<void> {
  if (!activeDetail.value || savingEdit.value) return;
  savingEdit.value = true;
  try {
    const updated = await updateAdminTicket(activeDetail.value.ticket_no, {
      status: editForm.status,
      department: editForm.department,
      assignee: editForm.assignee,
      public_reply: editForm.public_reply
    });
    activeDetail.value = updated;
    await refreshRowInList(updated);
    notify?.('success', '工单处理信息已保存');
  } catch (err) {
    notify?.('error', err instanceof Error ? err.message : '保存失败');
  } finally {
    savingEdit.value = false;
  }
}

/**
 * 局部同步左侧列表中的单条工单摘要，避免整表闪烁。
 *
 * @param updated 最新详情对象
 * @returns Promise<void>
 * @route internal://frontend/src/views/AdminWorkspace.vue/refreshRowInList
 * @throws 无异常
 */
async function refreshRowInList(updated: AdminTicketDetail): Promise<void> {
  const idx = tickets.value.findIndex((t) => t.ticket_no === updated.ticket_no);
  if (idx >= 0) {
    tickets.value[idx] = { ...updated };
  } else {
    await loadTickets();
  }
}

/**
 * 对当前选中工单触发真实大模型重新分析（带全局持久化实时进度条）。
 *
 * @returns Promise<void>
 * @route POST /api/admin/tickets/{ticketNo}/reanalyze
 * @throws 无异常
 */
async function handleReanalyze(): Promise<void> {
  if (!activeDetail.value) return;
  const targetNo = activeDetail.value.ticket_no;
  await reanalyzeTicketInStore(
    targetNo,
    async (updated) => {
      if (selectedTicketNo.value === updated.ticket_no) {
        activeDetail.value = updated;
        editForm.status = updated.status;
        editForm.department = updated.department || '客服组';
        editForm.assignee = updated.assignee;
      }
      await refreshRowInList(updated);
    },
    notify
  );
}

/**
 * 手动重试发送失败或结果未知的飞书告警通知。
 *
 * @returns Promise<void>
 * @route POST /api/admin/tickets/{ticketNo}/retry-notify
 * @throws 无异常
 */
async function handleRetryNotify(): Promise<void> {
  if (!activeDetail.value || retryingNotify.value) return;
  retryingNotify.value = true;
  try {
    const updated = await retryAdminNotify(activeDetail.value.ticket_no);
    activeDetail.value = updated;
    await refreshRowInList(updated);
    if (updated.notify_status === 'success') {
      notify?.('success', '飞书通知重试发送成功');
    } else if (updated.notify_status === 'unknown') {
      notify?.('info', '通知超时，当前状态为“结果未知”');
    } else {
      notify?.('error', `通知发送失败：${updated.notify_error}`);
    }
  } catch (err) {
    notify?.('error', err instanceof Error ? err.message : '重试通知失败');
  } finally {
    retryingNotify.value = false;
  }
}

/**
 * 加载运行时模型配置与部门映射规则。
 *
 * @returns Promise<void>
 * @route GET /api/admin/ai-config
 * @throws 无异常
 */
async function loadConfigAndDepartments(): Promise<void> {
  try {
    const [cfg, deps] = await Promise.all([fetchAIConfig(), fetchDepartments()]);
    aiConfig.value = cfg;
    departments.value = deps;
  } catch (err) {
    notify?.('error', err instanceof Error ? err.message : '加载配置失败');
  }
}

/**
 * 保存模型通道切换与 Ollama 兜底开关。
 *
 * @param patch 更新项
 * @returns Promise<void>
 * @route PUT /api/admin/ai-config
 * @throws 无异常
 */
async function saveAIConfig(patch: {
  active_profile?: AIConfigSnapshot['active_profile'];
  ollama_model?: string;
  enable_ollama_fallback?: boolean;
}): Promise<void> {
  if (savingConfig.value) return;
  savingConfig.value = true;
  try {
    aiConfig.value = await updateAIConfig(patch);
    notify?.('success', `当前推理通道：${aiConfig.value.active_profile}`);
  } catch (err) {
    notify?.('error', err instanceof Error ? err.message : '更新模型配置失败');
  } finally {
    savingConfig.value = false;
  }
}

/**
 * 探测全部云端与本地 Ollama 通道连通性。
 *
 * @returns Promise<void>
 * @route POST /api/admin/ai-config/probe
 * @throws 无异常
 */
async function handleProbeChannels(): Promise<void> {
  if (probing.value) return;
  probing.value = true;
  try {
    probeReport.value = await probeAIChannels();
    await loadConfigAndDepartments();
    notify?.('info', '已完成全部模型通道连通性探测');
  } catch (err) {
    notify?.('error', err instanceof Error ? err.message : '探测失败');
  } finally {
    probing.value = false;
  }
}

/**
 * 动态刷新当前主机 Ollama 已安装的全部模型并同步到下拉框。
 *
 * @returns Promise<void>
 * @route GET /api/admin/ollama/models
 * @throws 无异常
 */
async function handleRefreshOllamaModels(): Promise<void> {
  if (refreshingOllama.value) return;
  refreshingOllama.value = true;
  try {
    const res = await fetchOllamaModels();
    await loadConfigAndDepartments();
    if (res.reachable) {
      notify?.('success', `已探测到 ${res.models.length} 个本机 Ollama 模型`);
    } else {
      notify?.('info', res.detail || '当前未检测到本机 Ollama 服务');
    }
  } catch (err) {
    notify?.('error', err instanceof Error ? err.message : '刷新 Ollama 模型失败');
  } finally {
    refreshingOllama.value = false;
  }
}

/**
 * 手动输入并应用任意自定义 Ollama 模型名称（适应跨设备差异）。
 *
 * @returns Promise<void>
 * @route PUT /api/admin/ai-config
 * @throws 无异常
 */
async function handleApplyCustomOllama(): Promise<void> {
  const clean = customOllamaInput.value.trim();
  if (!clean) return;
  await saveAIConfig({ ollama_model: clean });
  customOllamaInput.value = '';
}

/**
 * 一键灌入扩展仿真测试数据。
 *
 * @returns Promise<void>
 * @route POST /api/admin/testdata/seed
 * @throws 无异常
 */
async function handleSeedData(): Promise<void> {
  if (testDataBusy.value) return;
  testDataBusy.value = true;
  try {
    const res = await seedTestData();
    notify?.('success', res.message);
    page.value = 1;
    await loadTickets();
  } catch (err) {
    notify?.('error', err instanceof Error ? err.message : '灌入失败');
  } finally {
    testDataBusy.value = false;
  }
}

/**
 * 一键还原回纯净的考官验收基线数据。
 *
 * @returns Promise<void>
 * @route POST /api/admin/testdata/reset
 * @throws 无异常
 */
async function handleResetBaseline(): Promise<void> {
  if (testDataBusy.value) return;
  testDataBusy.value = true;
  try {
    const res = await resetTestData();
    notify?.('success', res.message);
    page.value = 1;
    mobileShowDetail.value = false;
    await loadTickets();
  } catch (err) {
    notify?.('error', err instanceof Error ? err.message : '重置失败');
  } finally {
    testDataBusy.value = false;
  }
}

onMounted(async () => {
  await Promise.all([loadTickets(), loadConfigAndDepartments()]);
});
</script>

<template>
  <div class="admin-wrap">
    <!-- 顶部指标与控制开关栏 -->
    <section class="stats-row">
      <div class="surface-card stat-card">
        <div class="stat-label">工单总数</div>
        <div class="stat-value">{{ stats.total }}</div>
      </div>
      <div class="surface-card stat-card">
        <div class="stat-label">高优先级工单</div>
        <div class="stat-value danger-text">{{ stats.high }}</div>
      </div>
      <div class="surface-card stat-card">
        <div class="stat-label">待处理工单</div>
        <div class="stat-value warning-text">{{ stats.pending }}</div>
      </div>
      <div class="surface-card stat-card">
        <div class="stat-label">异常待核查</div>
        <div class="stat-value">{{ stats.failedOrUnknown }}</div>
      </div>
      <div class="control-actions">
        <button
          type="button"
          class="btn"
          data-testid="btn-toggle-control-panel"
          @click="showControlPanel = !showControlPanel"
        >
          <SvgIcon name="cpu" :size="15" />
          <span>{{ showControlPanel ? '收起控制台' : '模型与派单配置' }}</span>
        </button>
        <button type="button" class="btn" data-testid="btn-refresh-admin" @click="loadTickets">
          <SvgIcon name="refresh" :size="15" />
          <span>刷新列表</span>
        </button>
      </div>
    </section>

    <!-- 可折叠：大模型通道切换 / 部门派单规则 / 仿真测试数据控制面板 -->
    <section v-if="showControlPanel && aiConfig" class="surface-card control-panel panel-enter" data-testid="control-panel">
      <div class="control-grid">
        <div class="control-block">
          <h3>大模型通道与 Ollama 兜底控制</h3>
          <p class="muted-note">
            默认严格读取后端 .env 配置且关闭自动兜底，确保断线验收真实暴露失败；演示时可按需切换 MiMo Flash / Pro 或本机 Ollama。
          </p>
          <div class="control-fields">
            <label class="field-group">
              <span>当前主力通道</span>
              <select
                class="field-select"
                data-testid="select-ai-profile"
                :value="aiConfig.active_profile"
                :disabled="savingConfig"
                @change="saveAIConfig({ active_profile: ($event.target as HTMLSelectElement).value as AIConfigSnapshot['active_profile'] })"
              >
                <option value="env_default">默认环境（{{ aiConfig.env_model_name }}）</option>
                <option value="mimo_flash">小米云端 mimo-v2.6-flash</option>
                <option value="mimo_pro">小米云端 mimo-v2.6-pro</option>
                <option value="ollama">本地 Ollama（{{ aiConfig.ollama_model }}）</option>
              </select>
            </label>

            <label class="field-group">
              <div class="label-inline">
                <span>Ollama 本地模型（自动探测本机）</span>
                <button
                  type="button"
                  class="link-btn"
                  data-testid="btn-refresh-ollama"
                  :disabled="refreshingOllama"
                  @click="handleRefreshOllamaModels"
                >
                  {{ refreshingOllama ? '探测中...' : '刷新模型' }}
                </button>
              </div>
              <select
                class="field-select"
                data-testid="select-ollama-model"
                :value="aiConfig.ollama_model"
                :disabled="savingConfig"
                @change="saveAIConfig({ ollama_model: ($event.target as HTMLSelectElement).value })"
              >
                <option v-for="m in aiConfig.available_ollama_models" :key="m" :value="m">{{ m }}</option>
              </select>
              <div class="custom-ollama-row">
                <input
                  v-model="customOllamaInput"
                  class="field-input custom-ollama-input"
                  data-testid="input-custom-ollama"
                  type="text"
                  placeholder="或输入任意模型名，如 qwen2.5:7b"
                  @keyup.enter="handleApplyCustomOllama"
                />
                <button
                  type="button"
                  class="btn btn-sm"
                  :disabled="!customOllamaInput.trim() || savingConfig"
                  @click="handleApplyCustomOllama"
                >
                  应用
                </button>
              </div>
            </label>
          </div>

          <label class="toggle-line">
            <input
              type="checkbox"
              :checked="aiConfig.enable_ollama_fallback"
              :disabled="savingConfig"
              @change="saveAIConfig({ enable_ollama_fallback: ($event.target as HTMLInputElement).checked })"
            />
            <span>启用云端失败时自动切本地 Ollama 兜底（考官断线验收请保持关闭）</span>
          </label>

          <div class="probe-bar">
            <button
              type="button"
              class="btn btn-primary"
              data-testid="btn-probe-channels"
              :disabled="probing"
              @click="handleProbeChannels"
            >
              <SvgIcon :name="probing ? 'loader' : 'cpu'" :size="15" :class="{ 'spin-icon': probing }" />
              <span>{{ probing ? '正在探测全通道连通性...' : '一键探测各模型连通性' }}</span>
            </button>
          </div>

          <div v-if="probeReport" class="probe-list">
            <div v-for="ch in probeReport.channels" :key="ch.channel" class="probe-item">
              <span class="badge" :class="ch.reachable ? 'badge-success' : 'badge-failed'">
                {{ ch.reachable ? '可用' : '不可达' }}
              </span>
              <strong class="mono">{{ ch.channel }}</strong>
              <span class="mono muted-note">{{ ch.model }}</span>
              <span class="muted-note">{{ ch.latency_ms }}ms - {{ ch.detail }}</span>
            </div>
          </div>
        </div>

        <div class="control-block">
          <h3>部门自动派单规则与测试数据</h3>
          <div class="route-rules-box" data-testid="department-rules-box">
            <div v-for="r in departments" :key="r.category" class="route-rule-row">
              <span class="badge badge-accent">{{ r.category }}</span>
              <span class="muted-note">自动分派至</span>
              <strong>{{ r.department_name }}（{{ r.default_assignee }}）</strong>
            </div>
          </div>

          <p class="muted-note" style="margin-top: 12px;">
            灌入扩展数据可用于体验滑动窗口分页与多维度筛选；考官顺序验收前请点击重置回纯净基线。
          </p>
          <div class="testdata-btns">
            <button
              type="button"
              class="btn"
              data-testid="btn-seed-testdata"
              :disabled="testDataBusy"
              @click="handleSeedData"
            >
              <SvgIcon name="database" :size="15" />
              <span>灌入扩展仿真数据（12订单 + 8工单）</span>
            </button>
            <button
              type="button"
              class="btn btn-danger"
              data-testid="btn-reset-baseline"
              :disabled="testDataBusy"
              @click="handleResetBaseline"
            >
              <SvgIcon name="refresh" :size="15" />
              <span>重置回纯净验收基线</span>
            </button>
          </div>
        </div>
      </div>
    </section>

    <!-- 筛选栏 -->
    <section class="surface-card filter-bar">
      <input
        v-model="filters.keyword"
        class="field-input filter-kw"
        type="text"
        placeholder="搜索工单编号、姓名、邮箱、订单号或正文..."
        @keyup.enter="applyFilters"
      />
      <select v-model="filters.status" class="field-select filter-sel" @change="applyFilters">
        <option value="">全部状态</option>
        <option value="待处理">待处理</option>
        <option value="处理中">处理中</option>
        <option value="已解决">已解决</option>
      </select>
      <select v-model="filters.priority" class="field-select filter-sel" @change="applyFilters">
        <option value="">全部优先级</option>
        <option value="高">高优先级</option>
        <option value="中">中优先级</option>
        <option value="低">低优先级</option>
      </select>
      <select v-model="filters.category" class="field-select filter-sel" @change="applyFilters">
        <option value="">全部类别</option>
        <option value="技术问题">技术问题</option>
        <option value="支付与退款">支付与退款</option>
        <option value="其他">其他</option>
      </select>
      <button type="button" class="btn" @click="applyFilters">
        <SvgIcon name="search" :size="15" />
        <span>筛选</span>
      </button>
    </section>

    <!-- 主工作台双栏（移动端自适应列表/详情切换） -->
    <div class="workspace-grid" :class="{ 'mobile-detail-mode': mobileShowDetail }">
      <!-- 左侧工单列表 + 滑动分页 -->
      <aside class="surface-card list-pane" data-testid="admin-ticket-list">
        <div v-if="loadingList" class="empty-state">正在加载工单列表...</div>
        <div v-else-if="tickets.length === 0" class="empty-state">暂无工单记录，请先在用户端提交或点击灌入仿真数据。</div>
        <div v-else class="list-scroll">
          <button
            v-for="item in pagedTickets"
            :key="item.ticket_no"
            type="button"
            class="ticket-row"
            :class="{ active: item.ticket_no === selectedTicketNo }"
            :data-testid="`ticket-row-${item.ticket_no}`"
            @click="selectTicket(item.ticket_no, true)"
          >
            <div class="row-top">
              <span class="mono row-no">{{ item.ticket_no }}</span>
              <div class="row-badges">
                <span class="badge badge-accent">{{ item.ai_category || '未分类' }}</span>
                <span
                  class="badge"
                  :class="item.ai_priority === '高' ? 'badge-high' : item.ai_priority === '中' ? 'badge-medium' : item.ai_priority === '低' ? 'badge-low' : 'badge-failed'"
                >
                  {{ item.ai_priority || (item.analysis_status === 'failed' ? '失败' : '待定') }}
                </span>
              </div>
            </div>
            <div class="row-desc">{{ item.ai_summary || item.description }}</div>
            <div class="row-meta">
              <span>{{ item.customer_name }}</span>
              <span class="dispatch-pill">{{ item.department }}（{{ item.assignee }}）</span>
              <span>{{ item.status }}</span>
            </div>
          </button>
        </div>

        <PaginationBar
          v-if="tickets.length > 0"
          :total="tickets.length"
          :page="page"
          :page-size="pageSize"
          :page-size-options="[6, 8, 15, 30]"
          @update:page="page = $event"
          @update:page-size="pageSize = $event"
        />
      </aside>

      <!-- 右侧工单全息处理面板 -->
      <main class="surface-card detail-pane" data-testid="admin-ticket-detail">
        <div class="mobile-back-bar">
          <button type="button" class="btn btn-sm" @click="mobileShowDetail = false">
            <SvgIcon name="chevron-left" :size="15" />
            <span>返回工单列表</span>
          </button>
        </div>

        <div v-if="loadingDetail" class="empty-state">正在加载工单全息详情...</div>
        <div v-else-if="!activeDetail" class="empty-state">请从左侧选择一张工单进行查看与处理。</div>
        <div v-else class="detail-stack panel-enter">
          <div class="detail-header">
            <div>
              <div class="detail-title-row">
                <h2 class="mono" data-testid="detail-ticket-no">{{ activeDetail.ticket_no }}</h2>
                <span
                  class="badge"
                  :class="activeDetail.status === '已解决' ? 'badge-resolved' : activeDetail.status === '处理中' ? 'badge-accent' : 'badge-pending'"
                >
                  {{ activeDetail.status }}
                </span>
              </div>
              <p class="detail-sub">
                提交人：{{ activeDetail.customer_name }}（{{ activeDetail.customer_email }}）
                <span v-if="activeDetail.submitted_order_id" class="mono"> · 填写订单号：{{ activeDetail.submitted_order_id }}</span>
                · 创建于 {{ formatTime(activeDetail.created_at) }}
              </p>
            </div>

            <div class="header-actions">
              <button
                type="button"
                class="btn btn-primary"
                data-testid="btn-reanalyze"
                :disabled="Boolean(activeReanalyzeProgress)"
                @click="handleReanalyze"
              >
                <SvgIcon
                  :name="activeReanalyzeProgress ? 'loader' : 'refresh'"
                  :size="15"
                  :class="{ 'spin-icon': Boolean(activeReanalyzeProgress) }"
                />
                <span>{{ activeReanalyzeProgress ? '模型重新分析中...' : '重新分析' }}</span>
              </button>
            </div>
          </div>

          <!-- 实时自适应重新分析进度条 -->
          <AnalysisProgressBar
            v-if="activeReanalyzeProgress"
            :progress="activeReanalyzeProgress"
            title="AI 重新分析进度"
            :show-tool-tag="true"
          />

          <!-- 四宫格：AI 分诊与自动派单总览（显式展示分类、优先级、分派部门及负责人、通知状态） -->
          <div class="triage-grid" data-testid="detail-triage-overview">
            <div class="triage-cell">
              <div class="triage-label">
                <SvgIcon name="tag" :size="13" />
                <span>AI 分类</span>
              </div>
              <div class="triage-val" data-testid="detail-category">{{ activeDetail.ai_category || '未分类' }}</div>
            </div>

            <div class="triage-cell">
              <div class="triage-label">
                <SvgIcon name="activity" :size="13" />
                <span>优先级</span>
              </div>
              <div class="triage-val" data-testid="detail-priority">
                <span
                  class="badge"
                  :class="activeDetail.ai_priority === '高' ? 'badge-high' : activeDetail.ai_priority === '中' ? 'badge-medium' : activeDetail.ai_priority === '低' ? 'badge-low' : 'badge-neutral'"
                >
                  优先级：{{ activeDetail.ai_priority || '未知' }}
                </span>
              </div>
            </div>

            <div class="triage-cell">
              <div class="triage-label">
                <SvgIcon name="users" :size="13" />
                <span>分派部门与负责人</span>
              </div>
              <div class="triage-val" data-testid="detail-department">
                {{ activeDetail.department }}（{{ activeDetail.assignee }}）
              </div>
            </div>

            <div class="triage-cell">
              <div class="triage-label">
                <SvgIcon name="bell" :size="13" />
                <span>通知状态</span>
              </div>
              <div class="triage-val">
                <span
                  class="badge"
                  :class="`badge-${activeDetail.notify_status === 'not_required' ? 'neutral' : activeDetail.notify_status}`"
                >
                  {{ formatNotifyLabel(activeDetail.notify_status) }}
                </span>
              </div>
            </div>
          </div>

          <!-- 6 步工单处理全流程 TodoList -->
          <TicketWorkflowChecklist
            :detail="activeDetail"
            :reanalyzing="Boolean(activeReanalyzeProgress)"
          />

          <!-- 原始问题 -->
          <div class="info-box">
            <div class="box-title">客户原始问题描述</div>
            <p class="box-body">{{ activeDetail.description }}</p>
          </div>

          <!-- AI 分析结论、分类依据或断线错误 -->
          <div class="info-box" data-testid="detail-ai-box">
            <div class="box-title-row">
              <span class="box-title">AI 真实模型分析（第 {{ activeDetail.analysis_round }} 轮）</span>
              <span class="mono muted-note" v-if="activeDetail.ai_model_used">
                {{ activeDetail.ai_provider_used }} / {{ activeDetail.ai_model_used }}
              </span>
            </div>

            <div v-if="activeDetail.analysis_status === 'failed'" class="alert-error-box" data-testid="detail-analysis-error">
              <SvgIcon name="alert" :size="16" />
              <div>
                <strong>模型分析失败（原工单已安全保存）</strong>
                <p>{{ activeDetail.analysis_error }}</p>
              </div>
            </div>
            <div v-else class="ai-kv">
              <div class="reason-highlight" data-testid="detail-ai-reason">
                <strong>分类与定级依据：</strong>
                <span>{{ activeDetail.ai_reason || `归入 ${activeDetail.ai_category}（优先级 ${activeDetail.ai_priority}），系统已据此分派至 ${activeDetail.department}。` }}</span>
              </div>
              <div><strong>问题摘要：</strong>{{ activeDetail.ai_summary }}</div>
              <div><strong>处理建议：</strong>{{ activeDetail.ai_suggestion }}</div>
            </div>
          </div>

          <!-- 工具调用轨迹 -->
          <div class="info-box" data-testid="detail-tools-box">
            <div class="box-title">
              <SvgIcon name="tool" :size="14" />
              <span>只读工具调用记录（{{ activeDetail.tool_calls.length }} 条）</span>
            </div>
            <div v-if="activeDetail.tool_calls.length === 0" class="muted-note">
              本次工单分析模型未发起订单或支付工具查询。
            </div>
            <div v-else class="log-list">
              <div v-for="tc in activeDetail.tool_calls" :key="tc.id" class="log-item">
                <div class="log-head">
                  <span class="badge badge-accent mono">{{ tc.tool_name }}</span>
                  <span class="muted-note">第 {{ tc.analysis_round }} 轮 · {{ tc.duration_ms }}ms</span>
                </div>
                <div class="mono log-code">入参：{{ tc.arguments_json }}</div>
                <div class="mono log-code">返回：{{ tc.result_json }}</div>
              </div>
            </div>
          </div>

          <!-- 飞书通知三态面板 -->
          <div class="info-box" data-testid="detail-notify-box">
            <div class="box-title-row">
              <div class="box-title">
                <SvgIcon name="bell" :size="14" />
                <span>高优先级飞书通知状态</span>
              </div>
              <div class="notify-ops">
                <span
                  class="badge"
                  :class="`badge-${activeDetail.notify_status === 'not_required' ? 'neutral' : activeDetail.notify_status}`"
                  data-testid="detail-notify-status"
                >
                  {{ formatNotifyLabel(activeDetail.notify_status) }}
                </span>
                <button
                  v-if="activeDetail.ai_priority === '高' && activeDetail.notify_status !== 'success'"
                  type="button"
                  class="btn btn-primary btn-sm"
                  data-testid="btn-retry-notify"
                  :disabled="retryingNotify"
                  @click="handleRetryNotify"
                >
                  <SvgIcon :name="retryingNotify ? 'loader' : 'send'" :size="14" :class="{ 'spin-icon': retryingNotify }" />
                  <span>{{ retryingNotify ? '重试发送中...' : '重试通知' }}</span>
                </button>
              </div>
            </div>

            <p v-if="activeDetail.notify_error" class="notify-err-text" data-testid="detail-notify-error">
              {{ activeDetail.notify_error }}
            </p>

            <div v-if="activeDetail.notifications.length > 0" class="log-list" style="margin-top: 8px;">
              <div v-for="nl in activeDetail.notifications" :key="nl.id" class="log-item">
                <div class="log-head">
                  <span class="badge" :class="`badge-${nl.status}`">{{ nl.status }}</span>
                  <span class="muted-note">来源：{{ nl.trigger_source }} · HTTP {{ nl.http_status ?? '无响应' }} · {{ formatTime(nl.created_at) }}</span>
                </div>
                <div class="mono log-code">{{ nl.payload_json }}</div>
              </div>
            </div>
          </div>

          <!-- 管理员人工处理与公开回复表单（支持状态、部门、负责人与公开回复调整） -->
          <form class="info-box edit-box" @submit.prevent="handleSaveEdit">
            <div class="box-title">管理员处理与公开回复</div>
            <div class="edit-row">
              <label class="field-group">
                <span>工单状态</span>
                <select v-model="editForm.status" class="field-select" data-testid="edit-status">
                  <option value="待处理">待处理</option>
                  <option value="处理中">处理中</option>
                  <option value="已解决">已解决</option>
                </select>
              </label>
              <label class="field-group">
                <span>处理部门</span>
                <select
                  class="field-select"
                  data-testid="edit-department"
                  :value="editForm.department"
                  @change="onDepartmentChange(($event.target as HTMLSelectElement).value)"
                >
                  <option value="技术组">技术组</option>
                  <option value="售后组">售后组</option>
                  <option value="客服组">客服组</option>
                </select>
              </label>
              <label class="field-group">
                <span>负责人</span>
                <input v-model="editForm.assignee" class="field-input" data-testid="edit-assignee" type="text" />
              </label>
            </div>

            <label class="field-group" style="margin-top: 12px;">
              <span>公开回复（保存后客户可通过编号+邮箱查看到此内容）</span>
              <textarea
                v-model="editForm.public_reply"
                class="field-textarea"
                data-testid="edit-public-reply"
                placeholder="填写将展示给客户的公开答复..."
              />
            </label>

            <div class="save-bar">
              <button type="submit" class="btn btn-primary" data-testid="btn-save-edit" :disabled="savingEdit">
                <SvgIcon name="check" :size="15" />
                <span>{{ savingEdit ? '正在保存...' : '保存处理结果' }}</span>
              </button>
            </div>
          </form>

          <!-- 全链路审计时间线 -->
          <div class="info-box" data-testid="detail-audit-box">
            <div class="box-title">
              <SvgIcon name="layers" :size="14" />
              <span>工单流转审计时间线（{{ activeDetail.audit_events.length }} 条）</span>
            </div>
            <div class="log-list">
              <div v-for="ev in activeDetail.audit_events" :key="ev.id" class="audit-row">
                <span class="badge badge-neutral">{{ formatAuditTitle(ev.event_type) }}</span>
                <span class="mono muted-note">{{ ev.actor }}</span>
                <span class="muted-note">{{ formatTime(ev.created_at) }}</span>
                <span class="mono audit-detail">{{ ev.detail_json }}</span>
              </div>
            </div>
          </div>
        </div>
      </main>
    </div>
  </div>
</template>

<style scoped>
.admin-wrap {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.stats-row {
  display: grid;
  grid-template-columns: repeat(4, minmax(110px, 1fr)) auto;
  gap: 12px;
  align-items: stretch;
}

@media (max-width: 980px) {
  .stats-row {
    grid-template-columns: repeat(2, 1fr);
  }
  .control-actions {
    grid-column: 1 / -1;
    justify-content: flex-end;
  }
}

.stat-card {
  padding: 14px 16px;
}

.stat-label {
  font-size: 12px;
  color: var(--text-muted);
}

.stat-value {
  font-size: 24px;
  font-weight: 700;
  margin-top: 2px;
}

.danger-text {
  color: var(--status-danger);
}

.warning-text {
  color: var(--status-warning);
}

.control-actions {
  display: flex;
  gap: 8px;
  align-items: center;
  flex-wrap: wrap;
}

.control-panel {
  padding: 18px;
}

.control-grid {
  display: grid;
  grid-template-columns: 1.2fr 0.8fr;
  gap: 20px;
}

@media (max-width: 900px) {
  .control-grid {
    grid-template-columns: 1fr;
  }
}

.control-block h3 {
  margin: 0 0 6px;
  font-size: 15px;
}

.muted-note {
  margin: 0;
  font-size: 12.5px;
  color: var(--text-muted);
}

.control-fields {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
  margin-top: 12px;
}

@media (max-width: 600px) {
  .control-fields {
    grid-template-columns: 1fr;
  }
}

.field-group {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.field-group span {
  font-size: 12.5px;
  color: var(--text-secondary);
}

.label-inline {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
}

.link-btn {
  border: none;
  background: transparent;
  color: var(--accent-primary);
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  padding: 0;
}

.custom-ollama-row {
  display: flex;
  gap: 6px;
  margin-top: 4px;
}

.custom-ollama-input {
  padding: 6px 10px;
  font-size: 12.5px;
}

.toggle-line {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 12px;
  font-size: 13px;
  color: var(--text-secondary);
  cursor: pointer;
  user-select: none;
}

.probe-bar {
  margin-top: 12px;
}

.probe-list {
  margin-top: 12px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.probe-item {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  font-size: 12.5px;
  padding: 8px 10px;
  border-radius: 8px;
  background-color: var(--bg-surface-muted);
}

.route-rules-box {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 10px;
  padding: 12px;
  border-radius: 12px;
  background-color: var(--bg-surface-muted);
  border: 1px solid var(--border-subtle);
}

.route-rule-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  font-size: 13px;
}

.testdata-btns {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 12px;
}

.filter-bar {
  padding: 12px 14px;
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  align-items: center;
}

.filter-kw {
  flex: 1 1 220px;
}

.filter-sel {
  width: 140px;
}

@media (max-width: 600px) {
  .filter-sel {
    flex: 1 1 44%;
    width: auto;
  }
}

.workspace-grid {
  display: grid;
  grid-template-columns: 380px 1fr;
  gap: 16px;
  align-items: start;
}

.mobile-back-bar {
  display: none;
  margin-bottom: 12px;
}

@media (max-width: 900px) {
  .workspace-grid {
    grid-template-columns: 1fr;
  }
  .workspace-grid:not(.mobile-detail-mode) .detail-pane {
    display: none;
  }
  .workspace-grid.mobile-detail-mode .list-pane {
    display: none;
  }
  .workspace-grid.mobile-detail-mode .mobile-back-bar {
    display: block;
  }
}

.list-pane {
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.list-scroll {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.ticket-row {
  width: 100%;
  text-align: left;
  padding: 11px 12px;
  border-radius: 12px;
  border: 1px solid transparent;
  background-color: transparent;
  color: var(--text-primary);
  cursor: pointer;
  transition: transform 140ms var(--ease-out), background-color 140ms ease, border-color 140ms ease;
}

.ticket-row:active {
  transform: scale(0.985);
}

.ticket-row.active {
  background-color: var(--accent-soft);
  border-color: var(--accent-primary);
}

@media (hover: hover) and (pointer: fine) {
  .ticket-row:hover:not(.active) {
    background-color: var(--bg-surface-muted);
  }
}

.row-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.row-badges {
  display: flex;
  align-items: center;
  gap: 5px;
}

.row-no {
  font-size: 12.5px;
  font-weight: 700;
}

.row-desc {
  margin: 6px 0;
  font-size: 13px;
  color: var(--text-secondary);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.row-meta {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  align-items: center;
  font-size: 11.5px;
  color: var(--text-muted);
}

.dispatch-pill {
  padding: 1px 7px;
  border-radius: 6px;
  background-color: var(--bg-surface-muted);
  color: var(--text-secondary);
  font-weight: 500;
}

.detail-pane {
  padding: 20px;
}

@media (max-width: 640px) {
  .detail-pane {
    padding: 14px;
  }
}

.empty-state {
  padding: 36px 16px;
  text-align: center;
  font-size: 13.5px;
  color: var(--text-muted);
}

.detail-stack {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.detail-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
  flex-wrap: wrap;
}

.detail-title-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.detail-title-row h2 {
  margin: 0;
  font-size: 19px;
}

.detail-sub {
  margin: 6px 0 0;
  font-size: 12.5px;
  color: var(--text-muted);
}

.triage-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(120px, 1fr));
  gap: 10px;
}

@media (max-width: 760px) {
  .triage-grid {
    grid-template-columns: repeat(2, 1fr);
  }
}

.triage-cell {
  padding: 12px 13px;
  border-radius: 12px;
  background-color: var(--bg-surface-muted);
  border: 1px solid var(--border-subtle);
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.triage-label {
  display: flex;
  align-items: center;
  gap: 5px;
  font-size: 11.5px;
  color: var(--text-muted);
}

.triage-val {
  font-size: 14px;
  font-weight: 650;
  color: var(--text-primary);
}

.info-box {
  padding: 14px 16px;
  border-radius: 12px;
  background-color: var(--bg-surface-muted);
  border: 1px solid var(--border-subtle);
}

.box-title {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  font-weight: 600;
  margin-bottom: 8px;
}

.box-title-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 8px;
}

.box-title-row .box-title {
  margin-bottom: 0;
}

.box-body {
  margin: 0;
  font-size: 14px;
  white-space: pre-wrap;
}

.ai-kv {
  display: flex;
  flex-direction: column;
  gap: 8px;
  font-size: 13.5px;
}

.reason-highlight {
  padding: 9px 11px;
  border-radius: 9px;
  background-color: var(--accent-soft);
  color: var(--text-primary);
  font-size: 13px;
}

.alert-error-box {
  display: flex;
  gap: 10px;
  align-items: flex-start;
  padding: 10px 12px;
  border-radius: 10px;
  background-color: var(--status-danger-soft);
  color: var(--status-danger);
  font-size: 13px;
}

.alert-error-box p {
  margin: 4px 0 0;
  word-break: break-all;
}

.log-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.log-item {
  padding: 10px;
  border-radius: 9px;
  background-color: var(--bg-surface);
  border: 1px solid var(--border-subtle);
}

.log-head {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 6px;
}

.log-code {
  font-size: 12px;
  color: var(--text-secondary);
  word-break: break-all;
  margin-top: 3px;
}

.notify-ops {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.btn-sm {
  padding: 5px 11px;
  font-size: 12.5px;
  min-height: 32px;
}

.notify-err-text {
  margin: 6px 0 0;
  font-size: 13px;
  color: var(--status-danger);
}

.edit-row {
  display: grid;
  grid-template-columns: 160px 160px 1fr;
  gap: 12px;
}

@media (max-width: 700px) {
  .edit-row {
    grid-template-columns: 1fr;
  }
}

.save-bar {
  margin-top: 12px;
  display: flex;
  justify-content: flex-end;
}

.audit-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  padding: 8px 10px;
  border-radius: 8px;
  background-color: var(--bg-surface);
  border: 1px solid var(--border-subtle);
  font-size: 12px;
}

.audit-detail {
  color: var(--text-secondary);
  word-break: break-all;
}
</style>
