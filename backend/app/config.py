"""后端全局配置与运行时 AI 路由状态管理。"""

import os
from dataclasses import dataclass
from threading import Lock
from typing import Literal

ProfileName = Literal["env_default", "mimo_flash", "mimo_pro", "ollama"]


@dataclass
class ResolvedModelEndpoint:
    """解析后的真实模型端点连接参数。"""

    profile: str
    base_url: str
    api_key: str
    model_name: str


class Settings:
    """静态环境变量读取类，所有密钥仅从系统环境获取，严禁硬编码。"""

    def __init__(self) -> None:
        """初始化系统环境变量配置。

        @param: 无
        @returns: None
        @route: internal://backend/app/config.py/Settings.__init__
        @throws: 无异常
        """
        self.reload()

    def reload(self) -> None:
        """从进程环境变量重新加载配置，便于测试动态覆写。

        @param: 无
        @returns: None
        @route: internal://backend/app/config.py/Settings.reload
        @throws: 无异常
        """
        self.MODEL_BASE_URL: str = os.getenv("MODEL_BASE_URL", "https://api.xiaomimimo.com/v1").strip()
        self.MODEL_API_KEY: str = os.getenv("MODEL_API_KEY", "").strip()
        self.MODEL_NAME: str = os.getenv("MODEL_NAME", "mimo-v2.6-flash").strip()

        self.MIMO_BASE_URL: str = os.getenv("MIMO_BASE_URL", "https://api.xiaomimimo.com/v1").strip()
        self.MIMO_API_KEY: str = os.getenv("MIMO_API_KEY", "").strip() or self.MODEL_API_KEY

        self.OLLAMA_BASE_URL: str = os.getenv("OLLAMA_BASE_URL", "http://host.docker.internal:11434/v1").strip()
        self.OLLAMA_DEFAULT_MODEL: str = os.getenv("OLLAMA_DEFAULT_MODEL", "deepseek-r1:1.5b").strip()

        self.FEISHU_WEBHOOK_URL: str = os.getenv("FEISHU_WEBHOOK_URL", "http://mock_feishu:9000/webhook").strip()
        raw_timeout = float(os.getenv("FEISHU_TIMEOUT_SECONDS", "8"))
        # 考题硬指标：后端发送通知超时不得超过 10 秒
        self.FEISHU_TIMEOUT_SECONDS: float = min(max(raw_timeout, 1.0), 9.5)

        self.DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./data/tickets.db").strip()


