"""Round 2 回归测试：三段式短事务、PostgreSQL/SQLite 双驱动迁移、公网限流保护。"""

from contextlib import asynccontextmanager
import inspect
import json
from typing import AsyncIterator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.api import chat as chat_module
from app.core.rate_limit import SlidingWindowRateLimiter, rate_limiter
from app.core.safety import BLOCK_MSG
from app.core.security import create_access_token, hash_password
from app.db import Base, _build_engine_kwargs, _is_sqlite_url
from app.db.migration import build_add_column_sql, get_table_columns, run_migrations
from app.models.chat import ChatMessage
from app.models.resource import LearningResource
from app.models.user import User


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    rate_limiter.reset()
    yield
    rate_limiter.reset()


@asynccontextmanager
async def tracked_chat_client() -> AsyncIterator:
    """带打开连接计数的内存 SQLite 客户端，验证 SSE 推理期零 DB 连接占用。"""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    raw_factory = async_sessionmaker(engine, expire_on_commit=False)
    stats = {"open_sessions": 0, "opened_total": 0, "max_concurrent": 0}

    class TrackedSessionFactory:
        def __call__(self):
            return self._ctx()

        @asynccontextmanager
        async def _ctx(self):
            stats["open_sessions"] += 1
            stats["opened_total"] += 1
            stats["max_concurrent"] = max(stats["max_concurrent"], stats["open_sessions"])
            try:
                async with raw_factory() as session:
                    yield session
            finally:
                stats["open_sessions"] -= 1

    tracked_factory = TrackedSessionFactory()

    async with raw_factory() as seed_session:
        seed_session.add_all([
            User(id=1, username="student", hashed_password=hash_password("12345678"), is_active=True, is_admin=False),
            User(id=2, username="admin", hashed_password=hash_password("12345678"), is_active=True, is_admin=True),
        ])
        await seed_session.commit()

    app = FastAPI()
    app.include_router(chat_module.router, prefix="/api/chat")

    try:
        with patch("app.db.async_session", tracked_factory):
            async def override_get_db():
                async with raw_factory() as s:
                    yield s
            from app.db import get_db
            app.dependency_overrides[get_db] = override_get_db
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                yield client, raw_factory, stats
    finally:
        await engine.dispose()


def test_chat_send_signature_does_not_hold_db_dependency():
    """POST /api/chat/send 签名禁止通过 Depends(get_db) 长持数据库会话。"""
    sig = inspect.signature(chat_module.send_message)
    assert "db" not in sig.parameters


async def test_chat_three_phase_short_tx_normal_resource_flow(monkeypatch):
    """正常资源生成流：阶段 A/C 各自短事务，阶段 B（handle_message）期间 open_sessions == 0。"""
    observed_open_during_llm = []

    async with tracked_chat_client() as (client, raw_factory, stats):
        async def fake_handle_message(user_id: int, message: str, context: dict):
            observed_open_during_llm.append(stats["open_sessions"])
            return {
                "type": "resource_generated",
                "agent": "resource",
                "response": "已生成文档",
                "data": {
                    "resource_type": "document",
                    "content": "# 神经网络入门",
                    "metadata": {"difficulty": "easy"},
                    "review": {"status": "pass", "reasons": [], "evidence": []},
                    "debate": {"challenges": [], "summary": ""},
                },
            }

        monkeypatch.setattr(chat_module.orchestrator, "handle_message", AsyncMock(side_effect=fake_handle_message))

        token = create_access_token({"sub": "1"})
        resp = await client.post(
            "/api/chat/send",
            headers={"Authorization": f"Bearer {token}"},
            json={"message": "帮我生成一份神经网络入门文档"},
        )
        assert resp.status_code == 200
        assert observed_open_during_llm == [0], f"LLM 推理期不应占用 DB 连接: {observed_open_during_llm}"
        assert stats["open_sessions"] == 0
        # 至少经过前置 A + 后置 C 两次独立短事务（不含 get_current_user 查询）
        assert stats["opened_total"] >= 2

        async with raw_factory() as s:
            msgs = (await s.execute(select(ChatMessage).order_by(ChatMessage.id))).scalars().all()
            assert [m.role for m in msgs] == ["user", "assistant"]
            resources = (await s.execute(select(LearningResource))).scalars().all()
            assert len(resources) == 1
            assert resources[0].extra_data["review"]["status"] == "pass"


async def test_chat_three_phase_short_tx_safety_block_flow(monkeypatch):
    """安全拦截流：命中违规输入立即返回拦截提示，不触发 LLM 推理。"""
    handle_mock = AsyncMock()
    monkeypatch.setattr(chat_module.orchestrator, "handle_message", handle_mock)

    async with tracked_chat_client() as (client, raw_factory, stats):
        token = create_access_token({"sub": "1"})
        with patch.object(chat_module, "check", return_value=(False, "blocked")):
            resp = await client.post(
                "/api/chat/send",
                headers={"Authorization": f"Bearer {token}"},
                json={"message": "违规测试内容"},
            )
        assert resp.status_code == 200
        assert BLOCK_MSG in resp.text
        handle_mock.assert_not_called()
        assert stats["open_sessions"] == 0

        async with raw_factory() as s:
            msgs = (await s.execute(select(ChatMessage))).scalars().all()
            assert len(msgs) == 0


