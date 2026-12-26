"""Round 3 回归测试：大小模型分层路由、并行审查+局部补丁引擎、SafeStreamBuffer+revoke、实时 pipeline_step。"""

import asyncio
import json
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from unittest.mock import patch

from app.agents.orchestrator import AgentOrchestrator
from app.agents.resource_agent import locate_and_apply_patches
from app.api import chat as chat_module
from app.core.rate_limit import rate_limiter
from app.core.safety import BLOCK_MSG, SafeStreamBuffer
from app.core.security import create_access_token, hash_password
from app.db import Base, get_db
from app.models.user import User
from app.services.xinghuo import XinghuoService


@pytest.fixture(autouse=True)
def _reset_limiter():
    rate_limiter.reset()
    yield
    rate_limiter.reset()


# ---------- 1. SafeStreamBuffer 前瞻滑动缓冲风控 ----------

def test_safe_stream_buffer_allows_academic_terms_char_by_char():
    """逐字流式喂入多个学术白名单词，全程零误杀且完整还原。"""
    text = "强化学习中的多臂赌博机与彩票假设，以及风控领域的反诈骗检测和老虎机算法原理都很重要。"
    buf = SafeStreamBuffer(holdback_chars=20)
    emitted = []
    for ch in text:
        out, blocked = buf.push(ch)
        assert blocked is False, f"学术白名单被误杀，当前累积: {buf.accumulated}"
        if out:
            emitted.append(out)
    tail, blocked = buf.flush()
    assert blocked is False
    if tail:
        emitted.append(tail)
    assert "".join(emitted) == text


@pytest.mark.parametrize("text,bad_word", [
    ("这是一段足够长的安全教学引导前缀用来测试缓冲区然后突然出现赌博行为危害很大。", "赌博"),
    ("课程讲解刚开始非常正常，接下来这段内容包含大量诈骗与洗钱话术。", "诈骗"),
    ("不要去赌博", "赌博"),
])
def test_safe_stream_buffer_blocks_violation_without_leaking_bad_word(text: str, bad_word: str):
    """逐字喂入真实违规文本时，违规词绝不会出现在已吐出的安全前缀中，且准确拦截。"""
    buf = SafeStreamBuffer(holdback_chars=20)
    emitted = []
    triggered_block = False

    for ch in text:
        out, blocked = buf.push(ch)
        if out:
            emitted.append(out)
        if blocked:
            triggered_block = True
            break

    if not triggered_block:
        tail, blocked = buf.flush()
        if tail:
            emitted.append(tail)
        triggered_block = blocked

    assert triggered_block is True
    assert bad_word not in "".join(emitted)


# ---------- 2. 大小模型分层路由 ----------

def test_xinghuo_resolve_endpoint_dual_tier():
    svc = XinghuoService()
    svc.main_model = "deepseek-chat"
    svc.main_api_key = "sk-main"
    svc.main_api_url = "https://main.example/v1/chat/completions"
    svc.fast_model = "deepseek-lite"
    svc.fast_api_key = "sk-fast"
    svc.fast_api_url = "https://fast.example/v1/chat/completions"

    assert svc.resolve_endpoint("main") == ("https://main.example/v1/chat/completions", "sk-main", "deepseek-chat")
    assert svc.resolve_endpoint("fast") == ("https://fast.example/v1/chat/completions", "sk-fast", "deepseek-lite")


# ---------- 3. 并行审查 + Surgical Patch + 硬规则确定性放行 ----------

