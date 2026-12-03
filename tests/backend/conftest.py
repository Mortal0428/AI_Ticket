"""pytest 全局固件：隔离临时 SQLite 数据库与本地高速飞书 Mock 测试服务端。"""

import asyncio
import socket
import sys
import threading
import time
from pathlib import Path
from typing import Generator

import pytest
import uvicorn
from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
MOCK_DIR = BACKEND_DIR / "mock_feishu"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import importlib.util

from app.config import runtime_ai_config, settings
from app.database import Base, reconfigure_database


def _find_free_port() -> int:
    """动态申请本机空闲 TCP 端口用于测试期间独立启动 Mock 服务。

    @param: 无
    @returns: int 可用本机端口号
    @route: internal://tests/backend/conftest.py/_find_free_port
    @throws: OSError 端口分配失败时抛出异常
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="session")
def mock_feishu_server() -> Generator[str, None, None]:
    """在测试进程内以独立子线程启动真实 HTTP 飞书 Mock 服务（缩短超时延迟以加速测试）。

    @param: 无
    @returns: Generator[str, None, None] 产出 Mock 服务根地址（如 http://127.0.0.1:xxxx）
    @route: internal://tests/backend/conftest.py/mock_feishu_server
    @throws: RuntimeError 服务未能按时就绪时抛出异常
    """
    spec = importlib.util.spec_from_file_location("mock_feishu_test_mod", str(MOCK_DIR / "main.py"))
    assert spec and spec.loader
    mock_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mock_mod)
    # 测试中将 Mock 延迟设为 2.5s，后端超时设为 1.0s，真实触发超时的先保存后延迟语义
    mock_mod.DEFAULT_TIMEOUT_SECONDS = 2.5

    port = _find_free_port()
    config = uvicorn.Config(mock_mod.app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)

    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    deadline = time.time() + 10.0
    while not server.started:
        if time.time() > deadline:
            raise RuntimeError("Mock Feishu 测试服务启动超时")
        time.sleep(0.05)

    yield f"http://127.0.0.1:{port}"

    server.should_exit = True
    thread.join(timeout=3.0)


@pytest.fixture()
def app_client(tmp_path: Path, mock_feishu_server: str, monkeypatch: pytest.MonkeyPatch) -> Generator[tuple[TestClient, str], None, None]:
    """为每个测试用例提供隔离的 SQLite 库、重置后的 Mock 服务与 FastAPI TestClient。

    @param tmp_path: Path pytest 临时目录
    @param mock_feishu_server: str 本地 Mock HTTP 地址
    @param monkeypatch: pytest.MonkeyPatch 环境变量补丁器
    @returns: Generator[tuple[TestClient, str], None, None] (TestClient 实例, Mock 服务根地址)
    @route: internal://tests/backend/conftest.py/app_client
    @throws: Exception 清理与重置异常
    """
    import httpx

    httpx.post(f"{mock_feishu_server}/mode", json={"mode": "ok"}, timeout=5.0)
    httpx.delete(f"{mock_feishu_server}/messages", timeout=5.0)

    db_path = tmp_path / "test_tickets.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("FEISHU_WEBHOOK_URL", f"{mock_feishu_server}/webhook")
    monkeypatch.setenv("FEISHU_TIMEOUT_SECONDS", "1.0")
    monkeypatch.setenv("MODEL_BASE_URL", "https://mock-llm.invalid/v1")
    monkeypatch.setenv("MODEL_API_KEY", "test-key-placeholder")
    monkeypatch.setenv("MODEL_NAME", "mimo-v2.6-flash")

    settings.reload()
    runtime_ai_config.update(active_profile="env_default", enable_ollama_fallback=False)
    reconfigure_database(settings.DATABASE_URL)

    from app.database import engine
    from app.main import app

    Base.metadata.create_all(bind=engine)
    with TestClient(app) as client:
        yield client, mock_feishu_server
