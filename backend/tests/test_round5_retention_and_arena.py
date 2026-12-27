"""Round 5 回归测试：互动测验解析器 + 画像手动校准 + 双画像实时并发 Arena SSE"""
from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.agents.resource_agent import parse_interactive_questions
from app.api.arena import router as arena_router
from app.api.profile import router as profile_router
from app.core.security import get_current_user
from app.db import Base, get_db
from app.models.profile import ProfileDimension, StudentProfile
from app.models.user import User


def test_parse_interactive_questions_multiple_formats():
    """验证互动题目解析器对 JSON 数组、JSON 对象、分阶 Markdown 与练习题 Markdown 的容错提取。"""
    # 1. JSON 代码块（数组）
    json_arr_md = """# 分阶测试题：梯度下降
```json
[
  {"type": "choice", "question": "学习率过大容易导致什么？", "options": ["发散震荡", "立刻收敛", "显存清零", "无变化"], "answer": 0, "explanation": "步长超界会在谷底两侧震荡。", "difficulty_tier": "easy", "topic": "梯度下降"},
  {"type": "truefalse", "question": "凸函数局部最优即全局最优。", "options": ["正确", "错误"], "answer": true, "explanation": "凸性保证。", "difficulty_tier": "medium"}
]
```"""
    q1 = parse_interactive_questions(json_arr_md, "梯度下降")
    assert len(q1) == 2
    assert q1[0]["type"] == "choice" and q1[0]["answer"] == 0 and q1[0]["difficulty_tier"] == "easy"
    assert q1[1]["type"] == "truefalse" and q1[1]["answer"] is True and q1[1]["difficulty_tier"] == "medium"

    # 2. JSON 代码块（对象 wrapper + 字母答案）
    json_obj_md = """```json
{"questions": [{"question": "BPFO 代表什么？", "options": ["外圈故障", "内圈故障", "保持架", "滚动体"], "answer": "A", "difficulty": "hard"}]}
```"""
    q2 = parse_interactive_questions(json_obj_md, "轴承故障")
    assert len(q2) == 1
    assert q2[0]["answer"] == 0 and q2[0]["difficulty_tier"] == "hard"

    # 3. 练习题 Markdown 格式（无 JSON 块）
    ex_md = """## 初级

**1. RAG 的核心作用是什么？**
A. 降低显存
B. 检索外部知识抑制幻觉
C. 替代数据库
D. 删除提示词

**答案：B**
**解析：** 生成前检索相关切片注入 prompt。

## 高级

**2. 重叠滑窗可以直接随机划分 train_test_split。**
**题型：** 判断
**答案：** 错误
**解析：** 会产生相邻窗口时间泄露。
"""
    q3 = parse_interactive_questions(ex_md, "RAG")
    assert len(q3) == 2
    assert q3[0]["type"] == "choice" and q3[0]["answer"] == 1 and q3[0]["difficulty_tier"] == "easy"
    assert q3[1]["type"] == "truefalse" and q3[1]["answer"] is False and q3[1]["difficulty_tier"] == "hard"

    # 4. 破损/纯正文输入不抛错，安全返回空列表
    assert parse_interactive_questions("```json\n{broken\n```\n普通讲解正文", "测试") == []
    assert parse_interactive_questions("", "空") == []


@pytest.mark.asyncio
async def test_profile_calibrate_persists_and_overrides_evidence():
    """验证 PUT /api/profile/calibrate 写入 evidence='用户手动校准' 且路由不被 /{user_id} 抢占。"""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with session_maker() as seed_db:
        user = User(id=42, username="calib_user", hashed_password="x")
        seed_db.add(user)
        await seed_db.commit()

    app = FastAPI()
    app.include_router(profile_router, prefix="/api/profile")

    async def override_get_db():
        async with session_maker() as s:
            yield s
            await s.commit()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=42, username="calib_user", is_admin=False)

    client = TestClient(app)
    r_bad = client.put("/api/profile/calibrate", json={"dimensions": {"unknown_dim": "foo"}})
    assert r_bad.status_code == 400

    r_ok = client.put(
        "/api/profile/calibrate",
        json={
            "dimensions": {
                "knowledge_level": "零基础入门",
                "learning_preference": "通俗类比与分步图示",
                "learning_pace": "慢速循序",
                "interest_areas": "工业预测性维护",
            }
        },
    )
    assert r_ok.status_code == 200
    body = r_ok.json()
    assert body["status"] == "calibrated"
    dims_map = {d["dimension_type"]: d for d in body["dimensions"]}
    assert dims_map["knowledge_level"]["value"] == "零基础入门"
    assert dims_map["knowledge_level"]["evidence"] == "用户手动校准"
    assert dims_map["knowledge_level"]["confidence"] == 1.0

    # 二次校验数据库确实落盘
    async with session_maker() as check_db:
        p = await check_db.scalar(select(StudentProfile).where(StudentProfile.user_id == 42))
        assert p is not None
        rows = (await check_db.execute(select(ProfileDimension).where(ProfileDimension.profile_id == p.id))).scalars().all()
        assert len(rows) == 4
        assert all(r.evidence == "用户手动校准" for r in rows)

    await engine.dispose()