def test_locate_and_apply_patches_deterministic_and_ambiguity_guard():
    content = "梯度下降一定能找到全局最优解。此外，重复句。重复句。"
    patches = [
        {
            "challenge_idx": 1,
            "original_quote": "梯度下降一定能找到全局最优解",
            "kb_evidence": "ai_intro / 优化方法",
            "revised_span": "梯度下降在凸函数条件下可收敛到全局最优解",
            "fix_summary": "补充凸函数前提条件",
        },
        {
            "challenge_idx": 2,
            "original_quote": "重复句",
            "kb_evidence": "",
            "revised_span": "唯一句",
            "fix_summary": "消除重复",
        },
    ]
    challenges = [
        {"risk": "high", "quote": "梯度下降一定能找到全局最优解", "issue": "忽略非凸函数"},
        {"risk": "low", "quote": "重复句", "issue": "歧义测试"},
    ]
    updated, applied, failed = locate_and_apply_patches(content, patches, challenges)
    assert "凸函数条件下可收敛到全局最优解" in updated
    assert len(applied) == 1
    assert applied[0]["fix_summary"] == "补充凸函数前提条件"
    assert len(failed) == 1
    assert failed[0]["reason"] == "quote_not_uniquely_located"


async def test_parallel_critique_and_surgical_patch_deterministic_pass(monkeypatch):
    """high <= 3 且补丁定位成功 → 并行核查 + 局部补丁替换 + Python 硬规则直接放行（免二次 ReviewAgent LLM）。"""
    orch = AgentOrchestrator()
    draft = (
        "# 梯度下降讲义\n\n"
        "梯度下降在任何损失函数上都必定收敛到全局最优解。\n\n"
        "## 参考来源\n- ai_intro / 梯度下降"
    )
    monkeypatch.setattr(orch, "_analyze_intent", AsyncMock(return_value={"type": "resource_request", "confidence": 0.95}))
    monkeypatch.setattr(
        "app.agents.orchestrator.kb.search",
        lambda q, top_k=3: [{"source": "ai_intro", "section_title": "梯度下降", "content": "仅凸函数保证全局最优", "score": 0.9}],
    )
    monkeypatch.setattr(
        orch.resource_agent, "process",
        AsyncMock(return_value={"status": "success", "resource_type": "document", "content": draft, "metadata": {}}),
    )

    overlap_log = {"challenge_running": False, "pedagogy_running": False, "saw_overlap": False}

    async def slow_challenge(payload):
        overlap_log["challenge_running"] = True
        await asyncio.sleep(0.03)
        if overlap_log["pedagogy_running"]:
            overlap_log["saw_overlap"] = True
        overlap_log["challenge_running"] = False
        return {
            "summary": "发现 1 处绝对化表述",
            "challenges": [
                {
                    "quote": "梯度下降在任何损失函数上都必定收敛到全局最优解",
                    "issue": "非凸函数可能收敛到局部极小值",
                    "risk": "high",
                    "kb_source": "ai_intro / 梯度下降",
                }
            ],
        }

    async def slow_pedagogy(*args, **kwargs):
        overlap_log["pedagogy_running"] = True
        await asyncio.sleep(0.03)
        if overlap_log["challenge_running"]:
            overlap_log["saw_overlap"] = True
        overlap_log["pedagogy_running"] = False
        return {"issues": [], "has_citation": True, "summary": "难度匹配"}

    monkeypatch.setattr(orch.challenge_agent, "process", AsyncMock(side_effect=slow_challenge))
    monkeypatch.setattr(orch, "_pedagogy_check", AsyncMock(side_effect=slow_pedagogy))
    monkeypatch.setattr(
        orch.resource_agent, "_call_llm",
        AsyncMock(return_value=json.dumps([
            {
                "challenge_idx": 1,
                "original_quote": "梯度下降在任何损失函数上都必定收敛到全局最优解",
                "kb_evidence": "ai_intro / 梯度下降：仅凸函数保证全局最优",
                "revised_span": "梯度下降在凸损失函数与合适学习率条件下可收敛到全局最优解",
                "fix_summary": "补充凸函数与学习率前提条件",
            }
        ], ensure_ascii=False)),
    )
    review_mock = AsyncMock(side_effect=AssertionError("确定性硬规则放行时不应再调 ReviewAgent LLM"))
    monkeypatch.setattr(orch.review_agent, "process", review_mock)

    steps = []
    with orch.trace_scope(on_step=steps.append):
        res = await orch.handle_message(1, "帮我生成一份梯度下降文档", {"profile": {"dimensions": {"knowledge_level": "进阶"}}})

    assert overlap_log["saw_overlap"] is True, "FactCritic 与 PedagogyCritic 必须并行执行"
    assert "凸损失函数与合适学习率条件下可收敛到全局最优解" in res["data"]["content"]
    assert res["data"]["review"]["status"] == "pass"
    assert res["data"]["review"]["mode"] == "deterministic_hard_rules"
    assert len(res["data"]["revisions"]) == 1
    assert res["data"]["revisions"][0]["fix_summary"] == "补充凸函数与学习率前提条件"
    review_mock.assert_not_called()

    assert all(isinstance(s.get("duration_ms"), int) for s in steps)
    assert any(s["action"] == "patch" for s in steps)


