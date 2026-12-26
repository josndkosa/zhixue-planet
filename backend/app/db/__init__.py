"""数据库配置（支持 SQLite 开发零配置与 PostgreSQL 生产双驱动）"""
from sqlalchemy import event
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase

from app.config import DATABASE_URL, DEBUG


def _is_sqlite_url(url: str) -> bool:
    return (url or "").startswith("sqlite")


def _build_engine_kwargs(url: str, debug: bool) -> dict:
    kwargs: dict = {"echo": debug}
    if _is_sqlite_url(url):
        kwargs["connect_args"] = {"timeout": 30}
    else:
        # PostgreSQL (postgresql+asyncpg://...) 生产连接池配置
        kwargs["pool_size"] = 10
        kwargs["max_overflow"] = 20
        kwargs["pool_pre_ping"] = True
        kwargs["pool_recycle"] = 1800
    return kwargs


# 创建异步引擎
engine = create_async_engine(DATABASE_URL, **_build_engine_kwargs(DATABASE_URL, DEBUG))


if _is_sqlite_url(DATABASE_URL):
    @event.listens_for(engine.sync_engine, "connect")
    def _configure_sqlite_pragmas(dbapi_connection, _connection_record):
        """开启 SQLite WAL 模式与 busy_timeout，提升本地并发读写稳定性。"""
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA busy_timeout=30000")
            cursor.execute("PRAGMA synchronous=NORMAL")
        except Exception:
            pass
        finally:
            cursor.close()


# 创建异步会话工厂
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


async def get_db():
    """获取数据库会话"""
    async with async_session() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def init_db():
    """初始化数据库"""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
