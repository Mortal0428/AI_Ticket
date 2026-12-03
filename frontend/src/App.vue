<script setup lang="ts">
import { onMounted, provide, ref } from 'vue';
import { RouterLink, RouterView, useRoute } from 'vue-router';
import SvgIcon from './components/SvgIcon.vue';
import ToastHost from './components/ToastHost.vue';
import UserGuideModal from './components/UserGuideModal.vue';
import { ticketFlowState } from './stores/ticketFlowStore';

const route = useRoute();
const theme = ref<'light' | 'dark'>('light');
const toastRef = ref<InstanceType<typeof ToastHost> | null>(null);
const guideOpen = ref(false);
const guideInitialTab = ref<'customer' | 'admin'>('customer');

const mockMonitorUrl = `${window.location.protocol}//${window.location.hostname}:9000/`;

/**
 * 打开系统内置使用说明书弹窗，并自动定位至当前页面对应篇章。
 *
 * @returns void
 * @route internal://frontend/src/App.vue/openGuide
 * @throws 无异常
 */
function openGuide(): void {
  guideInitialTab.value = route.path.startsWith('/admin') ? 'admin' : 'customer';
  guideOpen.value = true;
}

/**
 * 切换全局亮暗主题并同步更新 HTML 根属性与本地记忆。
 *
 * @returns void
 * @route internal://frontend/src/App.vue/toggleTheme
 * @throws 无异常
 */
function toggleTheme(): void {
  theme.value = theme.value === 'light' ? 'dark' : 'light';
  document.documentElement.setAttribute('data-theme', theme.value);
  try {
    localStorage.setItem('ai-ticket-theme', theme.value);
  } catch {
    // 忽略隐私模式存储限制
  }
}

provide('toast', (kind: 'success' | 'error' | 'info', text: string) => {
  toastRef.value?.pushToast(kind, text);
});

onMounted(() => {
  try {
    const saved = localStorage.getItem('ai-ticket-theme');
    if (saved === 'dark' || saved === 'light') {
      theme.value = saved;
    }
  } catch {
    // 使用默认浅色主题
  }
  document.documentElement.setAttribute('data-theme', theme.value);
});
</script>

<template>
  <div class="app-shell">
    <header class="topbar">
      <div class="topbar-inner">
        <div class="brand no-select">
          <div class="brand-mark">
            <SvgIcon name="shield" :size="18" />
          </div>
          <div>
            <div class="brand-title">AI Ticket 智能工单</div>
            <div class="brand-sub">AI Triage · Tool Grounding · Alerting</div>
          </div>
        </div>

        <nav class="nav-tabs no-select">
          <RouterLink
            to="/"
            class="nav-pill"
            :class="{ active: route.path === '/' }"
            data-testid="nav-customer"
          >
            <SvgIcon name="ticket" :size="15" />
            <span>用户端</span>
            <span v-if="ticketFlowState.submitting" class="live-dot" title="工单正在处理" />
          </RouterLink>
          <RouterLink
            to="/admin"
            class="nav-pill"
            :class="{ active: route.path === '/admin' }"
            data-testid="nav-admin"
          >
            <SvgIcon name="cpu" :size="15" />
            <span>管理端</span>
            <span v-if="ticketFlowState.reanalyzingTicketNo" class="live-dot" title="AI 正在分析" />
          </RouterLink>
        </nav>

        <div class="top-actions">
          <button
            type="button"
            class="btn compact-btn"
            data-testid="btn-open-guide"
            @click="openGuide"
          >
            <SvgIcon name="book" :size="14" />
            <span class="hide-xs">使用说明</span>
          </button>
          <a
            :href="mockMonitorUrl"
            target="_blank"
            rel="noopener noreferrer"
            class="btn compact-btn"
            data-testid="link-mock-dashboard"
          >
            <SvgIcon name="bell" :size="14" />
            <span class="hide-xs">Mock 9000</span>
            <SvgIcon name="external" :size="12" />
          </a>
          <button
            type="button"
            class="btn compact-btn"
            data-testid="btn-theme-toggle"
            @click="toggleTheme"
          >
            <SvgIcon :name="theme === 'light' ? 'moon' : 'sun'" :size="15" />
            <span class="hide-xs">{{ theme === 'light' ? '深色' : '浅色' }}</span>
          </button>
        </div>
      </div>
    </header>

    <main class="main-container">
      <RouterView />
    </main>

    <UserGuideModal :open="guideOpen" :initial-tab="guideInitialTab" @close="guideOpen = false" />
    <ToastHost ref="toastRef" />
  </div>
</template>

<style scoped>
.app-shell {
  min-height: 100dvh;
  display: flex;
  flex-direction: column;
}

.topbar {
  position: sticky;
  top: 0;
  z-index: 50;
  padding-top: env(safe-area-inset-top, 0px);
  backdrop-filter: saturate(180%) blur(20px);
  -webkit-backdrop-filter: saturate(180%) blur(20px);
  background-color: var(--bg-surface-glass);
  border-bottom: 1px solid var(--border-subtle);
}

.topbar-inner {
  max-width: 1380px;
  margin: 0 auto;
  padding: 10px 16px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}

.brand {
  display: flex;
  align-items: center;
  gap: 10px;
}

.brand-mark {
  width: 34px;
  height: 34px;
  border-radius: 10px;
  background-color: var(--accent-primary);
  color: #ffffff;
  display: grid;
  place-items: center;
  flex-shrink: 0;
}

.brand-title {
  font-size: 15px;
  font-weight: 700;
  letter-spacing: -0.2px;
}

.brand-sub {
  font-size: 11px;
  color: var(--text-muted);
}

.nav-tabs {
  display: flex;
  gap: 4px;
  padding: 4px;
  border-radius: 12px;
  background-color: var(--bg-surface-muted);
  border: 1px solid var(--border-subtle);
}

.nav-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 13px;
  border-radius: 9px;
  text-decoration: none;
  font-size: 13.5px;
  font-weight: 500;
  color: var(--text-secondary);
  transition: transform 150ms var(--ease-out), background-color 150ms ease, color 150ms ease;
}

.nav-pill:active {
  transform: scale(0.97);
}

.nav-pill.active {
  background-color: var(--bg-surface);
  color: var(--text-primary);
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.06);
}

.live-dot {
  width: 7px;
  height: 7px;
  border-radius: 999px;
  background-color: var(--accent-primary);
}

.top-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.compact-btn {
  padding: 6px 11px;
  font-size: 13px;
  text-decoration: none;
}

.main-container {
  width: 100%;
  max-width: 1380px;
  margin: 0 auto;
  padding: 20px 16px calc(36px + env(safe-area-inset-bottom, 0px));
  flex: 1;
}

@media (max-width: 640px) {
  .brand-sub,
  .hide-xs {
    display: none;
  }
  .topbar-inner {
    padding: 8px 12px;
  }
  .main-container {
    padding: 14px 12px calc(28px + env(safe-area-inset-bottom, 0px));
  }
}
</style>