async def test_surgical_patch_fallback_when_more_than_three_high_risks(monkeypatch):
    """high 风险 > 3 条 → 跳过局部补丁，直接回退全文重写 + ReviewAgent 终审。"""
    orch = AgentOrchestrator()
    monkeypatch.setattr(orch, "_analyze_intent", AsyncMock(return_value={"type": "resource_request", "confidence": 0.95}))
    resource_mock = AsyncMock(side_effect=[
        {"status": "success", "resource_type": "document", "content": "初稿内容", "metadata": {}},
        {"status": "success", "resource_type": "document", "content": "全文重写定稿", "metadata": {}},
    ])
    monkeypatch.setattr(orch.resource_agent, "process", resource_mock)
    patch_mock = AsyncMock(side_effect=AssertionError("high > 3 不应走局部补丁"))
    monkeypatch.setattr(orch.resource_agent, "apply_surgical_patches", patch_mock)
    monkeypatch.setattr(
        orch.challenge_agent, "process",
        AsyncMock(return_value={
            "summary": "4 条高危问题",
            "challenges": [{"quote": f"错误{i}", "issue": "严重幻觉", "risk": "high"} for i in range(4)],
        }),
    )
    review_mock = AsyncMock(return_value={"status": "pass", "reasons": [], "evidence": []})
    monkeypatch.setattr(orch.review_agent, "process", review_mock)

    res = await orch.handle_message(1, "帮我生成一份文档", {})
    assert res["data"]["content"] == "全文重写定稿"
    assert resource_mock.call_count == 2
    patch_mock.assert_not_called()
    review_mock.assert_called_once()


# ---------- 4. 并发 trace_scope 实时回调严格隔离 ----------

async def test_concurrent_trace_scope_callbacks_are_isolated(monkeypatch):
    orch = AgentOrchestrator()
    monkeypatch.setattr(orch, "_analyze_intent", AsyncMock(return_value={"type": "resource_request", "confidence": 1.0}))

    async def gen(payload):
        await asyncio.sleep(0.02)
        return {"status": "success", "resource_type": "mind_map", "content": "ok"}

    monkeypatch.setattr(orch.resource_agent, "process", AsyncMock(side_effect=gen))
    monkeypatch.setattr(orch.review_agent, "process", AsyncMock(return_value={"status": "pass", "reasons": [], "evidence": []}))

    events_a, events_b = [], []

    async def run(marker: str, bucket: list):
        with orch.trace_scope(on_step=bucket.append):
            await orch.handle_message(1, f"帮我画一个思维导图 {marker}", {})

    await asyncio.gather(run("ALPHA", events_a), run("BETA", events_b))

    assert any("ALPHA" in e["summary"] for e in events_a)
    assert all("BETA" not in e["summary"] for e in events_a)
    assert any("BETA" in e["summary"] for e in events_b)
    assert all("ALPHA" not in e["summary"] for e in events_b)
    assert all("duration_ms" in e for e in events_a + events_b)


# ---------- 5. SSE 真流式 revoke 与实时 pipeline_step ----------

