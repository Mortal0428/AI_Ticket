<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue';
import SvgIcon from './SvgIcon.vue';

/**
 * 系统内置使用说明书模态弹窗（覆盖用户端与管理端完整使用规范）。
 * 自动随路由定位默认篇章，支持 Esc 键或点击遮罩关闭并做好监听器销毁。
 */
const props = defineProps<{
  open: boolean;
  initialTab: 'customer' | 'admin';
}>();

const emit = defineEmits<{
  (e: 'close'): void;
}>();

const activeTab = ref<'customer' | 'admin'>(props.initialTab);

watch(
  () => [props.open, props.initialTab] as const,
  ([isOpen, tab]) => {
    if (isOpen) {
      activeTab.value = tab;
    }
  }
);

/**
 * 监听 Esc 按键快速关闭说明书弹窗。
 *
 * @param event 键盘事件
 * @returns void
 * @route internal://frontend/src/components/UserGuideModal.vue/onKeydown
 * @throws 无异常
 */
function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape' && props.open) {
    emit('close');
  }
}

onMounted(() => {
  window.addEventListener('keydown', onKeydown);
});

onUnmounted(() => {
  window.removeEventListener('keydown', onKeydown);
});
</script>

<template>
  <Teleport to="body">
    <div
      v-if="open"
      class="guide-backdrop"
      data-testid="user-guide-modal"
      @click.self="emit('close')"
    >
      <div class="surface-card guide-dialog panel-enter" role="dialog" aria-modal="true" aria-label="系统使用说明书">
        <div class="guide-header">
          <div class="guide-title">
            <div class="guide-badge">
              <SvgIcon name="book" :size="17" />
            </div>
            <div>
              <h2>AI Ticket 系统使用说明书</h2>
              <p>覆盖客户提单查询、AI 分诊派单、三态通知与本地模型自由切换</p>
            </div>
          </div>
          <button
            type="button"
            class="btn close-btn"
            data-testid="btn-close-guide"
            aria-label="关闭说明书"
            @click="emit('close')"
          >
            <SvgIcon name="x" :size="16" />
          </button>
        </div>

        <div class="guide-tabs no-select">
          <button
            type="button"
            class="guide-tab"
            :class="{ active: activeTab === 'customer' }"
            data-testid="guide-tab-customer"
            @click="activeTab = 'customer'"
          >
            <SvgIcon name="ticket" :size="15" />
            <span>用户端使用说明书</span>
          </button>
          <button
            type="button"
            class="guide-tab"
            :class="{ active: activeTab === 'admin' }"
            data-testid="guide-tab-admin"
            @click="activeTab = 'admin'"
          >
            <SvgIcon name="cpu" :size="15" />
            <span>管理端使用说明书</span>
          </button>
        </div>

        <div class="guide-body">
          <!-- 用户端指南 -->
          <div v-if="activeTab === 'customer'" class="guide-section" data-testid="guide-content-customer">
            <div class="guide-block">
              <h3>1. 如何提交工单与填写订单号</h3>
              <ul>
                <li>必填项为姓名、联系邮箱与问题描述；订单号为可选项。</li>
                <li>系统支持两种订单号识别方式：既可以填在“订单号”框中，也可以直接写在问题描述里（例如“订单 A1002 被扣款两次”）。</li>
                <li>点击提交后会出现实时进度条与防连点锁，防止一次误触生成两张重复工单；若确实需要再次提交内容相同的新工单，待本次完成后可正常再建一单。</li>
                <li>受理期间可随时切换去管理端或浏览其他页面，返回时表单草稿、实时进度与生成的工单编号均会保留。</li>
              </ul>
            </div>

            <div class="guide-block">
              <h3>2. 如何安全查询工单进度</h3>
              <ul>
                <li>提交成功后页面会生成唯一工单编号（如 <span class="mono">TK-20261203-XXXXXX</span>）。</li>
                <li>查询时必须同时输入工单编号与提交时填写的邮箱；邮箱不匹配将无法查看他人工单。</li>
                <li>出于服务隐私隔离，用户端仅展示原始问题描述、当前处理状态（待处理 / 处理中 / 已解决）以及管理员公开回复，不会展示内部分诊与通知日志。</li>
              </ul>
            </div>

            <div class="guide-block">
              <h3>3. 本地提交归档侧边栏（可解耦）</h3>
              <ul>
                <li>本机提交过的工单会自动保存在当前浏览器的本地缓存中，并按“姓名 + 邮箱”自动归类折叠，点击任意一条即可一键核验最新状态。</li>
                <li>如需关闭此便捷栏（例如纯洁净演示环境），可点击右上角“隐藏本地提交归档侧边栏”，或在网址后追加 <span class="mono">?strict=1</span>。</li>
              </ul>
            </div>
          </div>

          <!-- 管理端指南 -->
          <div v-else class="guide-section" data-testid="guide-content-admin">
            <div class="guide-block">
              <h3>1. AI 分诊口径与只读订单工具</h3>
              <ul>
                <li><strong>固定分类与自动派单</strong>：技术问题 -> 技术组（陈工）、支付与退款 -> 售后组（林悦）、其他 -> 客服组（周明）。</li>
                <li><strong>优先级判定准则</strong>：大范围系统故障或经 <span class="mono">query_payment</span> 核实存在多笔扣款判为<strong>高</strong>；普通物流查询、信息不足或声称重复扣款但工具核实仅 1 笔时判为<strong>中</strong>并注明需人工核实；普通咨询判为<strong>低</strong>。</li>
                <li><strong>预置测试订单</strong>：<span class="mono">A1001</span>（已发货，1 笔 ¥199）、<span class="mono">A1002</span>（待发货，2 笔各 ¥299）、<span class="mono">A9999</span>（不存在）。</li>
              </ul>
            </div>

            <div class="guide-block">
              <h3>2. 飞书通知三态机制与 Mock 9000 监控</h3>
              <ul>
                <li>仅高优先级工单会向飞书 Webhook 发送包含 5 要素的告警通知，后端单次超时严格不超过 10 秒（默认 8 秒）。</li>
                <li><strong>成功</strong>：永久锁定禁止重发，后续点击“重新分析”或重试均不会再次推送；<strong>失败</strong>：记录失败原因，允许点击“重试通知”；<strong>结果未知（超时）</strong>：不自动重发，请先在顶栏打开 <span class="mono">Mock 9000</span> 监控台核对是否已收到，再决定是否手动重试。</li>
              </ul>
            </div>

            <div class="guide-block">
              <h3>3. 模型切换、动态探测本地 Ollama 与测试数据</h3>
              <ul>
                <li>点击“模型与派单配置”可自由切换主力通道（默认环境 / 小米 MiMo Flash / MiMo Pro / 本地 Ollama）。</li>
                <li>本地 Ollama 下拉框会自动探测当前电脑已安装的全部模型，也可点击“刷新模型”或直接输入任意模型名应用；<strong>Ollama 自动兜底默认关闭</strong>，以保障“模型断线”验收场景真实暴露分析失败。</li>
                <li>支持按状态/优先级/类别/关键字筛选、滑动窗口分页、修改处理部门/负责人/状态/公开回复、触发重新分析实时进度条以及一键灌入/重置测试数据。</li>
              </ul>
            </div>
          </div>
        </div>

        <div class="guide-footer">
          <span class="muted-note">按 Esc 或点击空白处可关闭本说明书</span>
          <button type="button" class="btn btn-primary" @click="emit('close')">我知道了</button>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.guide-backdrop {
  position: fixed;
  inset: 0;
  z-index: 1000;
  background-color: rgba(0, 0, 0, 0.42);
  backdrop-filter: blur(8px);
  -webkit-backdrop-filter: blur(8px);
  display: grid;
  place-items: center;
  padding: 16px;
}

