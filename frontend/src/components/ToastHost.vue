<script setup lang="ts">
import { onUnmounted, ref } from 'vue';
import SvgIcon from './SvgIcon.vue';

export interface ToastMessage {
  id: number;
  kind: 'success' | 'error' | 'info';
  text: string;
}

const toasts = ref<ToastMessage[]>([]);
const timers = new Map<number, number>();
let seq = 0;

/**
 * 弹出一条短暂可打断的界面提示消息，并在 3.6 秒后自动清理定时器。
 *
 * @param kind 提示语义级别（success / error / info）
 * @param text 提示内容文本
 * @returns void
 * @route internal://frontend/src/components/ToastHost.vue/pushToast
 * @throws 无异常
 */
function pushToast(kind: ToastMessage['kind'], text: string): void {
  const id = ++seq;
  toasts.value = [...toasts.value.slice(-3), { id, kind, text }];
  const timerId = window.setTimeout(() => {
    dismissToast(id);
  }, 3600);
  timers.set(id, timerId);
}

/**
 * 手动或定时关闭单条提示并清理对应定时器句柄。
 *
 * @param id 提示消息主键编号
 * @returns void
 * @route internal://frontend/src/components/ToastHost.vue/dismissToast
 * @throws 无异常
 */
function dismissToast(id: number): void {
  const timerId = timers.get(id);
  if (timerId !== undefined) {
    window.clearTimeout(timerId);
    timers.delete(id);
  }
  toasts.value = toasts.value.filter((item) => item.id !== id);
}

onUnmounted(() => {
  for (const timerId of timers.values()) {
    window.clearTimeout(timerId);
  }
  timers.clear();
});

defineExpose({ pushToast });
</script>

<template>
  <div class="toast-stack" aria-live="polite">
    <div
      v-for="item in toasts"
      :key="item.id"
      class="toast-item panel-enter"
      :class="`toast-${item.kind}`"
      @click="dismissToast(item.id)"
    >
      <SvgIcon :name="item.kind === 'success' ? 'check' : item.kind === 'error' ? 'alert' : 'bell'" :size="15" />
      <span>{{ item.text }}</span>
    </div>
  </div>
</template>

<style scoped>
.toast-stack {
  position: fixed;
  top: 72px;
  right: 20px;
  z-index: 999;
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-width: 360px;
  pointer-events: none;
}

.toast-item {
  pointer-events: auto;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 11px 14px;
  border-radius: 12px;
  border: 1px solid var(--border-subtle);
  background-color: var(--bg-surface);
  color: var(--text-primary);
  font-size: 13.5px;
  box-shadow: var(--shadow-toast);
  cursor: pointer;
  user-select: none;
  transition: transform 200ms var(--ease-out), opacity 200ms var(--ease-out);
}

.toast-success {
  border-color: var(--status-success);
}

.toast-error {
  border-color: var(--status-danger);
}
</style>
