"""画像API"""
import os
import uuid
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field
from typing import Optional

from app.db import get_db
from app.models.user import User
from app.models.profile import StudentProfile, ProfileDimension
from app.core.security import get_current_user
from app.services.entrance_test import load_questions, grade_full
from app.services.profile_merge import PRIOR_PREFIX

router = APIRouter()

AVATAR_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "uploads", "avatars")
ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_SIZE = 2 * 1024 * 1024  # 2MB
EXT_MAP = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}


class ProfileUpdateRequest(BaseModel):
    dimension_type: str
    value: str
    confidence: Optional[float] = 0.5
    evidence: Optional[str] = None


class ProfileCalibrateRequest(BaseModel):
    dimensions: dict[str, str] = Field(default_factory=dict)
    summary: Optional[str] = None


ALLOWED_CALIBRATE_DIMENSIONS = {
    "knowledge_level",
    "cognitive_style",
    "learning_preference",
    "error_patterns",
    "learning_pace",
    "interest_areas",
    "strength_weakness",
    "motivation_type",
}


@router.put("/calibrate")
async def calibrate_profile(
    request: ProfileCalibrateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """用户手动校准学习画像维度（记录 evidence='用户手动校准'，立即作用于后续生成）。"""
    uid = current_user.id
    valid_updates = {
        k: str(v).strip()
        for k, v in (request.dimensions or {}).items()
        if k in ALLOWED_CALIBRATE_DIMENSIONS and str(v).strip()
    }
    if not valid_updates and not (request.summary or "").strip():
        raise HTTPException(status_code=400, detail="请至少提供一个有效的画像校准维度")

    result = await db.execute(select(StudentProfile).where(StudentProfile.user_id == uid))
    profile = result.scalar_one_or_none()
    if not profile:
        profile = StudentProfile(user_id=uid, summary=(request.summary or "").strip())
        db.add(profile)
        await db.flush()
        await db.refresh(profile)
    elif (request.summary or "").strip():
        profile.summary = request.summary.strip()

    for dim_type, val in valid_updates.items():
        dim_res = await db.execute(
            select(ProfileDimension).where(
                ProfileDimension.profile_id == profile.id,
                ProfileDimension.dimension_type == dim_type,
            )
        )
        dim = dim_res.scalar_one_or_none()
        if dim:
            dim.value = val
            dim.confidence = 1.0
            dim.evidence = "用户手动校准"
        else:
            db.add(ProfileDimension(
                profile_id=profile.id,
                dimension_type=dim_type,
                value=val,
                confidence=1.0,
                evidence="用户手动校准",
            ))

    await db.flush()
    all_dims_res = await db.execute(
        select(ProfileDimension).where(ProfileDimension.profile_id == profile.id)
    )
    all_dims = [
        {
            "dimension_type": d.dimension_type,
            "value": d.value,
            "confidence": d.confidence,
            "evidence": d.evidence,
        }
        for d in all_dims_res.scalars().all()
    ]
    return {
        "status": "calibrated",
        "user_id": uid,
        "updated_dimensions": list(valid_updates.keys()),
        "summary": profile.summary,
        "dimensions": all_dims,
    }


@router.get("/export-my-data")
async def export_my_data(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """导出当前用户个人学情数据（JSON 下载，严格排除密码哈希等敏感凭证）。"""
    import json
    from datetime import datetime, timezone
    from fastapi.responses import Response
    from app.models.chat import ChatMessage, ChatSession
    from app.models.exam import ExamRecord
    from app.models.learning import LearningPath, LearningRecord
    from app.models.resource import LearningResource

    uid = current_user.id

    profile = await db.scalar(select(StudentProfile).where(StudentProfile.user_id == uid))
    dims = []
    if profile:
        dim_rows = (await db.execute(select(ProfileDimension).where(ProfileDimension.profile_id == profile.id))).scalars().all()
        dims = [
            {
                "dimension_type": d.dimension_type,
                "value": d.value,
                "confidence": d.confidence,
                "evidence": d.evidence,
            }
            for d in dim_rows
        ]

    paths = (await db.execute(select(LearningPath).where(LearningPath.user_id == uid))).scalars().all()
    records = (await db.execute(select(LearningRecord).where(LearningRecord.user_id == uid))).scalars().all()
    resources = (await db.execute(select(LearningResource).where(LearningResource.user_id == uid))).scalars().all()
    exams = (await db.execute(select(ExamRecord).where(ExamRecord.user_id == uid))).scalars().all()
    sessions = (await db.execute(select(ChatSession).where(ChatSession.user_id == uid))).scalars().all()

    exported_sessions = []
    for s in sessions:
        msgs = (
            await db.execute(
                select(ChatMessage).where(ChatMessage.session_id == s.id).order_by(ChatMessage.created_at)
            )
        ).scalars().all()
        exported_sessions.append({
            "id": s.id,
            "title": s.title,
            "created_at": s.created_at.isoformat() if s.created_at else None,
            "messages": [
                {
                    "role": m.role,
                    "agent": m.agent,
                    "content": m.content,
                    "created_at": m.created_at.isoformat() if m.created_at else None,
                }
                for m in msgs
            ],
        })

    payload = {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "schema_version": "1.0",
        "user": {
            "id": current_user.id,
            "username": current_user.username,
            "email": current_user.email,
            "major": current_user.major,
            "grade": current_user.grade,
            "created_at": current_user.created_at.isoformat() if current_user.created_at else None,
        },
        "profile": {
            "summary": profile.summary if profile else "",
            "dimensions": dims,
        },
        "learning_paths": [
            {
                "id": p.id,
                "title": p.title,
                "description": p.description,
                "status": p.status,
                "progress": p.progress,
                "steps": p.steps,
                "created_at": p.created_at.isoformat() if p.created_at else None,
            }
            for p in paths
        ],
        "learning_records": [
            {
                "id": r.id,
                "action": r.action,
                "resource_type": r.resource_type,
                "duration": r.duration,
                "details": r.details,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in records
        ],
        "resources": [
            {
                "id": r.id,
                "resource_type": r.resource_type,
                "title": r.title,
                "content": r.content,
                "chapter": r.chapter,
                "difficulty": r.difficulty,
                "extra_data": r.extra_data,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in resources
        ],
        "exam_records": [
            {
                "id": e.id,
                "difficulty": e.difficulty,
                "courses": e.courses,
                "total_questions": e.total_questions,
                "correct_count": e.correct_count,
                "exam_score": e.exam_score,
                "posture_score": e.posture_score,
                "composite_score": e.composite_score,
                "dimension_scores": e.dimension_scores,
                "timestamp": e.timestamp.isoformat() if e.timestamp else None,
            }
            for e in exams
        ],
        "chat_sessions": exported_sessions,
    }

    raw = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    safe_name = "".join(ch for ch in current_user.username if ch.isalnum() or ch in ("_", "-")) or f"user_{uid}"
    return Response(
        content=raw,
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="zhixue_data_{safe_name}.json"'},
    )


@router.get("/{user_id}")
async def get_profile(
    user_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取学生画像"""
    if current_user.id != user_id and not current_user.is_admin:
        raise HTTPException(status_code=403, detail="无权访问")
    uid = current_user.id
    result = await db.execute(
        select(StudentProfile).where(StudentProfile.user_id == uid)
    )
    profile = result.scalar_one_or_none()

    if not profile:
        return {"user_id": uid, "summary": "尚未构建画像", "dimensions": []}

    dims = await db.execute(
        select(ProfileDimension).where(ProfileDimension.profile_id == profile.id)
    )
    dimensions = [
        {
            "dimension_type": d.dimension_type,
            "value": d.value,
            "confidence": d.confidence,
            "evidence": d.evidence,
        }
        for d in dims.scalars().all()
    ]

    return {"user_id": uid, "summary": profile.summary, "dimensions": dimensions}


@router.put("/{user_id}")
async def update_profile(
    user_id: int,
    request: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """更新画像维度"""
    if current_user.id != user_id and not current_user.is_admin:
        raise HTTPException(status_code=403, detail="无权访问")
    uid = current_user.id
    result = await db.execute(
        select(StudentProfile).where(StudentProfile.user_id == uid)
    )
    profile = result.scalar_one_or_none()
    if not profile:
        profile = StudentProfile(user_id=uid, summary="")
        db.add(profile)
        await db.flush()
        await db.refresh(profile)

    # 更新或创建维度
    result = await db.execute(
        select(ProfileDimension).where(
            ProfileDimension.profile_id == profile.id,
            ProfileDimension.dimension_type == request.dimension_type,
        )
    )
    dim = result.scalar_one_or_none()
    if dim:
        dim.value = request.value
        dim.confidence = request.confidence or dim.confidence
        dim.evidence = request.evidence or dim.evidence
    else:
        dim = ProfileDimension(
            profile_id=profile.id,
            dimension_type=request.dimension_type,
            value=request.value,
            confidence=request.confidence or 0.5,
            evidence=request.evidence,
        )
        db.add(dim)

    return {
        "user_id": current_user.id,
        "dimension_type": dim.dimension_type,
        "value": dim.value,
        "status": "updated",
    }


@router.get("/{user_id}/dimensions")
async def get_profile_dimensions(
    user_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取画像维度详情"""
    if current_user.id != user_id and not current_user.is_admin:
        raise HTTPException(status_code=403, detail="无权访问")
    uid = current_user.id
    result = await db.execute(
        select(StudentProfile).where(StudentProfile.user_id == uid)
    )
    profile = result.scalar_one_or_none()
    if not profile:
        return {"user_id": uid, "dimensions": []}

    dims = await db.execute(
        select(ProfileDimension).where(ProfileDimension.profile_id == profile.id)
    )
    return {
        "user_id": uid,
        "dimensions": [
            {
                "dimension_type": d.dimension_type,
                "value": d.value,
                "confidence": d.confidence,
                "evidence": d.evidence,
            }
            for d in dims.scalars().all()
        ],
    }


def _delete_old_avatar(url: Optional[str]) -> None:
    """删除旧头像文件，失败不抛错（演示数据丢失可接受）"""
    if not url:
        return
    filename = url.rsplit("/", 1)[-1]
    path = os.path.join(AVATAR_DIR, filename)
    try:
        if os.path.isfile(path):
            os.remove(path)
    except OSError:
        pass


@router.post("/avatar")
async def upload_avatar(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """上传用户头像（≤2MB，jpg/png/webp）"""
    content_type = (file.content_type or "").lower()
    if content_type not in ALLOWED_TYPES:
        raise HTTPException(status_code=400, detail="仅支持 JPG / PNG / WebP 格式")

    data = await file.read()
    if len(data) > MAX_SIZE:
        raise HTTPException(status_code=400, detail="图片不能超过 2MB")

    os.makedirs(AVATAR_DIR, exist_ok=True)
    ext = EXT_MAP[content_type]
    filename = f"u{current_user.id}_{uuid.uuid4().hex}.{ext}"
    file_path = os.path.join(AVATAR_DIR, filename)
    with open(file_path, "wb") as f:
        f.write(data)

    # 覆盖前清理旧文件
    _delete_old_avatar(current_user.avatar_url)
    current_user.avatar_url = f"/uploads/avatars/{filename}"
    await db.flush()

    return {"avatar_url": current_user.avatar_url}


@router.delete("/avatar")
async def remove_avatar(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """移除用户头像"""
    _delete_old_avatar(current_user.avatar_url)
    current_user.avatar_url = None
    await db.flush()
    return {"avatar_url": None}


# ---------- P0-4 入学测评 ----------

PRIOR_DIMENSIONS = [
    "prior_education",
    "prior_knowledge_level",
    "prior_strength",
    "prior_weakness",
    "prior_learning_style",
    "prior_major_alignment",
]


class EntranceAnswer(BaseModel):
    question_id: str
    answer: str


class DynamicQA(BaseModel):
    stem: str
    answer: str


class EntranceSubmitRequest(BaseModel):
    static_answers: list[EntranceAnswer] = Field(default_factory=list)
    dynamic_qa: list[DynamicQA] = Field(default_factory=list)


@router.get("/{user_id}/entrance-test/questions")
async def get_entrance_test_questions(
    user_id: int,
    current_user: User = Depends(get_current_user),
):
    """返回 6 题静态（不含答案字段）+ 追问位数 + 维度列表"""
    if current_user.id != user_id and not current_user.is_admin:
        raise HTTPException(status_code=403, detail="无权访问")
    questions = load_questions()
    # 隐藏 answer（不让前端拿到）
    public = [{k: v for k, v in q.items() if k != "answer"} for q in questions]
    return {
        "static_questions": public,
        "dynamic_prompts_count": 2,
        "prior_dimensions": PRIOR_DIMENSIONS,
    }


@router.post("/{user_id}/entrance-test/submit")
async def submit_entrance_test(
    user_id: int,
    request: EntranceSubmitRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """评分 → 维度映射 → 写入 ProfileDimension(prior_*)"""
    if current_user.id != user_id and not current_user.is_admin:
        raise HTTPException(status_code=403, detail="无权访问")
    uid = current_user.id

    questions = load_questions()
    answers = {a.question_id: a.answer for a in request.static_answers}
    # profile 摘要从既有 StudentProfile 取（用户可能已通过对话累积维度）
    profile_result = await db.execute(
        select(StudentProfile).where(StudentProfile.user_id == uid)
    )
    profile_obj = profile_result.scalar_one_or_none()
    dims_result = await db.execute(
        select(ProfileDimension).where(
            ProfileDimension.profile_id == profile_obj.id
        ) if profile_obj else select(ProfileDimension).where(False)
    )
    existing_dims = dims_result.scalars().all() if profile_obj else []
    profile_summary = profile_obj.summary if profile_obj and profile_obj.summary else ""
    profile_for_grade = {
        "summary": profile_summary,
        "dimensions": {d.dimension_type: d.value for d in existing_dims},
    }

    score, total, prior_knowledge = grade_full(questions, answers, profile_for_grade)

    # 获取或创建 profile
    if not profile_obj:
        profile_obj = StudentProfile(user_id=uid, summary="")
        db.add(profile_obj)
        await db.flush()
        await db.refresh(profile_obj)

    # 写 prior_* 维度（强制覆盖，因为这是首次写入）
    for dim_type, value in prior_knowledge.items():
        if not dim_type.startswith(PRIOR_PREFIX):
            continue
        result = await db.execute(
            select(ProfileDimension).where(
                ProfileDimension.profile_id == profile_obj.id,
                ProfileDimension.dimension_type == dim_type,
            )
        )
        dim = result.scalar_one_or_none()
        if dim:
            dim.value = value
            dim.confidence = 1.0
            dim.evidence = "entrance-test + user_form"
        else:
            dim = ProfileDimension(
                profile_id=profile_obj.id,
                dimension_type=dim_type,
                value=value,
                confidence=1.0,
                evidence="entrance-test + user_form",
            )
            db.add(dim)

    await db.flush()
    return {
        "score": score,
        "total": total,
        "prior_knowledge": prior_knowledge,
        "saved_dimensions": list(prior_knowledge.keys()),
    }
