<script setup lang="ts">
import { computed } from 'vue';
import SvgIcon from './SvgIcon.vue';
import type { AnalysisProgress } from '../api/client';

type PublicStepState = 'done' | 'running' | 'pending';

interface PublicStepItem {
  index: number;
  title: string;
  desc: string;
  state: PublicStepState;
}

const props = withDefaults(
  defineProps<{
    mode: 'submitting' | 'lookup';
    progress?: AnalysisProgress | null;
    ticketStatus?: string;
    hasPublicReply?: boolean;
  }>(),
  {
    progress: null,
    ticketStatus: '待处理',
    hasPublicReply: false
  }
);

/**
 * 在提交受理态中将脱敏进度阶段映射为 4 个公开可见阶段索引。
 *
 * @param stage 后端 public_safe 脱敏阶段枚举
 * @returns number 当前所处步骤编号（1 至 4）
 * @route internal://frontend/src/components/CustomerProgressStepper.vue/resolveSubmittingActiveIndex
 * @throws 无异常
 */
function resolveSubmittingActiveIndex(stage?: string): number {
  if (!stage || stage === 'queued') return 2;
  if (stage === 'connecting_llm' || stage === 'tool_calling' || stage === 'synthesizing') return 3;
  return 4;
}

/**
 * 构造用户端严格脱敏的 4 步进度轨道（严禁包含任何内部处理、分类、通知或人员信息）。
 *
 * @param mode 当前展示模式（submitting 提交中 / lookup 查单结果）
 * @param progress 提交受理进度对象
 * @param ticketStatus 工单公开处理状态
 * @param hasPublicReply 是否已存在管理员公开回复
 * @returns PublicStepItem[] 脱敏后的 4 步进度数组
 * @route internal://frontend/src/components/CustomerProgressStepper.vue/buildPublicSteps
 * @throws 无异常
 */
function buildPublicSteps(
  mode: 'submitting' | 'lookup',
  progress: AnalysisProgress | null,
  ticketStatus: string,
  hasPublicReply: boolean
): PublicStepItem[] {
  if (mode === 'submitting') {
    const activeIdx = resolveSubmittingActiveIndex(progress?.stage);
    const defs = [
      { index: 1, title: '提交问题', desc: '已提交工单内容' },
      { index: 2, title: '系统受理建单', desc: '正在生成专属编号' },
      { index: 3, title: '核验服务信息', desc: '系统正在核对记录' },
      { index: 4, title: '生成工单回执', desc: '即将返回查询凭证' }
    ];
    return defs.map((item) => ({
      ...item,
      state: item.index < activeIdx ? 'done' : item.index === activeIdx ? 'running' : 'pending'
    }));
  }

  const isProcessing = ticketStatus === '处理中';
  const isResolved = ticketStatus === '已解决';

  return [
    {
      index: 1,
      title: '已提交问题',
      desc: '问题描述已记录',
      state: 'done'
    },
    {
      index: 2,
      title: '系统已受理',
      desc: '已生成工单编号',
      state: 'done'
    },
    {
      index: 3,
      title: '客服处理中',
      desc: isResolved
        ? '已完成核实跟进'
        : isProcessing
          ? '客服专员跟进中'
          : '已进入排队等待处理',
      state: isResolved ? 'done' : isProcessing ? 'running' : 'pending'
    },
    {
      index: 4,
      title: '已解决',
      desc: isResolved
        ? hasPublicReply
          ? '已发布客服回复'
          : '工单已办结'
        : hasPublicReply
          ? '已回复，等待办结'
          : '待发布最终答复',
      state: isResolved ? 'done' : 'pending'
    }
  ];
}

const steps = computed<PublicStepItem[]>(() =>
  buildPublicSteps(props.mode, props.progress, props.ticketStatus, props.hasPublicReply)
);

const rootTestId = computed<string>(() =>
  props.mode === 'submitting' ? 'customer-submit-stepper' : 'customer-lookup-stepper'
);
</script>

<template>
  <div class="public-stepper" :data-testid="rootTestId" aria-label="工单公开处理进度">
    <div
      v-for="step in steps"
      :key="step.index"
      class="pstep-item"
      :class="`pstate-${step.state}`"
      :data-testid="`${rootTestId}-${step.index}`"
    >
      <div class="pstep-head">
        <span class="pstep-dot" :class="`pdot-${step.state}`">
          <SvgIcon
            v-if="step.state === 'done'"
            name="check"
            :size="11"
          />
          <SvgIcon
            v-else-if="step.state === 'running'"
            name="loader"
            :size="11"
            class="spin-icon"
          />
          <span v-else class="pstep-num">{{ step.index }}</span>
        </span>
        <span v-if="step.index < 4" class="pstep-connector" :class="{ 'connector-active': step.state === 'done' }" />
      </div>

      <div class="pstep-text">
        <div class="pstep-title">{{ step.title }}</div>
        <div class="pstep-desc">{{ step.desc }}</div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.public-stepper {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 8px;
  padding: 10px 12px;
  border-radius: 10px;
  background-color: var(--bg-surface);
  border: 1px solid var(--border-subtle);
}

.pstep-item {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.pstep-head {
  display: flex;
  align-items: center;
  gap: 6px;
}

.pstep-dot {
  width: 20px;
  height: 20px;
  border-radius: 999px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  font-size: 11px;
  font-weight: 700;
  border: 1px solid transparent;
}

.pdot-done {
  background-color: var(--status-success-soft);
  color: var(--status-success);
  border-color: var(--status-success);
}

.pdot-running {
  background-color: var(--accent-soft);
  color: var(--accent-primary);
  border-color: var(--accent-primary);
}

.pdot-pending {
  background-color: var(--bg-surface-muted);
  color: var(--text-muted);
  border-color: var(--border-strong);
}

.pstep-num {
  line-height: 1;
}

.pstep-connector {
  height: 2px;
  flex: 1;
  border-radius: 999px;
  background-color: var(--border-subtle);
}

.connector-active {
  background-color: var(--status-success);
}

.pstep-text {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.pstep-title {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-primary);
}

.pstate-pending .pstep-title {
  color: var(--text-secondary);
}

.pstep-desc {
  font-size: 11px;
  color: var(--text-muted);
  line-height: 1.35;
}

@media (max-width: 640px) {
  .public-stepper {
    grid-template-columns: 1fr;
    gap: 10px;
  }

  .pstep-item {
    flex-direction: row;
    align-items: center;
    gap: 10px;
  }

  .pstep-connector {
    display: none;
  }
}
</style>
