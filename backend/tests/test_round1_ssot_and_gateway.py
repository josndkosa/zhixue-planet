"""Round 1 回归测试：统一受控生成网关、数据库单源真相（SSOT）、路径过滤修复与 WS 死链路清理。"""

from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import AsyncIterator
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.api.chat import router as chat_router
from app.api.learning import router as learning_router
from app.api.resources import router as resources_router
from app.core.security import create_access_token, hash_password
from app.db import Base, get_db
from app.models.course import Course, CourseLesson
from app.models.exam import ExamQuestion, ExamRecord
from app.models.learning import LearningPath, LearningRecord
from app.models.profile import ProfileDimension, StudentProfile
from app.models.resource import LearningResource
from app.models.user import User


@asynccontextmanager
async def round1_test_client() -> AsyncIterator:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    now = datetime.utcnow()
    async with session_factory() as session:
        user1 = User(
            id=1,
            username="lmc",
            hashed_password=hash_password("12345678"),
            is_active=True,
            is_admin=False,
        )
        user2 = User(
            id=2,
            username="zxl",
            hashed_password=hash_password("12345678"),
            is_active=True,
            is_admin=False,
        )
        admin = User(
            id=3,
            username="admin",
            hashed_password=hash_password("12345678"),
            is_active=True,
            is_admin=True,
        )
        session.add_all([user1, user2, admin])
        await session.flush()

        # 画像与 8 维（为 user1 准备）
        profile = StudentProfile(user_id=user1.id, summary="本科 CS 进阶型学习者")
        session.add(profile)
        await session.flush()
        session.add_all([
            ProfileDimension(
                profile_id=profile.id,
                dimension_type="knowledge_level",
                value="进阶",
                confidence=0.9,
                evidence="测试数据",
            ),
            ProfileDimension(
                profile_id=profile.id,
                dimension_type="learning_preference",
                value="代码实操",
                confidence=0.88,
                evidence="测试数据",
            ),
        ])

        # 学习路径（含 completed + active）
        session.add_all([
            LearningPath(
                user_id=user1.id,
                title="已完成路径",
                description="done path",
                steps=[{"id": "s1", "title": "step 1", "completed": True}],
                progress=100.0,
                status="completed",
                created_at=now - timedelta(days=2),
            ),
            LearningPath(
                user_id=user1.id,
                title="进行中路径",
                description="active path",
                steps=[{"id": "s1", "title": "step 1", "completed": False}],
                progress=0.0,
                status="active",
                created_at=now - timedelta(days=1),
            ),
            LearningPath(
                user_id=user2.id,
                title="他人路径",
                description="other user path",
                steps=[{"id": "s1", "title": "step 1", "completed": False}],
                progress=0.0,
                status="active",
                created_at=now,
            ),
        ])

        # 课程与课时（刻意乱序写入，验证 sort_order 排序）
        course = Course(id="ml-test", title="机器学习测试课", description="desc")
        session.add(course)
        session.add_all([
            CourseLesson(
                id="ml-l2",
                course_id="ml-test",
                title="第二课",
                content="# L2",
                sort_order=2,
            ),
            CourseLesson(
                id="ml-l1",
                course_id="ml-test",
                title="第一课",
                content="# L1",
                sort_order=1,
            ),
        ])

        # 题库
        session.add_all([
            ExamQuestion(
                id="q-easy",
                course_id="ml-test",
                course_name="机器学习测试课",
                dimension="基础概念",
                type="choice",
                difficulty="easy",
                question="什么是监督学习？",
                options=["A", "B", "C", "D"],
                answer=0,
            ),
            ExamQuestion(
                id="q-hard",
                course_id="ml-test",
                course_name="机器学习测试课",
                dimension="模型评估",
                type="shortanswer",
                difficulty="hard",
                question="简述 AUC 意义",
                answer="ROC曲线下面积",
                keywords=["ROC", "面积"],
                sample_answer="ROC曲线下面积",
            ),
            ExamQuestion(
                id="q-other",
                course_id="nlp-test",
                course_name="NLP测试课",
                dimension="注意力机制",
                type="choice",
                difficulty="easy",
                question="Self-Attention 核心是？",
                options=["QKV", "CNN"],
                answer=0,
            ),
        ])

        # 考试记录与学习记录（权限隔离验证：user1 与 user2 各一条）
        session.add_all([
            ExamRecord(
                id="ex-u1-1",
                user_id=user1.id,
                timestamp=now - timedelta(days=1),
                difficulty="medium",
                courses=["ml-test"],
                total_questions=10,
                correct_count=8,
                exam_score=80.0,
                posture_score=85.0,
                composite_score=81.5,
                dimension_scores={"机器学习": {"correct": 8, "total": 10}},
            ),
            ExamRecord(
                id="ex-u2-1",
                user_id=user2.id,
                timestamp=now,
                difficulty="easy",
                courses=["ml-test"],
                total_questions=10,
                correct_count=4,
                exam_score=40.0,
                posture_score=70.0,
                composite_score=49.0,
                dimension_scores={"机器学习": {"correct": 4, "total": 10}},
            ),
        ])
        session.add_all([
            LearningRecord(
                user_id=user1.id,
                action="lesson_view",
                resource_type="lesson",
                duration=900,
                details={
                    "course_id": "ml-test",
                    "lesson_id": "ml-l1",
                    "title": "第一课",
                    "course_name": "机器学习测试课",
                },
                created_at=now,
            ),
            LearningRecord(
                user_id=user1.id,
                action="lesson_view",
                resource_type="lesson",
                duration=600,
                details={
                    "course_id": "ml-test",
                    "lesson_id": "ml-l2",
                    "title": "第二课",
                    "course_name": "机器学习测试课",
                },
                created_at=now - timedelta(days=2),
            ),
        ])
        await session.commit()

    app = FastAPI()
    app.include_router(resources_router, prefix="/api/resources")
    app.include_router(learning_router, prefix="/api/learning")
    app.include_router(chat_router, prefix="/api/chat")

    async def override_get_db():
        async with session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_db] = override_get_db

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            yield client, session_factory, app
    finally:
        await engine.dispose()


