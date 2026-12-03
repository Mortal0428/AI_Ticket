<script setup lang="ts">
import { computed } from 'vue';
import SvgIcon from './SvgIcon.vue';

/**
 * 通用滑动窗口分页器组件。
 * 支持切换每页条数与最多 5 个页码的居中滑动窗口，自动兼容移动端紧凑交互。
 */
const props = withDefaults(
  defineProps<{
    total: number;
    page: number;
    pageSize: number;
    pageSizeOptions?: number[];
  }>(),
  {
    pageSizeOptions: () => [6, 12, 24]
  }
);

const emit = defineEmits<{
  (e: 'update:page', value: number): void;
  (e: 'update:pageSize', value: number): void;
}>();

const totalPages = computed(() => Math.max(1, Math.ceil(props.total / Math.max(1, props.pageSize))));

const windowPages = computed<number[]>(() => {
  const maxShown = 5;
  const tp = totalPages.value;
  if (tp <= maxShown) {
    return Array.from({ length: tp }, (_, i) => i + 1);
  }
  let start = Math.max(1, props.page - 2);
  let end = start + maxShown - 1;
  if (end > tp) {
    end = tp;
    start = Math.max(1, end - maxShown + 1);
  }
  const pages: number[] = [];
  for (let p = start; p <= end; p++) {
    pages.push(p);
  }
  return pages;
});

/**
 * 跳转至目标页码（自动边界钳位）。
 *
 * @param target 目标页码
 * @returns void
 * @route internal://frontend/src/components/PaginationBar.vue/goPage
 * @throws 无异常
 */
function goPage(target: number): void {
  const clamped = Math.max(1, Math.min(totalPages.value, target));
  if (clamped !== props.page) {
    emit('update:page', clamped);
  }
}

/**
 * 修改每页条数并自动归位到第 1 页。
 *
 * @param event 下拉选择事件
 * @returns void
 * @route internal://frontend/src/components/PaginationBar.vue/onSizeChange
 * @throws 无异常
 */
function onSizeChange(event: Event): void {
  const nextSize = Number((event.target as HTMLSelectElement).value) || 8;
  emit('update:pageSize', nextSize);
  emit('update:page', 1);
}
</script>

<template>
  <div v-if="total > 0" class="pager-wrap no-select" data-testid="pagination-bar">
    <div class="pager-meta">
      <span>共 {{ total }} 条 · 第 {{ page }}/{{ totalPages }} 页</span>
      <select class="pager-select" :value="pageSize" aria-label="每页条数" @change="onSizeChange">
        <option v-for="sz in pageSizeOptions" :key="sz" :value="sz">{{ sz }} 条/页</option>
      </select>
    </div>

    <div class="pager-controls">
      <button
        type="button"
        class="pager-btn"
        :disabled="page <= 1"
        aria-label="上一页"
        @click="goPage(page - 1)"
      >
        <SvgIcon name="chevron-left" :size="14" />
      </button>

      <button
        v-if="windowPages[0] > 1"
        type="button"
        class="pager-btn mono"
        @click="goPage(1)"
      >
        1
      </button>
      <span v-if="windowPages[0] > 2" class="pager-dots">...</span>

      <button
        v-for="p in windowPages"
        :key="p"
        type="button"
        class="pager-btn mono"
        :class="{ active: p === page }"
        @click="goPage(p)"
      >
        {{ p }}
      </button>

      <span v-if="windowPages[windowPages.length - 1] < totalPages - 1" class="pager-dots">...</span>
      <button
        v-if="windowPages[windowPages.length - 1] < totalPages"
        type="button"
        class="pager-btn mono"
        @click="goPage(totalPages)"
      >
        {{ totalPages }}
      </button>

      <button
        type="button"
        class="pager-btn"
        :disabled="page >= totalPages"
        aria-label="下一页"
        @click="goPage(page + 1)"
      >
        <SvgIcon name="chevron-right" :size="14" />
      </button>
    </div>
  </div>
</template>

<style scoped>
.pager-wrap {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding-top: 10px;
  border-top: 1px solid var(--border-subtle);
}

.pager-meta {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--text-muted);
}

.pager-select {
  padding: 4px 8px;
  border-radius: 8px;
  border: 1px solid var(--border-subtle);
  background-color: var(--bg-surface);
  color: var(--text-secondary);
  font-size: 12px;
}

.pager-controls {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  flex-wrap: wrap;
}

.pager-btn {
  min-width: 30px;
  height: 30px;
  padding: 0 7px;
  border-radius: 8px;
  border: 1px solid var(--border-subtle);
  background-color: var(--bg-surface);
  color: var(--text-secondary);
  font-size: 12px;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transition: transform 140ms var(--ease-out), background-color 140ms ease;
}

.pager-btn:active:not(:disabled) {
  transform: scale(0.95);
}

.pager-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.pager-btn.active {
  background-color: var(--accent-primary);
  border-color: transparent;
  color: #ffffff;
  font-weight: 600;
}

.pager-dots {
  font-size: 12px;
  color: var(--text-muted);
  padding: 0 2px;
}
</style>