.guide-dialog {
  width: min(760px, 100%);
  max-height: min(86dvh, 760px);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.guide-header {
  padding: 18px 20px 14px;
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
  border-bottom: 1px solid var(--border-subtle);
}

.guide-title {
  display: flex;
  align-items: flex-start;
  gap: 11px;
}

.guide-badge {
  width: 36px;
  height: 36px;
  border-radius: 10px;
  background-color: var(--accent-soft);
  color: var(--accent-primary);
  display: grid;
  place-items: center;
  flex-shrink: 0;
}

.guide-title h2 {
  margin: 0;
  font-size: 17px;
  font-weight: 650;
}

.guide-title p {
  margin: 3px 0 0;
  font-size: 12.5px;
  color: var(--text-muted);
}

.close-btn {
  padding: 6px;
  min-width: 34px;
  min-height: 34px;
}

.guide-tabs {
  display: flex;
  gap: 8px;
  padding: 10px 20px;
  background-color: var(--bg-surface-muted);
  border-bottom: 1px solid var(--border-subtle);
  flex-wrap: wrap;
}

.guide-tab {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 7px 14px;
  border-radius: 10px;
  border: 1px solid var(--border-subtle);
  background-color: var(--bg-surface);
  color: var(--text-secondary);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
}

.guide-tab.active {
  background-color: var(--accent-primary);
  border-color: transparent;
  color: #ffffff;
}

.guide-body {
  padding: 18px 20px;
  overflow-y: auto;
  flex: 1;
}

.guide-section {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.guide-block {
  padding: 14px 16px;
  border-radius: 12px;
  background-color: var(--bg-surface-muted);
  border: 1px solid var(--border-subtle);
}

.guide-block h3 {
  margin: 0 0 8px;
  font-size: 14px;
  font-weight: 650;
}

.guide-block ul {
  margin: 0;
  padding-left: 18px;
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 13px;
  color: var(--text-secondary);
}

.guide-footer {
  padding: 12px 20px;
  border-top: 1px solid var(--border-subtle);
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
}

.muted-note {
  font-size: 12px;
  color: var(--text-muted);
}
</style>