async def test_chat_three_phase_short_tx_exception_flow(monkeypatch):
    """异常流：LLM 抛错时仍释放连接并由阶段 C 落库错误回复，无 Session 泄漏。"""
    observed_open = []

    async with tracked_chat_client() as (client, raw_factory, stats):
        async def failing_handle(user_id: int, message: str, context: dict):
            observed_open.append(stats["open_sessions"])
            raise RuntimeError("模拟上游超时")

        monkeypatch.setattr(chat_module.orchestrator, "handle_message", AsyncMock(side_effect=failing_handle))

        token = create_access_token({"sub": "1"})
        resp = await client.post(
            "/api/chat/send",
            headers={"Authorization": f"Bearer {token}"},
            json={"message": "解释梯度下降"},
        )
        assert resp.status_code == 200
        assert observed_open == [0]
        assert stats["open_sessions"] == 0
        assert "模拟上游超时" in resp.text

        async with raw_factory() as s:
            msgs = (await s.execute(select(ChatMessage).order_by(ChatMessage.id))).scalars().all()
            assert [m.role for m in msgs] == ["user", "assistant"]
            assert "模拟上游超时" in msgs[1].content


def test_sliding_window_rate_limiter_unit():
    """纯单元验证滑动窗口放行、超限 429 重试秒数及窗口过期恢复。"""
    limiter = SlidingWindowRateLimiter()
    allowed1, r1 = limiter.check("u:1", limit=2, window_seconds=60, now=100.0)
    allowed2, r2 = limiter.check("u:1", limit=2, window_seconds=60, now=110.0)
    allowed3, r3 = limiter.check("u:1", limit=2, window_seconds=60, now=120.0)
    assert (allowed1, r1) == (True, 0)
    assert (allowed2, r2) == (True, 0)
    assert allowed3 is False and r3 >= 1

    # 滑出 60 秒窗口后恢复放行
    allowed4, _ = limiter.check("u:1", limit=2, window_seconds=60, now=161.0)
    assert allowed4 is True


async def test_chat_endpoint_rate_limit_429_and_admin_higher_quota(monkeypatch):
    """集成验证普通用户超阈值返回 HTTP 429，管理员拥有更高配额。"""
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("RATE_LIMIT_WINDOW_SECONDS", "60")
    monkeypatch.setenv("RATE_LIMIT_USER_PER_WINDOW", "2")
    monkeypatch.setenv("RATE_LIMIT_ADMIN_PER_WINDOW", "5")
    monkeypatch.setattr(
        chat_module.orchestrator,
        "handle_message",
        AsyncMock(return_value={"type": "answer", "agent": "tutor", "response": "ok", "data": {}}),
    )

    async with tracked_chat_client() as (client, _, _):
        user_token = create_access_token({"sub": "1"})
        admin_token = create_access_token({"sub": "2"})

        for _ in range(2):
            r = await client.post(
                "/api/chat/send",
                headers={"Authorization": f"Bearer {user_token}"},
                json={"message": "什么是 AI？"},
            )
            assert r.status_code == 200

        blocked = await client.post(
            "/api/chat/send",
            headers={"Authorization": f"Bearer {user_token}"},
            json={"message": "第三次触发限流"},
        )
        assert blocked.status_code == 429
        assert "限流" in blocked.json()["detail"]
        assert "Retry-After" in blocked.headers

        # 管理员拥有独立更高配额，第 3 次仍可正常通过
        for _ in range(3):
            r_admin = await client.post(
                "/api/chat/send",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={"message": "管理员正常请求"},
            )
            assert r_admin.status_code == 200


def test_dual_db_engine_kwargs_and_migration_dialect_sql():
    """验证 SQLite / PostgreSQL 双驱动参数与迁移方言 SQL。"""
    assert _is_sqlite_url("sqlite+aiosqlite:///./zhixue_planet.db") is True
    assert _is_sqlite_url("postgresql+asyncpg://user:pass@localhost:5432/db") is False

    sq_kwargs = _build_engine_kwargs("sqlite+aiosqlite:///./local.db", False)
    assert "connect_args" in sq_kwargs
    assert "pool_size" not in sq_kwargs

    pg_kwargs = _build_engine_kwargs("postgresql+asyncpg://user:pass@pg:5432/db", False)
    assert pg_kwargs["pool_size"] == 10
    assert pg_kwargs["max_overflow"] == 20
    assert pg_kwargs["pool_pre_ping"] is True

    assert "DEFAULT FALSE" in build_add_column_sql("users", "is_admin", "postgresql")
    assert "DEFAULT TRUE" in build_add_column_sql("users", "is_active", "postgresql")
    assert "DEFAULT 0" in build_add_column_sql("users", "is_admin", "sqlite")
    assert "DEFAULT 1" in build_add_column_sql("users", "is_active", "sqlite")


async def test_migration_queries_information_schema_for_postgresql():
    """验证 PostgreSQL 方言下 get_table_columns 使用 information_schema.columns。"""
    fake_session = AsyncMock()
    fake_result = MagicMock()
    fake_result.fetchall.return_value = [("id",), ("username",), ("is_admin",)]
    fake_session.execute.return_value = fake_result

    cols = await get_table_columns(fake_session, "users", dialect_name="postgresql")
    assert cols == {"id", "username", "is_admin"}
    sql_text = str(fake_session.execute.call_args[0][0])
    assert "information_schema.columns" in sql_text


async def test_run_migrations_sqlite_adds_missing_columns():
    """验证 SQLite 真实旧表执行 run_migrations 可幂等补齐缺失列。"""
    from sqlalchemy import text

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    sf = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as conn:
        await conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, username VARCHAR(50))"))
        await conn.execute(text("INSERT INTO users (id, username) VALUES (1, 'admin')"))

    await run_migrations(session_factory=sf)
    await run_migrations(session_factory=sf)  # 幂等复跑

    async with sf() as s:
        cols = await get_table_columns(s, "users", dialect_name="sqlite")
        assert {"is_admin", "is_active", "avatar_url"}.issubset(cols)
        is_admin = await s.scalar(text("SELECT is_admin FROM users WHERE username = 'admin'"))
        assert is_admin == 1

    await engine.dispose()