def test_arena_gallery_and_dual_lane_sse_isolation():
    """验证 /api/chat/arena-gallery 与 /api/chat/arena-compare 双路并发 trace_scope 严格隔离不串台。"""
    from app.agents.orchestrator import orchestrator

    app = FastAPI()
    app.include_router(arena_router, prefix="/api/chat")
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=7, username="tester", is_admin=False)

    client = TestClient(app)

    # 1. 公开基准归档
    rg = client.get("/api/chat/arena-gallery")
    assert rg.status_code == 200
    g_data = rg.json()
    assert {"P1", "P2", "P3"}.issubset(set(g_data["presets"].keys()))
    assert len(g_data["gallery"]) == 3
    for item in g_data["gallery"]:
        assert item["generated_at"] and item["model_signature"]
        assert "历史基准实测归档" in item["source_tag"]

    # 2. 双路并发 SSE（验证左右画像独立透传 + trace_scope 零串台）
    seen_profiles: dict[str, dict] = {}

    async def fake_generate_verified_resource(
        user_id: int,
        resource_type: str,
        topic: str,
        profile: dict,
        difficulty: str = "medium",
        adapt_mode: str | None = None,
        domain_id: str | None = None,
        **kwargs,
    ):
        tag = profile["dimensions"]["knowledge_level"]
        seen_profiles[tag] = {"difficulty": difficulty, "adapt_mode": adapt_mode, "domain_id": domain_id}
        orchestrator._trace("resource", "generate", "success", f"LANE_TAG={tag}", duration_ms=120)
        await asyncio.sleep(0.03 if "高" in tag else 0.01)
        orchestrator._trace("review", "verify", "pass", f"REVIEW_TAG={tag}", duration_ms=5)
        return {
            "status": "success",
            "resource_type": resource_type,
            "title": f"{topic} - {tag}",
            "content": f"# {tag} 定制内容\n\n> 参考来源：{domain_id}",
            "metadata": {"difficulty": difficulty},
            "review": {"status": "pass"},
            "debate": {"challenges": []},
            "revisions": [],
            "pipeline": orchestrator.get_trace(),
        }

    with patch.object(orchestrator, "generate_verified_resource", side_effect=fake_generate_verified_resource):
        resp = client.post(
            "/api/chat/arena-compare",
            json={
                "topic": "梯度下降与学习率调度",
                "domain_id": "ai_intro",
                "resource_type": "document",
                "left_profile": {
                    "label": "P1 高阶",
                    "summary": "科班",
                    "dimensions": {"knowledge_level": "高级"},
                    "difficulty": "hard",
                    "adapt_mode": "advance",
                },
                "right_profile": {
                    "label": "P2 零基础",
                    "summary": "非科班",
                    "dimensions": {"knowledge_level": "零基础"},
                    "difficulty": "easy",
                    "adapt_mode": "degrade",
                },
            },
        )
    assert resp.status_code == 200
    events = []
    for line in resp.text.splitlines():
        if line.startswith("data: ") and line[6:] != "[DONE]":
            events.append(json.loads(line[6:]))

    left_steps = [e["step"]["summary"] for e in events if e.get("type") == "pipeline_step" and e.get("lane") == "left"]
    right_steps = [e["step"]["summary"] for e in events if e.get("type") == "pipeline_step" and e.get("lane") == "right"]
    assert len(left_steps) == 2 and all("高级" in s for s in left_steps)
    assert len(right_steps) == 2 and all("零基础" in s for s in right_steps)

    results = {e["lane"]: e["data"] for e in events if e.get("type") == "result"}
    assert "left" in results and "right" in results
    assert all("高级" in st["summary"] for st in results["left"]["pipeline"])
    assert all("零基础" in st["summary"] for st in results["right"]["pipeline"])
    assert seen_profiles["高级"]["adapt_mode"] == "advance"
    assert seen_profiles["零基础"]["adapt_mode"] == "degrade"
    assert seen_profiles["高级"]["domain_id"] == "ai_intro"
