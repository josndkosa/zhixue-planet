"""P0-4 真实链路 smoke（端到端）

走 TestClient：
1. 注册（带 education_level）
2. 拉取测评题
3. 提交答案（6 题全答对 → knowledge_level=高级）
4. 验证 ProfileDimension 新增 6 个 prior_*

用法：
  cd backend && python scripts/smoke_p0_4.py
"""
import sys
import os
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

from fastapi.testclient import TestClient
from sqlalchemy import select

# main.py 在 backend/ 下，不是 app/ 下
from main import app
from app.db import async_session
from app.models.user import User
from app.models.profile import ProfileDimension, StudentProfile


def main():
    client = TestClient(app)
    # 注册（用 uuid 避免重名）
    import uuid
    suffix = f"p04smoke_{uuid.uuid4().hex[:8]}"
    res = client.post("/api/auth/register", json={
        "username": suffix,
        "password": "abc12345",
        "education_level": "本科 CS",
    })
    assert res.status_code == 200, f"register failed: {res.text}"
    token = res.json()["access_token"]
    user_id = res.json()["user_id"]
    print(f"[OK] 注册 user_id={user_id}")

    # 拉题
    res = client.get(f"/api/profile/{user_id}/entrance-test/questions",
                     headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200, f"questions failed: {res.text}"
    qs = res.json()["static_questions"]
    assert len(qs) == 6
    assert "answer" not in qs[0]  # 前端不应拿到答案
    print(f"[OK] 拉题 6 题，无答案字段")

    # 提交（构造 6 题全对答案）
    correct_answers = []
    # 重新从题库读真答案（避免硬编码）
    import json
    qpath = BACKEND_ROOT / "data" / "entrance_questions.json"
    bank = json.loads(qpath.read_text(encoding="utf-8"))["questions"]
    for q in bank:
        correct_answers.append({"question_id": q["id"], "answer": q["answer"]})

    res = client.post(
        f"/api/profile/{user_id}/entrance-test/submit",
        headers={"Authorization": f"Bearer {token}"},
        json={"static_answers": correct_answers, "dynamic_qa": []},
    )
    assert res.status_code == 200, f"submit failed: {res.text}"
    body = res.json()
    print(f"[OK] 提交：score={body['score']}/{body['total']}, level={body['prior_knowledge']['prior_knowledge_level']}")
    assert body["score"] == 6
    assert body["prior_knowledge"]["prior_knowledge_level"] == "高级"
    assert body["prior_knowledge"]["prior_education"] == "本科 CS"  # 来自 register_form
    assert body["prior_knowledge"]["prior_strength"] == "chapter_1"  # 全对时取首章

    # 验证 DB：应该有 6 个 prior_*
    import asyncio
    async def check_db():
        async with async_session() as db:
            profile_res = await db.execute(
                select(StudentProfile).where(StudentProfile.user_id == user_id)
            )
            profile = profile_res.scalar_one()
            dims_res = await db.execute(
                select(ProfileDimension).where(ProfileDimension.profile_id == profile.id)
            )
            dims = dims_res.scalars().all()
            prior_types = {d.dimension_type for d in dims if d.dimension_type.startswith("prior_")}
            return prior_types
    prior_types = asyncio.run(check_db())
    assert len(prior_types) == 6, f"expected 6 prior_*, got {prior_types}"
    print(f"[OK] DB 写入 6 个 prior_*：{sorted(prior_types)}")

    # 验证 chat 合并时 prior_* 不被覆盖
    from app.services.profile_merge import merge_profile_dimensions
    existing = [
        {"dimension_type": "prior_strength", "value": "Prompt 工程", "confidence": 1.0},
        {"dimension_type": "prior_education", "value": "本科 CS", "confidence": 1.0},
    ]
    new_dims = [
        {"type": "prior_strength", "value": "RAG 系统", "confidence": 0.5},
        {"type": "knowledge_level", "value": "高级", "confidence": 0.9},
    ]
    merged = merge_profile_dimensions(existing, new_dims)
    by_type = {d["dimension_type"]: d for d in merged}
    assert by_type["prior_strength"]["value"] == "Prompt 工程", "prior_* 被覆盖了！"
    assert by_type["knowledge_level"]["value"] == "高级"
    print(f"[OK] chat merge 守住 prior_*：prior_strength=Prompt 工程（不被覆盖）")

    print()
    print(f"PASS 5/5 — P0-4 端到端 smoke 全绿")


if __name__ == "__main__":
    main()