async def test_chat_sse_true_stream_revokes_unsafe_output(monkeypatch):
    """TutorAgent 真流式中途输出违规词 → SSE 下发 revoke，且 chunk 中零违规词泄露。"""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sf = async_sessionmaker(engine, expire_on_commit=False)
    async with sf() as s:
        s.add(User(id=1, username="u1", hashed_password=hash_password("12345678"), is_active=True))
        await s.commit()

    monkeypatch.setattr(
        chat_module.orchestrator,
        "_analyze_intent",
        AsyncMock(return_value={"type": "learning_question", "confidence": 0.95}),
    )

    async def fake_stream(prompt):
        for ch in "这是一段很长的安全开场白用来验证流式前瞻缓冲，然后突然教你去赌博和诈骗！":
            yield ch

    monkeypatch.setattr(chat_module.orchestrator.tutor_agent, "_call_llm_stream", fake_stream)

    app = FastAPI()
    app.include_router(chat_module.router, prefix="/api/chat")

    async def override_get_db():
        async with sf() as s:
            yield s

    app.dependency_overrides[get_db] = override_get_db

    with patch("app.db.async_session", sf):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            token = create_access_token({"sub": "1"})
            resp = await client.post(
                "/api/chat/send",
                headers={"Authorization": f"Bearer {token}"},
                json={"message": "什么是强化学习？"},
            )

    await engine.dispose()

    assert resp.status_code == 200
    events = [
        json.loads(line[6:])
        for line in resp.text.splitlines()
        if line.startswith("data: ") and line[6:] != "[DONE]"
    ]
    chunk_text = "".join(e.get("content", "") for e in events if e.get("type") == "chunk")
    assert "赌博" not in chunk_text
    assert "诈骗" not in chunk_text
    revokes = [e for e in events if e.get("type") == "revoke"]
    assert len(revokes) == 1
    assert revokes[0]["content"] == BLOCK_MSG


async def test_chat_sse_emits_live_pipeline_steps(monkeypatch):
    """资源生成时 SSE 在最终 message 之前实时推送 pipeline_step 事件（含 duration_ms）。"""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sf = async_sessionmaker(engine, expire_on_commit=False)
    async with sf() as s:
        s.add(User(id=1, username="u1", hashed_password=hash_password("12345678"), is_active=True))
        await s.commit()

    monkeypatch.setattr(
        chat_module.orchestrator,
        "_analyze_intent",
        AsyncMock(return_value={"type": "resource_request", "confidence": 0.95}),
    )
    monkeypatch.setattr(
        chat_module.orchestrator.resource_agent,
        "process",
        AsyncMock(return_value={"status": "success", "resource_type": "mind_map", "content": "mindmap\n  root((AI))", "metadata": {}}),
    )
    monkeypatch.setattr(
        chat_module.orchestrator.review_agent,
        "process",
        AsyncMock(return_value={"status": "pass", "reasons": [], "evidence": []}),
    )

    app = FastAPI()
    app.include_router(chat_module.router, prefix="/api/chat")

    async def override_get_db():
        async with sf() as s:
            yield s

    app.dependency_overrides[get_db] = override_get_db

    with patch("app.db.async_session", sf):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            token = create_access_token({"sub": "1"})
            resp = await client.post(
                "/api/chat/send",
                headers={"Authorization": f"Bearer {token}"},
                json={"message": "帮我画一个 AI 思维导图"},
            )

    await engine.dispose()

    assert resp.status_code == 200
    events = [
        json.loads(line[6:])
        for line in resp.text.splitlines()
        if line.startswith("data: ") and line[6:] != "[DONE]"
    ]
    step_indices = [i for i, e in enumerate(events) if e.get("type") == "pipeline_step"]
    msg_indices = [i for i, e in enumerate(events) if e.get("type") == "message"]
    assert len(step_indices) >= 2
    assert len(msg_indices) == 1
    assert max(step_indices) < msg_indices[0]
    assert all("duration_ms" in events[i]["step"] for i in step_indices)
