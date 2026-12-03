<script setup lang="ts">
import { computed } from 'vue';
import SvgIcon from './SvgIcon.vue';
import type { AnalysisProgress } from '../api/client';

/**
 * Apple HIG 确定性阶段进度条组件。
 * 使用 GPU 加速的 transform: scaleX() 驱动轨道，结合真实阶段与历史平均耗时估计平滑推进。
 */
const props = withDefaults(
  defineProps<{
    progress: AnalysisProgress;
    title?: string;
    showToolTag?: boolean;
  }>(),
  {
    title: '正在处理中',
    showToolTag: false
  }
);

const elapsedSec = computed(() => (props.progress.elapsed_ms / 1000).toFixed(1));
const estSec = computed(() => Math.max(2, Math.round(props.progress.estimated_total_ms / 1000)));
const clampedPct = computed(() => Math.max(4, Math.min(100, props.progress.progress_percent)));
</script>

<template>
  <div class="progress-card panel-enter" data-testid="analysis-progress-bar">
    <div class="progress-head">
      <div class="progress-title">
        <SvgIcon name="loader" :size="15" class="spin-icon accent-icon" />
        <span>{{ title }} · {{ progress.stage_label }}</span>
      </div>
      <div class="progress-metrics mono">
        <span>{{ clampedPct }}%</span>
        <span class="muted-sep">/</span>
        <span>{{ elapsedSec }}s（均约 {{ estSec }}s）</span>
      </div>
    </div>

    <div class="progress-track" role="progressbar" :aria-valuenow="clampedPct" aria-valuemin="0" aria-valuemax="100">
      <div
        class="progress-fill"
        :class="{ 'fill-failed': progress.failed }"
        :style="{ transform: `scaleX(${clampedPct / 100})` }"
      />
    </div>

    <div v-if="showToolTag && progress.active_tool" class="progress-tool-row">
      <SvgIcon name="tool" :size="13" />
      <span class="mono">当前执行工具：{{ progress.active_tool }}</span>
    </div>
  </div>
</template>

<style scoped>
.progress-card {
  padding: 12px 14px;
  border-radius: 12px;
  background-color: var(--bg-surface-muted);
  border: 1px solid var(--border-subtle);
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.progress-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.progress-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  font-weight: 500;
  color: var(--text-primary);
}

.accent-icon {
  color: var(--accent-primary);
  flex-shrink: 0;
}

.progress-metrics {
  font-size: 12px;
  color: var(--text-secondary);
}

.muted-sep {
  margin: 0 3px;
  color: var(--text-muted);
}

.progress-track {
  height: 7px;
  border-radius: 999px;
  background-color: var(--border-subtle);
  overflow: hidden;
}

.progress-fill {
  width: 100%;
  height: 100%;
  border-radius: 999px;
  background-color: var(--accent-primary);
  transform-origin: left center;
  transition: transform 280ms var(--ease-out);
}

.fill-failed {
  background-color: var(--status-danger);
}

.progress-tool-row {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--accent-primary);
}
</style>
