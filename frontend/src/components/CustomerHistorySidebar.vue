<script setup lang="ts">
import { computed, reactive, ref } from 'vue';
import SvgIcon from './SvgIcon.vue';
import PaginationBar from './PaginationBar.vue';
import {
  clearCustomerHistory,
  groupedCustomerHistory,
  ticketFlowState,
  type CustomerHistoryItem
} from '../stores/ticketFlowStore';

/**
 * 完全可解耦的用户提交历史侧边栏组件（遵循 Apple HIG Sidebars 两级折叠规范）。
 * 按“姓名 + 邮箱”归类展示本机提交过的工单记录，点击记录仍走后端双重核验接口查询。
 */
const emit = defineEmits<{
  (e: 'select-record', payload: { ticketNo: string; email: string }): void;
}>();

const searchKeyword = ref('');
const collapsedGroups = reactive<Record<string, boolean>>({});
const mobileExpanded = ref(false);
const page = ref(1);
const pageSize = ref(6);

const filteredGroups = computed(() => {
  const kw = searchKeyword.value.trim().toLowerCase();
  if (!kw) return groupedCustomerHistory.value;
  return groupedCustomerHistory.value
    .map((group) => {
      const groupHit =
        group.customer_name.toLowerCase().includes(kw) ||
        group.customer_email.toLowerCase().includes(kw);
      const matchedItems = groupHit
        ? group.items
        : group.items.filter(
            (it) =>
              it.ticket_no.toLowerCase().includes(kw) ||
              it.description.toLowerCase().includes(kw) ||
              it.submitted_order_id.toLowerCase().includes(kw)
          );
      return { ...group, items: matchedItems };
    })
    .filter((g) => g.items.length > 0);
});

const pagedGroups = computed(() => {
  const start = (page.value - 1) * pageSize.value;
  return filteredGroups.value.slice(start, start + pageSize.value);
});

/**
 * 切换指定姓名+邮箱分组的折叠展开状态。
 *
 * @param groupKey 分组唯一键
 * @returns void
 * @route internal://frontend/src/components/CustomerHistorySidebar.vue/toggleGroup
 * @throws 无异常
 */
function toggleGroup(groupKey: string): void {
  collapsedGroups[groupKey] = !collapsedGroups[groupKey];
}

/**
 * 选中历史条目，交由父级触发编号+邮箱后端实时核验查询。
 *
 * @param item 历史工单条目
 * @returns void
 * @route internal://frontend/src/components/CustomerHistorySidebar.vue/handleSelectItem
 * @throws 无异常
 */
function handleSelectItem(item: CustomerHistoryItem): void {
  emit('select-record', { ticketNo: item.ticket_no, email: item.customer_email });
}

/**
 * 格式化简短时间。
 *
 * @param iso ISO 时间字符串
 * @returns string MM-DD HH:mm
 * @route internal://frontend/src/components/CustomerHistorySidebar.vue/formatShortTime
 * @throws 无异常
 */
function formatShortTime(iso: string): string {
  try {
    const d = new Date(iso);
    const mm = String(d.getMonth() + 1).padStart(2, '0');
    const dd = String(d.getDate()).padStart(2, '0');
    const hh = String(d.getHours()).padStart(2, '0');
    const mi = String(d.getMinutes()).padStart(2, '0');
    return `${mm}-${dd} ${hh}:${mi}`;
  } catch {
    return iso;
  }
}
</script>