async def test_resources_generate_uses_verified_gateway_with_profile_rag_debate_review(monkeypatch):
    """POST /api/resources/generate 必须装载画像、检索知识库并执行辩论与终审，结果写入 extra_data。"""
    from app.api import resources as res_mod
    from app.agents import orchestrator as orch_mod

    orch = res_mod.orchestrator
    fake_kb_hits = [
        {
            "source": "ai_intro",
            "section_title": "梯度下降原理",
            "content": "梯度下降沿着负梯度方向更新参数以最小化损失函数。",
            "score": 0.95,
        }
    ]
    kb_mock = lambda query, top_k=3: fake_kb_hits
    monkeypatch.setattr(orch_mod.kb, "search", kb_mock)

    seen_resource_calls = []

    async def fake_resource_process(payload: dict):
        seen_resource_calls.append(payload)
        return {
            "status": "success",
            "agent": "资源生成师",
            "resource_type": payload["resource_type"],
            "content": "## 梯度下降\n参考 ai_intro / 梯度下降原理",
            "metadata": {"topic": payload["topic"], "difficulty": "easy"},
        }

    fake_challenge = AsyncMock(return_value={
        "summary": "发现 1 处风险",
        "challenges": [{"risk": "medium", "quote": "损失函数必定降到0", "issue": "仅凸函数保证全局最优"}],
    })
    fake_review = AsyncMock(return_value={
        "status": "pass",
        "reasons": [],
        "evidence": ["ai_intro / 梯度下降原理"],
    })

    monkeypatch.setattr(orch.resource_agent, "process", AsyncMock(side_effect=fake_resource_process))
    monkeypatch.setattr(orch.challenge_agent, "process", fake_challenge)
    monkeypatch.setattr(orch.review_agent, "process", fake_review)
    monkeypatch.setattr(
        orch,
        "_pedagogy_check",
        AsyncMock(return_value={"issues": [], "has_citation": True, "summary": "难度匹配"}),
    )

    async with round1_test_client() as (client, session_factory, _):
        token = create_access_token({"sub": "1"})
        resp = await client.post(
            "/api/resources/generate",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "resource_type": "document",
                "topic": "梯度下降",
                "adapt_mode": "degrade",
            },
        )
        assert resp.status_code == 200
        body = resp.json()

        # 确认初稿和答辩均透传了数据库画像、KB 切片与 adapt_mode
        assert len(seen_resource_calls) == 2
        draft_call = seen_resource_calls[0]
        assert draft_call["profile"]["dimensions"]["knowledge_level"] == "进阶"
        assert "梯度下降原理" in draft_call["kb_context"]
        assert draft_call["adapt_mode"] == "degrade"

        # 确认执行了辩论与终审
        fake_challenge.assert_called_once()
        fake_review.assert_called_once()
        assert body["review"]["status"] == "pass"
        assert len(body["debate"]["challenges"]) == 1
        assert len(body["pipeline"]) >= 3

        # 确认 DB extra_data 持久化了 review / debate / pipeline
        async with session_factory() as session:
            row = await session.scalar(
                select(LearningResource).where(LearningResource.id == body["id"])
            )
            assert row is not None
            assert row.extra_data["review"]["status"] == "pass"
            assert len(row.extra_data["debate"]["challenges"]) == 1
            assert len(row.extra_data["pipeline"]) >= 3
            assert row.extra_data["kb_sources"] == ["ai_intro / 梯度下降原理"]


