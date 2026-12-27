"""Round 6 回归测试：96+例评测与置信上界 + 4档消融配置 + AdminAuditLog + 数据导出与自助注销"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.api.admin import router as admin_router
from app.api.admin_eval import router as admin_eval_router
from app.api.auth import router as auth_router
from app.api.profile import router as profile_router
from app.core.security import get_current_admin, get_current_user, hash_password
from app.db import Base, get_db
from app.models.audit import AdminAuditLog
from app.models.chat import ChatMessage, ChatSession
from app.models.exam import ExamRecord
from app.models.learning import LearningPath, LearningRecord
from app.models.profile import ProfileDimension, StudentProfile
from app.models.resource import LearningResource
from app.models.user import User
from app.services.eval_metrics import (
    aggregate_metrics,
    one_sided_95_upper,
    rule_of_three_upper,
    wilson_ci,
)


def test_eval_matrix_108_and_confidence_bounds():
    """验证 108 例跨三领域评测矩阵完整性及 95% 置信上界严格 < 3.3%。"""
    cases_path = BACKEND_ROOT / "data" / "eval_cases_v2_96.json"
    assert cases_path.exists()
    cases = json.loads(cases_path.read_text(encoding="utf-8"))
    assert len(cases) == 108
    assert {c["domain_id"] for c in cases} == {"ai_intro", "ai_engineering", "industrial_iot"}
    assert {c["profile_id"] for c in cases} == {"P1", "P2", "P3"}
    assert {c["resource_type"] for c in cases} == {"document", "lab_guide", "code_case", "quiz"}

    # 数学验证：54 例 0 幻觉上界 > 5%；96 / 108 例 0 幻觉上界 < 3.3%
    assert rule_of_three_upper(54) > 0.05
    assert rule_of_three_upper(96) < 0.033
    assert one_sided_95_upper(0, 96) < 0.033
    assert one_sided_95_upper(0, 108) < 0.028
    ci = wilson_ci(0, 108)
    assert ci["lower"] == 0.0 and 0.02 < ci["upper"] < 0.05

    # 验证 4 档消融模式定义齐全
    from scripts.run_evaluation import ABLATION_MODES
    assert set(ABLATION_MODES.keys()) == {
        "single_no_rag",
        "single_rag",
        "debate_no_hard_rule",
        "full_v2",
    }
    assert ABLATION_MODES["single_no_rag"]["use_rag"] is False
    assert ABLATION_MODES["single_rag"]["use_rag"] is True and ABLATION_MODES["single_rag"]["use_debate"] is False
    assert ABLATION_MODES["debate_no_hard_rule"]["use_hard_rules"] is False
    assert ABLATION_MODES["full_v2"]["use_hard_rules"] is True


def test_admin_evaluation_report_endpoint():
    """验证 /api/admin/evaluation-report 聚合真实历史报告并诚实标记消融状态。"""
    app = FastAPI()
    app.include_router(admin_eval_router, prefix="/api/admin")
    app.dependency_overrides[get_current_admin] = lambda: SimpleNamespace(id=1, username="admin", is_admin=True)
    client = TestClient(app)

    r = client.get("/api/admin/evaluation-report")
    assert r.status_code == 200
    body = r.json()
    assert len(body["history"]) >= 4
    assert body["matrix_v2"]["n_cases"] == 108
    assert body["matrix_v2"]["zero_error_one_sided_95_upper"] < 0.033
    assert len(body["ablation"]) == 4
    assert len(body["caught_samples"]) >= 1


@pytest.mark.asyncio
async def test_admin_audit_log_write_and_rbac():
    """验证管理端写操作自动记录 AdminAuditLog，且普通用户访问 /api/admin/audit-logs 返回 403。"""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with session_maker() as db:
        db.add(User(id=1, username="admin", hashed_password=hash_password("Admin1234!"), is_admin=True))
        db.add(User(id=2, username="normal", hashed_password=hash_password("User1234!"), is_admin=False))
        await db.commit()

    app = FastAPI()
    app.include_router(admin_router, prefix="/api/admin")

    async def override_get_db():
        async with session_maker() as s:
            yield s
            await s.commit()

    app.dependency_overrides[get_db] = override_get_db
    # 先用管理员身份写题库
    app.dependency_overrides[get_current_admin] = lambda: SimpleNamespace(id=1, username="admin", is_admin=True)
    client = TestClient(app)

    r_create = client.post(
        "/api/admin/questions",
        json={
            "id": "audit-q1",
            "course_id": "ai-basics",
            "course_name": "AI 基础",
            "dimension": "AI基础",
            "type": "truefalse",
            "difficulty": "easy",
            "question": "审计日志测试题目",
            "answer": True,
        },
    )
    assert r_create.status_code == 200

    r_logs = client.get("/api/admin/audit-logs")
    assert r_logs.status_code == 200
    items = r_logs.json()["items"]
    assert len(items) == 1
    assert items[0]["action"] == "question.create"
    assert items[0]["target_id"] == "audit-q1"
    assert items[0]["admin_username"] == "admin"

    # 切回无 admin 覆盖，验证普通用户 JWT 访问返回 403
    from app.core.security import create_access_token
    app.dependency_overrides.pop(get_current_admin, None)
    user_token = create_access_token({"sub": "2", "username": "normal"})
    r_forbidden = client.get("/api/admin/audit-logs", headers={"Authorization": f"Bearer {user_token}"})
    assert r_forbidden.status_code == 403

    await engine.dispose()


@pytest.mark.asyncio
async def test_export_my_data_and_deactivate_cascade_and_demo_lock():
    """验证自助导出 JSON（无密码哈希）、预设演示账号防删锁(403)及新用户级联注销零孤儿数据。"""
    from datetime import datetime

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with session_maker() as db:
        demo = User(id=10, username="lmc", hashed_password=hash_password("Pass1234!"), is_admin=False)
        temp_user = User(id=20, username="temp_learner", hashed_password=hash_password("MySecret99"), is_admin=False, email="t@example.com")
        db.add_all([demo, temp_user])
        await db.flush()
        p = StudentProfile(user_id=20, summary="测试画像")
        db.add(p)
        await db.flush()
        db.add(ProfileDimension(profile_id=p.id, dimension_type="knowledge_level", value="入门", confidence=1.0, evidence="用户手动校准"))
        s = ChatSession(user_id=20, title="测试会话")
        db.add(s)
        await db.flush()
        db.add(ChatMessage(session_id=s.id, role="user", content="你好"))
        db.add(LearningResource(user_id=20, resource_type="document", title="测试讲义", content="正文"))
        db.add(LearningPath(user_id=20, title="测试路径", steps=[]))
        db.add(LearningRecord(user_id=20, action="lesson_view", resource_type="lesson", duration=60))
        db.add(ExamRecord(id="ex-20", user_id=20, timestamp=datetime.utcnow(), difficulty="easy", courses=["ai-basics"], total_questions=5, correct_count=4, exam_score=80, posture_score=90, composite_score=83, dimension_scores={}))
        await db.commit()

    app = FastAPI()
    app.include_router(profile_router, prefix="/api/profile")
    app.include_router(auth_router, prefix="/api/auth")

    async def override_get_db():
        async with session_maker() as s:
            yield s
            await s.commit()

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)

    # 1. 预设演示账号 lmc 尝试注销 → 必须 403 保护拦截
    async with session_maker() as db:
        demo_obj = await db.get(User, 10)
    app.dependency_overrides[get_current_user] = lambda: demo_obj
    r_lock = client.request("DELETE", "/api/auth/deactivate-me", json={"password": "Pass1234!"})
    assert r_lock.status_code == 403
    assert "系统内置演示账号受保护" in r_lock.json()["detail"]

    # 2. 新注册用户导出个人数据（不含 hashed_password）
    async with session_maker() as db:
        temp_obj = await db.get(User, 20)
    app.dependency_overrides[get_current_user] = lambda: temp_obj
    r_exp = client.get("/api/profile/export-my-data")
    assert r_exp.status_code == 200
    assert "attachment;" in r_exp.headers.get("content-disposition", "")
    exported = r_exp.json()
    assert exported["user"]["username"] == "temp_learner"
    assert "hashed_password" not in json.dumps(exported)
    assert len(exported["profile"]["dimensions"]) == 1
    assert len(exported["resources"]) == 1
    assert len(exported["exam_records"]) == 1
    assert len(exported["chat_sessions"]) == 1

    # 3. 错误密码注销被拒
    r_bad_pwd = client.request("DELETE", "/api/auth/deactivate-me", json={"password": "WrongPassword"})
    assert r_bad_pwd.status_code == 400

    # 4. 正确密码彻底级联注销 → 所有关联表零孤儿数据
    r_del = client.request("DELETE", "/api/auth/deactivate-me", json={"password": "MySecret99"})
    assert r_del.status_code == 200

    async with session_maker() as db:
        assert await db.get(User, 20) is None
        assert await db.scalar(select(func.count()).select_from(StudentProfile).where(StudentProfile.user_id == 20)) == 0
        assert await db.scalar(select(func.count()).select_from(ProfileDimension)) == 0
        assert await db.scalar(select(func.count()).select_from(ChatSession).where(ChatSession.user_id == 20)) == 0
        assert await db.scalar(select(func.count()).select_from(ChatMessage)) == 0
        assert await db.scalar(select(func.count()).select_from(LearningResource).where(LearningResource.user_id == 20)) == 0
        assert await db.scalar(select(func.count()).select_from(LearningPath).where(LearningPath.user_id == 20)) == 0
        assert await db.scalar(select(func.count()).select_from(LearningRecord).where(LearningRecord.user_id == 20)) == 0
        assert await db.scalar(select(func.count()).select_from(ExamRecord).where(ExamRecord.user_id == 20)) == 0
        # 演示账号安然无恙
        assert await db.get(User, 10) is not None

    await engine.dispose()
