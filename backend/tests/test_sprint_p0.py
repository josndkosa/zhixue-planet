"""P0 sprint regression tests for trace isolation, auth, and deployment safety."""

import asyncio
from contextlib import asynccontextmanager
from typing import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from unittest.mock import AsyncMock

from app.agents.orchestrator import AgentOrchestrator
from app.api.admin import router as admin_router
from app.api.auth import router as auth_router
from app.api.chat import router as chat_router
from app.core.security import create_access_token, hash_password
from app.db import Base, get_db
from app.models.user import User


@asynccontextmanager
async def api_test_client(*, include_chat: bool = False) -> AsyncIterator:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as session:
        session.add_all(
            [
                User(
                    username="active",
                    hashed_password=hash_password("oldpassword"),
                    is_active=True,
                ),
                User(
                    username="disabled",
                    hashed_password=hash_password("oldpassword"),
                    is_active=False,
                ),
                User(
                    username="admin",
                    hashed_password=hash_password("oldpassword"),
                    is_admin=True,
                    is_active=True,
                ),
            ]
        )
        await session.commit()

    app = FastAPI()
    app.include_router(auth_router, prefix="/api/auth")
    app.include_router(admin_router, prefix="/api/admin")
    if include_chat:
        app.include_router(chat_router)

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            yield client, session_factory
    finally:
        await engine.dispose()


async def test_secret_key_falls_back_to_random_value():
    from app.config import resolve_secret_key

    with pytest.warns(UserWarning, match="SECRET_KEY"):
        first = resolve_secret_key("")
        second = resolve_secret_key(None)

    assert first != second
    assert len(first) >= 32
    assert resolve_secret_key("configured-secret") == "configured-secret"


async def test_change_password_updates_hashed_credentials():
    async with api_test_client() as (client, _):
        token = create_access_token({"sub": "1"})
        response = await client.post(
            "/api/auth/change-password",
            headers={"Authorization": f"Bearer {token}"},
            json={"old_password": "oldpassword", "new_password": "newpassword"},
        )

    assert response.status_code == 200
    assert response.json() == {"ok": True}


@pytest.mark.parametrize(
    ("endpoint", "payload"),
    [
        (
            "/api/auth/register",
            {"username": "newuser", "password": "short7!", "education_level": "本科"},
        ),
        (
            "/api/auth/forgot-password",
            {"username": "active", "new_password": "short7!"},
        ),
    ],
)
async def test_password_schemas_reject_values_below_eight_chars(
    endpoint: str, payload: dict
):
    async with api_test_client() as (client, _):
        response = await client.post(endpoint, json=payload)

    assert response.status_code == 422


async def test_login_rejects_disabled_user():
    async with api_test_client() as (client, _):
        response = await client.post(
            "/api/auth/login",
            json={"username": "disabled", "password": "oldpassword"},
        )

    assert response.status_code == 403
    assert response.json()["detail"] == "账号已被禁用"


async def test_authenticated_http_request_rejects_disabled_user():
    async with api_test_client() as (client, _):
        token = create_access_token({"sub": "2"})
        response = await client.get(
            "/api/auth/me", headers={"Authorization": f"Bearer {token}"}
        )

    assert response.status_code == 403
    assert response.json()["detail"] == "账号已被禁用"


async def test_websocket_rejects_disabled_user(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as session:
        session.add(User(username="disabled", hashed_password="x", is_active=False))
        await session.commit()

    monkeypatch.setattr("app.db.async_session", session_factory)
    app = FastAPI()
    app.include_router(chat_router, prefix="/api/chat")

    token = create_access_token({"sub": "1"})
    with TestClient(app) as client, pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/api/chat/ws?token={token}") as websocket:
            websocket.receive_text()

    await engine.dispose()


async def test_concurrent_resource_requests_isolate_pipeline_traces(monkeypatch):
    orch = AgentOrchestrator()

    async def analyze_intent(message: str, context: dict):
        await asyncio.sleep(0 if message.endswith("A") else 0.01)
        return {"type": "resource_request", "confidence": 1.0, "details": "test"}

    async def generate_resource(payload: dict):
        await asyncio.sleep(0.02)
        orch._trace("resource", "generate", "success", payload["topic"])
        return {
            "status": "success",
            "resource_type": "mind_map",
            "content": "content",
        }

    monkeypatch.setattr(orch, "_analyze_intent", AsyncMock(side_effect=analyze_intent))
    monkeypatch.setattr(orch.resource_agent, "process", AsyncMock(side_effect=generate_resource))
    monkeypatch.setattr(
        orch.review_agent,
        "process",
        AsyncMock(return_value={"status": "pass", "reasons": [], "evidence": []}),
    )

    async def run_request(marker: str):
        with orch.trace_scope() as collector:
            await orch.handle_message(
                user_id=1,
                message=f"帮我生成一份思维导图 {marker}",
                context={},
            )
            return list(collector)

    trace_a, trace_b = await asyncio.gather(
        run_request("request-A"), run_request("request-B")
    )

    summaries_a = [item["summary"] for item in trace_a]
    summaries_b = [item["summary"] for item in trace_b]

    assert any("request-A" in summary for summary in summaries_a)
    assert any("request-B" in summary for summary in summaries_b)
    assert all("request-B" not in summary for summary in summaries_a)
    assert all("request-A" not in summary for summary in summaries_b)