async def test_learning_path_returns_completed_and_supports_status_filter():
    """GET /api/learning/path/{user_id} 默认返回全部状态（含 completed），支持 status 参数筛选与越权拦截。"""
    async with round1_test_client() as (client, _, _):
        t1 = create_access_token({"sub": "1"})
        all_resp = await client.get("/api/learning/path/1", headers={"Authorization": f"Bearer {t1}"})
        assert all_resp.status_code == 200
        statuses = [p["status"] for p in all_resp.json()["paths"]]
        assert "completed" in statuses
        assert "active" in statuses

        done_resp = await client.get(
            "/api/learning/path/1?status=completed",
            headers={"Authorization": f"Bearer {t1}"},
        )
        assert done_resp.status_code == 200
        done_paths = done_resp.json()["paths"]
        assert len(done_paths) == 1
        assert done_paths[0]["status"] == "completed"

        # 越权访问他人路径 → 403
        forbidden = await client.get("/api/learning/path/2", headers={"Authorization": f"Bearer {t1}"})
        assert forbidden.status_code == 403

        # 管理员可查看他人路径
        t_admin = create_access_token({"sub": "3"})
        admin_resp = await client.get("/api/learning/path/2", headers={"Authorization": f"Bearer {t_admin}"})
        assert admin_resp.status_code == 200
        assert admin_resp.json()["paths"][0]["title"] == "他人路径"


async def test_courses_lessons_questions_and_ssot_isolation():
    """验证课程排序、课时详情、题库筛选、考试记录与活跃度汇总的权限隔离与结构。"""
    async with round1_test_client() as (client, _, _):
        t1 = create_access_token({"sub": "1"})

        # 未授权访问受保护接口 → 401
        assert (await client.get("/api/learning/courses")).status_code == 401
        assert (await client.get("/api/learning/exam-records")).status_code == 401
        assert (await client.get("/api/learning/activity-summary")).status_code == 401

        # 课程与课时按 sort_order 排序
        courses_resp = await client.get("/api/learning/courses", headers={"Authorization": f"Bearer {t1}"})
        assert courses_resp.status_code == 200
        courses = courses_resp.json()["courses"]
        assert len(courses) == 1
        assert [l["id"] for l in courses[0]["lessons"]] == ["ml-l1", "ml-l2"]

        lesson_resp = await client.get(
            "/api/learning/courses/ml-test/lessons/ml-l1",
            headers={"Authorization": f"Bearer {t1}"},
        )
        assert lesson_resp.status_code == 200
        assert lesson_resp.json()["lesson"]["title"] == "第一课"
        assert lesson_resp.json()["course"]["id"] == "ml-test"

        # 不存在的课时 → 404
        missing_resp = await client.get(
            "/api/learning/courses/ml-test/lessons/not-exist",
            headers={"Authorization": f"Bearer {t1}"},
        )
        assert missing_resp.status_code == 404

        # 题库筛选（course_ids + difficulty）
        q_resp = await client.get(
            "/api/learning/exam-questions?course_ids=ml-test&difficulty=easy",
            headers={"Authorization": f"Bearer {t1}"},
        )
        assert q_resp.status_code == 200
        qs = q_resp.json()["questions"]
        assert [q["id"] for q in qs] == ["q-easy"]

        # 考试记录严格隔离到当前用户
        ex_resp = await client.get("/api/learning/exam-records", headers={"Authorization": f"Bearer {t1}"})
        assert ex_resp.status_code == 200
        recs = ex_resp.json()["records"]
        assert len(recs) == 1
        assert recs[0]["id"] == "ex-u1-1"
        assert recs[0]["dimension_scores"]["机器学习"]["correct"] == 8

        # 活跃度聚合
        sum_resp = await client.get("/api/learning/activity-summary", headers={"Authorization": f"Bearer {t1}"})
        assert sum_resp.status_code == 200
        s = sum_resp.json()
        assert s["total_time"] == 1500
        assert s["courses_count"] == 2
        assert s["learning_days"] == 3  # now(lesson) + now-1d(exam) + now-2d(lesson)
        assert s["exam_count"] == 1
        assert s["recent_mastery"] == pytest.approx(0.8)
        assert len(s["weekly_activity"]) == 7
        assert len(s["recent_history"]) == 2


async def test_chat_ws_endpoint_no_longer_exists():
    """验证 /api/chat/ws 路由已彻底移除。"""
    async with round1_test_client() as (_, _, app):
        ws_routes = [
            getattr(route, "path", "")
            for route in app.routes
            if getattr(route, "path", "").endswith("/ws")
        ]
        assert ws_routes == []
