"""工单提交与 AI 推理阶段实时进度追踪与自适应耗时估算服务。

通过“后端真实阶段锚点 + 历史平均耗时平滑插值”，为前端提供确定性进度指示；
面向用户端轮询时支持 public_safe=True 脱敏模式，绝不泄露 AI 内部细节。
"""

import time
from collections import deque
from dataclasses import dataclass
from threading import Lock


@dataclass
class TaskProgressState:
    """单次提交或分析任务的内存进度状态。"""

    task_key: str
    stage: str
    stage_label: str
    min_pct: int
    max_pct: int
    started_at: float
    estimated_total_ms: int
    active_tool: str = ""
    done: bool = False
    failed: bool = False
    error_message: str = ""
    finished_elapsed_ms: int = 0


_PUBLIC_STAGE_LABELS: dict[str, str] = {
    "queued": "正在创建工单并写入队列",
    "connecting_llm": "系统正在受理您的请求",
    "tool_calling": "系统正在核对关联服务记录",
    "synthesizing": "正在分派专属处理团队",
    "notifying": "即将生成工单回执",
    "completed": "工单已受理完成",
    "failed": "工单已保存，正在等待后续跟进",
}


class ProgressTracker:
    """线程安全的任务进度与平均耗时滚动估计器。"""

    def __init__(self) -> None:
        """初始化进度任务表与历史耗时队列（默认初始预估 6500 毫秒）。

        @param: 无
        @returns: None
        @route: internal://backend/app/services/progress_tracker.py/ProgressTracker.__init__
        @throws: 无异常
        """
        self._lock = Lock()
        self._tasks: dict[str, TaskProgressState] = {}
        self._durations_ms: deque[int] = deque([6500], maxlen=20)

    def _avg_duration_ms(self) -> int:
        """计算最近已完成分析任务的平均耗时（毫秒）。

        @param: 无
        @returns: int 平滑平均耗时毫秒数（下限 2500ms，上限 25000ms）
        @route: internal://backend/app/services/progress_tracker.py/ProgressTracker._avg_duration_ms
        @throws: 无异常
        """
        if not self._durations_ms:
            return 6500
        avg = int(sum(self._durations_ms) / len(self._durations_ms))
        return max(2500, min(avg, 25000))

    def start_task(self, task_key: str, stage_label: str = "正在初始化任务") -> None:
        """注册并启动一条新的进度追踪记录。

        @param task_key: str 任务唯一键（如 X-Idempotency-Key 或 ticket_no）
        @param stage_label: str 初始阶段说明文案
        @returns: None
        @route: internal://backend/app/services/progress_tracker.py/ProgressTracker.start_task
        @throws: 无异常
        """
        if not task_key:
            return
        with self._lock:
            self._tasks[task_key] = TaskProgressState(
                task_key=task_key,
                stage="queued",
                stage_label=stage_label,
                min_pct=8,
                max_pct=20,
                started_at=time.perf_counter(),
                estimated_total_ms=self._avg_duration_ms(),
            )
            # 防止长时间运行后内存无限累积，清理超过 300 条的已完成历史键
            if len(self._tasks) > 300:
                oldest = next(iter(self._tasks))
                if oldest != task_key:
                    self._tasks.pop(oldest, None)

    def advance_stage(
        self,
        task_key: str | None,
        stage: str,
        stage_label: str,
        min_pct: int,
        max_pct: int,
        active_tool: str = "",
    ) -> None:
        """推进任务至下一个真实执行阶段。

        @param task_key: str | None 任务唯一键
        @param stage: str 阶段枚举标识
        @param stage_label: str 管理端展示的阶段说明
        @param min_pct: int 该阶段起始百分比
        @param max_pct: int 该阶段最高插值百分比
        @param active_tool: str 当前正在执行的只读工具名称
        @returns: None
        @route: internal://backend/app/services/progress_tracker.py/ProgressTracker.advance_stage
        @throws: 无异常
        """
        if not task_key:
            return
        with self._lock:
            item = self._tasks.get(task_key)
            if item is None:
                return
            item.stage = stage
            item.stage_label = stage_label
            item.min_pct = min_pct
            item.max_pct = max_pct
            item.active_tool = active_tool

    def finish_task(self, task_key: str | None, failed: bool = False, error_message: str = "") -> None:
        """标记任务终态并记录真实耗时以校准后续任务平均时间。

        @param task_key: str | None 任务唯一键
        @param failed: bool 是否执行失败
        @param error_message: str 失败原因说明
        @returns: None
        @route: internal://backend/app/services/progress_tracker.py/ProgressTracker.finish_task
        @throws: 无异常
        """
        if not task_key:
            return
        with self._lock:
            item = self._tasks.get(task_key)
            if item is None:
                return
            elapsed_ms = max(200, int((time.perf_counter() - item.started_at) * 1000))
            item.finished_elapsed_ms = elapsed_ms
            item.done = True
            item.failed = failed
            item.error_message = error_message if failed else ""
            item.stage = "failed" if failed else "completed"
            item.stage_label = "模型分析失败（原工单已保留）" if failed else "分析与分派完成"
            item.min_pct = 100
            item.max_pct = 100
            item.active_tool = ""
            if not failed:
                self._durations_ms.append(elapsed_ms)

    def get_progress(self, task_key: str, public_safe: bool = False) -> dict[str, object]:
        """读取指定任务的当前确定性进度百分比与阶段信息。

        @param task_key: str 任务唯一键
        @param public_safe: bool 是否开启用户端脱敏（隐藏模型名称、工具名与内部错误详情）
        @returns: dict[str, object] 进度响应字典
        @route: internal://backend/app/services/progress_tracker.py/ProgressTracker.get_progress
        @throws: 无异常
        """
        with self._lock:
            item = self._tasks.get(task_key)
            avg_ms = self._avg_duration_ms()
            if item is None:
                return {
                    "task_key": task_key,
                    "stage": "queued",
                    "stage_label": _PUBLIC_STAGE_LABELS["queued"] if public_safe else "正在连接处理服务",
                    "progress_percent": 12,
                    "elapsed_ms": 0,
                    "estimated_total_ms": avg_ms,
                    "active_tool": "",
                    "done": False,
                    "failed": False,
                    "error_message": "",
                }

            if item.done:
                pct = 100
                elapsed_ms = item.finished_elapsed_ms
            else:
                elapsed_ms = max(50, int((time.perf_counter() - item.started_at) * 1000))
                ratio = min(1.0, elapsed_ms / max(item.estimated_total_ms, 1000))
                pct = int(item.min_pct + (item.max_pct - item.min_pct) * ratio)
                pct = max(item.min_pct, min(pct, item.max_pct))

            label = _PUBLIC_STAGE_LABELS.get(item.stage, "系统正在处理中") if public_safe else item.stage_label
            return {
                "task_key": item.task_key,
                "stage": item.stage,
                "stage_label": label,
                "progress_percent": pct,
                "elapsed_ms": elapsed_ms,
                "estimated_total_ms": item.estimated_total_ms,
                "active_tool": "" if public_safe else item.active_tool,
                "done": item.done,
                "failed": item.failed,
                "error_message": "" if public_safe else item.error_message,
            }


progress_tracker = ProgressTracker()