<template>
  <aside class="surface-card history-sidebar panel-enter" data-testid="customer-history-sidebar">
    <div class="sidebar-head">
      <div class="head-title">
        <SvgIcon name="folder" :size="16" class="accent-svg" />
        <div>
          <h3>本地提交归档</h3>
          <p>按姓名与邮箱归类（共 {{ ticketFlowState.historyItems.length }} 条）</p>
        </div>
      </div>

      <div class="head-ops">
        <button
          v-if="ticketFlowState.historyItems.length > 0"
          type="button"
          class="icon-btn"
          title="清空本地历史"
          data-testid="btn-clear-history"
          @click="clearCustomerHistory()"
        >
          <SvgIcon name="trash" :size="14" />
        </button>
        <button
          type="button"
          class="btn mobile-toggle-btn"
          @click="mobileExpanded = !mobileExpanded"
        >
          <span>{{ mobileExpanded ? '收起' : '展开' }}</span>
        </button>
      </div>
    </div>

    <div class="sidebar-body" :class="{ 'mobile-collapsed': !mobileExpanded }">
      <div class="search-box">
        <SvgIcon name="search" :size="14" class="search-svg" />
        <input
          v-model="searchKeyword"
          class="field-input search-input"
          type="text"
          placeholder="搜索姓名、邮箱或工单编号..."
          @input="page = 1"
        />
      </div>

      <div v-if="filteredGroups.length === 0" class="empty-history">
        <SvgIcon name="inbox" :size="20" />
        <span>暂无本机提交历史，提交工单后将自动按姓名与邮箱归类到此。</span>
      </div>

      <div v-else class="group-scroll">
        <div
          v-for="group in pagedGroups"
          :key="group.group_key"
          class="history-group"
          :data-testid="`history-group-${group.customer_email}`"
        >
          <button
            type="button"
            class="group-header"
            @click="toggleGroup(group.group_key)"
          >
            <div class="group-user">
              <SvgIcon name="users" :size="14" />
              <span class="group-name">{{ group.customer_name }}</span>
              <span class="group-email mono">{{ group.customer_email }}</span>
            </div>
            <span class="badge badge-neutral">{{ group.items.length }}</span>
          </button>

          <div v-if="!collapsedGroups[group.group_key]" class="group-items">
            <button
              v-for="item in group.items"
              :key="item.ticket_no"
              type="button"
              class="history-item"
              :class="{ active: ticketFlowState.lookupForm.ticket_no === item.ticket_no }"
              :data-testid="`history-item-${item.ticket_no}`"
              @click="handleSelectItem(item)"
            >
              <div class="item-top">
                <span class="mono item-no">{{ item.ticket_no }}</span>
                <span class="badge badge-accent">{{ item.status }}</span>
              </div>
              <div class="item-desc">{{ item.description }}</div>
              <div class="item-time">{{ formatShortTime(item.created_at) }}</div>
            </button>
          </div>
        </div>
      </div>

      <PaginationBar
        v-if="filteredGroups.length > pageSize"
        :total="filteredGroups.length"
        :page="page"
        :page-size="pageSize"
        :page-size-options="[4, 6, 12]"
        @update:page="page = $event"
        @update:page-size="pageSize = $event"
      />
    </div>
  </aside>
</template>

<style scoped>
.history-sidebar {
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.sidebar-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
}

.head-title {
  display: flex;
  align-items: center;
  gap: 9px;
}

.accent-svg {
  color: var(--accent-primary);
  flex-shrink: 0;
}

.head-title h3 {
  margin: 0;
  font-size: 14.5px;
  font-weight: 650;
}

.head-title p {
  margin: 2px 0 0;
  font-size: 11.5px;
  color: var(--text-muted);
}

.head-ops {
  display: flex;
  align-items: center;
  gap: 6px;
}

.icon-btn {
  width: 30px;
  height: 30px;
  border-radius: 8px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-surface);
  color: var(--text-muted);
  display: grid;
  place-items: center;
  cursor: pointer;
}

.mobile-toggle-btn {
  display: none;
  padding: 4px 10px;
  font-size: 12px;
  min-height: 30px;
}

.sidebar-body {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

@media (max-width: 1080px) {
  .mobile-toggle-btn {
    display: inline-flex;
  }
  .sidebar-body.mobile-collapsed {
    display: none;
  }
}

.search-box {
  position: relative;
  display: flex;
  align-items: center;
}

.search-svg {
  position: absolute;
  left: 10px;
  color: var(--text-muted);
  pointer-events: none;
}

.search-input {
  padding-left: 30px;
  font-size: 13px;
}

.empty-history {
  padding: 24px 10px;
  text-align: center;
  color: var(--text-muted);
  font-size: 12.5px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
}

.group-scroll {
  display: flex;
  flex-direction: column;
  gap: 10px;
  max-height: 540px;
  overflow-y: auto;
}

.history-group {
  border: 1px solid var(--border-subtle);
  border-radius: 12px;
  background-color: var(--bg-surface-muted);
  overflow: hidden;
}

.group-header {
  width: 100%;
  padding: 9px 11px;
  border: none;
  background: transparent;
  color: var(--text-primary);
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  text-align: left;
}

.group-user {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.group-name {
  font-size: 13px;
  font-weight: 600;
}

.group-email {
  font-size: 11.5px;
  color: var(--text-muted);
}

.group-items {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 0 8px 8px;
}

.history-item {
  width: 100%;
  text-align: left;
  padding: 8px 10px;
  border-radius: 9px;
  border: 1px solid transparent;
  background-color: var(--bg-surface);
  color: var(--text-primary);
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 4px;
  transition: transform 140ms var(--ease-out), border-color 140ms ease;
}

.history-item:active {
  transform: scale(0.98);
}

.history-item.active {
  border-color: var(--accent-primary);
  background-color: var(--accent-soft);
}

.item-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 6px;
}

.item-no {
  font-size: 11.5px;
  font-weight: 650;
}

.item-desc {
  font-size: 12.5px;
  color: var(--text-secondary);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.item-time {
  font-size: 11px;
  color: var(--text-muted);
}
</style>
