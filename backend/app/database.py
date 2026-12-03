"""SQLAlchemy 2.0 数据库连接引擎与会话管理。

默认面向考题要求使用 SQLite（开启 WAL 模式保障并发与重启持久化），
同时通过 DATABASE_URL 环境变量保持对 MySQL 等方言的平滑兼容。
"""

from pathlib import Path
from typing import Generator

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings


class Base(DeclarativeBase):
    """全局 SQLAlchemy 2.0 声明式模型基类。"""

    pass


def _build_engine(database_url: str) -> Engine:
    """根据数据库连接串构建适配 SQLite 或 MySQL 的 SQLAlchemy 引擎。

    @param database_url: str 数据库连接字符串（支持 sqlite:///... 与 mysql+pymysql://...）
    @returns: Engine 初始化完成并绑定 PRAGMA 钩子的 SQLAlchemy 引擎
    @route: internal://backend/app/database.py/_build_engine
    @throws: OSError 当本地 SQLite 数据目录无权限创建时抛出异常
    """
    is_sqlite = database_url.startswith("sqlite")
    connect_args = {}

    if is_sqlite:
        connect_args["check_same_thread"] = False
        # 若为文件型 SQLite，自动确保父目录存在
        raw_path = database_url.replace("sqlite:////", "/").replace("sqlite:///", "")
        if raw_path and raw_path != ":memory:":
            db_file = Path(raw_path)
            if not db_file.is_absolute():
                db_file = Path.cwd() / db_file
            db_file.parent.mkdir(parents=True, exist_ok=True)
        eng = create_engine(database_url, connect_args=connect_args, future=True)

        @event.listens_for(eng, "connect")
        def _set_sqlite_pragma(dbapi_conn: object, _record: object) -> None:
            """为每个 SQLite 连接启用 WAL 日志模式、外键约束与写锁等待。

            @param dbapi_conn: object 底层 DB-API 连接对象
            @param _record: object 连接池记录占位参数
            @returns: None
            @route: internal://backend/app/database.py/_set_sqlite_pragma
            @throws: 无异常
            """
            cursor = dbapi_conn.cursor()  # type: ignore[attr-defined]
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.execute("PRAGMA busy_timeout=5000;")
            cursor.close()

        return eng

    return create_engine(
        database_url,
        pool_pre_ping=True,
        pool_recycle=1800,
        future=True,
    )


engine: Engine = _build_engine(settings.DATABASE_URL)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def reconfigure_database(database_url: str) -> None:
    """在测试或运行时重新绑定数据库引擎（仅供测试套件隔离数据库使用）。

    @param database_url: str 目标数据库连接字符串
    @returns: None
    @route: internal://backend/app/database.py/reconfigure_database
    @throws: Exception 引擎重建失败时抛出异常
    """
    global engine
    engine.dispose()
    engine = _build_engine(database_url)
    SessionLocal.configure(bind=engine)


def ensure_schema_migrations(target_engine: Engine | None = None) -> None:
    """检查存量数据库表结构并执行幂等增量列迁移，保障老数据库文件零破坏平滑升级。

    @param target_engine: Engine | None 可选指定数据库引擎，默认使用全局 engine
    @returns: None
    @route: internal://backend/app/database.py/ensure_schema_migrations
    @throws: Exception 迁移 SQL 执行异常时抛出
    """
    eng = target_engine or engine
    inspector = inspect(eng)
    if "tickets" in inspector.get_table_names():
        cols = {col["name"] for col in inspector.get_columns("tickets")}
        if "ai_reason" not in cols:
            with eng.begin() as conn:
                conn.execute(text("ALTER TABLE tickets ADD COLUMN ai_reason TEXT NOT NULL DEFAULT ''"))


def get_db() -> Generator[Session, None, None]:
    """FastAPI 请求级数据库会话依赖生成器。

    @param: 无
    @returns: Generator[Session, None, None] 产出单次请求周期内的 ORM 会话
    @route: internal://backend/app/database.py/get_db
    @throws: Exception 发生未捕获业务异常时确保会话安全关闭
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
