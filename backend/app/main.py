"""FastAPI 后端主入口。"""

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import SessionLocal, engine, ensure_schema_migrations
from app.models import Base
from app.routers import admin_tickets, public_tickets
from app.services.seed_service import ensure_baseline_data


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    """应用生命周期上下文管理器：启动时自动建表、执行增量列迁移并预置考题基线数据。

    @param _app: FastAPI 应用实例
    @returns: AsyncGenerator[None, None] 异步上下文生成器
    @route: internal://backend/app/main.py/lifespan
    @throws: Exception 数据库初始化异常时中止启动
    """
    Base.metadata.create_all(bind=engine)
    ensure_schema_migrations(engine)
    db = SessionLocal()
    try:
        ensure_baseline_data(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="AI Ticket 智能工单管理与自动化系统",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(public_tickets.router)
app.include_router(admin_tickets.router)


@app.get("/api/health")
def health_check() -> dict[str, object]:
    """后端服务健康检查接口。

    @param: 无
    @returns: dict[str, object] 服务运行状态与非敏感配置摘要
    @route: GET /api/health
    @throws: 无异常
    """
    return {
        "status": "ok",
        "model_name": settings.MODEL_NAME,
        "feishu_timeout_seconds": settings.FEISHU_TIMEOUT_SECONDS,
    }