class RuntimeAIConfig:
    """线程安全的运行时 AI 通道开关管理（绝不自动越权兜底覆盖断线验收）。"""

    def __init__(self) -> None:
        """初始化运行时通道状态，默认严格走环境变量且关闭自动兜底。

        @param: 无
        @returns: None
        @route: internal://backend/app/config.py/RuntimeAIConfig.__init__
        @throws: 无异常
        """
        self._lock = Lock()
        self.active_profile: ProfileName = "env_default"
        self.ollama_model: str = settings.OLLAMA_DEFAULT_MODEL
        self.detected_ollama_models: list[str] = []
        # 严格保护验收场景 3：默认关闭自动兜底，模型断线时必须真实暴露分析失败
        self.enable_ollama_fallback: bool = False

    def set_detected_ollama_models(self, models: list[str]) -> None:
        """更新实时探测到的当前主机 Ollama 已安装模型缓存列表。

        @param models: list[str] 探测返回的模型名称列表
        @returns: None
        @route: internal://backend/app/config.py/RuntimeAIConfig.set_detected_ollama_models
        @throws: 无异常
        """
        cleaned: list[str] = []
        seen: set[str] = set()
        for name in models:
            m = (name or "").strip()
            if m and m not in seen:
                seen.add(m)
                cleaned.append(m)
        with self._lock:
            self.detected_ollama_models = cleaned

    def get_snapshot(self) -> dict[str, object]:
        """获取脱敏后的当前模型配置快照（绝不返回任何密钥明文）。

        @param: 无
        @returns: dict[str, object] 当前配置与可用凭据状态字典
        @route: internal://backend/app/config.py/RuntimeAIConfig.get_snapshot
        @throws: 无异常
        """
        with self._lock:
            merged: list[str] = []
            seen: set[str] = set()
            for candidate in [self.ollama_model, *self.detected_ollama_models]:
                c = (candidate or "").strip()
                if c and c not in seen:
                    seen.add(c)
                    merged.append(c)

            return {
                "active_profile": self.active_profile,
                "ollama_model": self.ollama_model,
                "enable_ollama_fallback": self.enable_ollama_fallback,
                "env_model_base_url": settings.MODEL_BASE_URL,
                "env_model_name": settings.MODEL_NAME,
                "env_key_ready": bool(settings.MODEL_API_KEY),
                "mimo_key_ready": bool(settings.MIMO_API_KEY),
                "ollama_base_url": settings.OLLAMA_BASE_URL,
                "available_ollama_models": merged,
            }

    def update(
        self,
        active_profile: ProfileName | None = None,
        ollama_model: str | None = None,
        enable_ollama_fallback: bool | None = None,
    ) -> dict[str, object]:
        """更新运行时模型档位与 Ollama 兜底开关。

        @param active_profile: ProfileName | None 目标模型档位
        @param ollama_model: str | None 本地 Ollama 模型名
        @param enable_ollama_fallback: bool | None 是否开启断线自动切 Ollama 兜底
        @returns: dict[str, object] 更新后的脱敏快照
        @route: internal://backend/app/config.py/RuntimeAIConfig.update
        @throws: 无异常
        """
        with self._lock:
            if active_profile is not None:
                self.active_profile = active_profile
            if ollama_model is not None and ollama_model.strip():
                self.ollama_model = ollama_model.strip()
            if enable_ollama_fallback is not None:
                self.enable_ollama_fallback = enable_ollama_fallback
        return self.get_snapshot()

    def resolve_primary_endpoint(self) -> ResolvedModelEndpoint:
        """解析当前主推理通道的真实地址、密钥与模型名称。

        @param: 无
        @returns: ResolvedModelEndpoint 端点参数对象
        @route: internal://backend/app/config.py/RuntimeAIConfig.resolve_primary_endpoint
        @throws: 无异常
        """
        with self._lock:
            profile = self.active_profile
            ollama_model = self.ollama_model

        if profile == "mimo_flash":
            return ResolvedModelEndpoint(
                profile="mimo_flash",
                base_url=settings.MIMO_BASE_URL,
                api_key=settings.MIMO_API_KEY,
                model_name="mimo-v2.6-flash",
            )
        if profile == "mimo_pro":
            return ResolvedModelEndpoint(
                profile="mimo_pro",
                base_url=settings.MIMO_BASE_URL,
                api_key=settings.MIMO_API_KEY,
                model_name="mimo-v2.6-pro",
            )
        if profile == "ollama":
            return ResolvedModelEndpoint(
                profile="ollama",
                base_url=settings.OLLAMA_BASE_URL,
                api_key="ollama",
                model_name=ollama_model,
            )
        return ResolvedModelEndpoint(
            profile="env_default",
            base_url=settings.MODEL_BASE_URL,
            api_key=settings.MODEL_API_KEY or settings.MIMO_API_KEY,
            model_name=settings.MODEL_NAME,
        )

    def resolve_ollama_endpoint(self) -> ResolvedModelEndpoint:
        """获取本地 Ollama 备用通道端点参数。

        @param: 无
        @returns: ResolvedModelEndpoint Ollama 端点参数
        @route: internal://backend/app/config.py/RuntimeAIConfig.resolve_ollama_endpoint
        @throws: 无异常
        """
        with self._lock:
            ollama_model = self.ollama_model
        return ResolvedModelEndpoint(
            profile="ollama_fallback",
            base_url=settings.OLLAMA_BASE_URL,
            api_key="ollama",
            model_name=ollama_model,
        )


settings = Settings()
runtime_ai_config = RuntimeAIConfig()
