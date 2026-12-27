"""学习路径API"""
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from pydantic import BaseModel, Field
from typing import Optional

from app.db import get_db
from app.models.user import User
from app.models.learning import LearningPath, LearningRecord
from app.models.profile import StudentProfile, ProfileDimension
from app.models.course import Course, CourseLesson
from app.models.exam import ExamQuestion, ExamRecord
from app.core.security import get_current_user
from app.core.rate_limit import check_llm_rate_limit, check_sandbox_rate_limit
from app.agents.orchestrator import orchestrator
from app.services.learning_stats import collect_learning_data
from app.core.safety import check, BLOCK_MSG

router = APIRouter()


def _fmt_ts(dt) -> str:
    if dt is None:
        return ""
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


class PathGenerateRequest(BaseModel):
    goal: str
    current_level: Optional[str] = None


class AdaptiveDecideRequest(BaseModel):
    dimension_scores: dict = {}


class PathSaveRequest(BaseModel):
    title: str
    description: Optional[str] = ""
    steps: list = []


class ProgressUpdateRequest(BaseModel):
    path_id: int
    step_id: str
    completed: bool


class LearningRecordCreate(BaseModel):
    """前端学习/考试行为上报"""
    action: str  # 'lesson_view' | 'exam_completed'
    resource_type: Optional[str] = None
    resource_id: Optional[str] = None
    duration: Optional[int] = None
    details: Optional[dict] = None


@router.post("/record")
async def create_learning_record(
    data: LearningRecordCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """上报一条学习/考试行为记录。
    - lesson_view: 进入课程详情页停留结束时上报，duration 为停留秒数
    - exam_completed: 考试完成时上报，duration 为答题用时
    报告会按此表聚合考试次数和学习时长。"""
    rid = None
    if data.resource_id:
        try:
            head = data.resource_id.split("-")[0]
            rid = int(head) if head.isdigit() else None
        except (ValueError, AttributeError):
            rid = None

    record = LearningRecord(
        user_id=current_user.id,
        action=data.action,
        resource_type=data.resource_type,
        resource_id=rid,
        duration=data.duration,
        details=data.details,
    )
    db.add(record)
    await db.commit()
    return {"ok": True, "id": record.id}


@router.get("/path/{user_id}")
async def get_learning_path(
    user_id: int,
    status: Optional[str] = Query(None, description="可选状态筛选：active/completed/paused"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取学习路径（默认返回全部状态，按创建时间倒序）"""
    if current_user.id != user_id and not current_user.is_admin:
        raise HTTPException(status_code=403, detail="无权访问")
    query = select(LearningPath).where(LearningPath.user_id == user_id)
    if status:
        query = query.where(LearningPath.status == status)
    query = query.order_by(desc(LearningPath.created_at))
    result = await db.execute(query)
    paths = result.scalars().all()
    return {
        "paths": [
            {
                "id": p.id,
                "title": p.title,
                "description": p.description,
                "steps": p.steps,
                "progress": p.progress,
                "status": p.status,
                "created_at": _fmt_ts(p.created_at),
            }
            for p in paths
        ]
    }


def _lesson_to_dict(lesson: CourseLesson) -> dict:
    return {
        "id": lesson.id,
        "course_id": lesson.course_id,
        "title": lesson.title,
        "description": lesson.description or "",
        "source": lesson.source or "",
        "url": lesson.url or "",
        "duration": lesson.duration or "",
        "level": lesson.level or "",
        "type": lesson.type or "",
        "content": lesson.content or "",
        "sort_order": lesson.sort_order or 0,
    }


@router.get("/courses")
async def list_student_courses(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """学生端只读课程列表（含课时，按 sort_order 排序）"""
    result = await db.execute(
        select(Course).options(selectinload(Course.lessons)).order_by(Course.id)
    )
    courses = result.scalars().all()
    return {
        "courses": [
            {
                "id": c.id,
                "title": c.title,
                "description": c.description or "",
                "lessons": [
                    _lesson_to_dict(l)
                    for l in sorted(c.lessons, key=lambda x: (x.sort_order or 0, x.id))
                ],
            }
            for c in courses
        ]
    }


@router.get("/courses/{course_id}/lessons/{lesson_id}")
async def get_student_lesson_detail(
    course_id: str,
    lesson_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """学生端只读课时详情"""
    result = await db.execute(
        select(Course)
        .options(selectinload(Course.lessons))
        .where(Course.id == course_id)
    )
    course = result.scalar_one_or_none()
    if not course:
        raise HTTPException(status_code=404, detail="课程不存在")
    sorted_lessons = sorted(course.lessons, key=lambda x: (x.sort_order or 0, x.id))
    target = next((l for l in sorted_lessons if l.id == lesson_id), None)
    if not target:
        raise HTTPException(status_code=404, detail="课时不存在")
    return {
        "course": {
            "id": course.id,
            "title": course.title,
            "description": course.description or "",
            "lessons": [_lesson_to_dict(l) for l in sorted_lessons],
        },
        "lesson": _lesson_to_dict(target),
    }


@router.get("/exam-questions")
async def list_exam_questions(
    course_ids: Optional[str] = Query(None, description="逗号分隔的课程ID列表"),
    difficulty: Optional[str] = Query(None, description="难度筛选：easy/medium/hard"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """学生端只读考试题库（支持按 course_ids 与 difficulty 筛选）"""
    query = select(ExamQuestion)
    if course_ids:
        ids = [cid.strip() for cid in course_ids.split(",") if cid.strip()]
        if ids:
            query = query.where(ExamQuestion.course_id.in_(ids))
    if difficulty:
        query = query.where(ExamQuestion.difficulty == difficulty)
    query = query.order_by(ExamQuestion.course_id, ExamQuestion.id)

    result = await db.execute(query)
    questions = result.scalars().all()
    return {
        "questions": [
            {
                "id": q.id,
                "course_id": q.course_id,
                "courseId": q.course_id,
                "course_name": q.course_name,
                "courseName": q.course_name,
                "dimension": q.dimension,
                "type": q.type,
                "difficulty": q.difficulty,
                "question": q.question,
                "options": q.options,
                "answer": q.answer,
                "keywords": q.keywords,
                "sample_answer": q.sample_answer,
                "sampleAnswer": q.sample_answer,
            }
            for q in questions
        ]
    }


@router.get("/exam-records")
async def get_my_exam_records(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """返回当前用户的考试历史记录及 dimension_scores（数据库单源）"""
    result = await db.execute(
        select(ExamRecord)
        .where(ExamRecord.user_id == current_user.id)
        .order_by(desc(ExamRecord.timestamp))
    )
    records = result.scalars().all()
    return {
        "records": [
            {
                "id": r.id,
                "timestamp": int(r.timestamp.timestamp() * 1000) if r.timestamp else 0,
                "created_at": _fmt_ts(r.timestamp),
                "difficulty": r.difficulty,
                "courses": r.courses or [],
                "total_questions": r.total_questions,
                "correct_count": r.correct_count,
                "exam_score": r.exam_score,
                "posture_score": r.posture_score,
                "composite_score": r.composite_score,
                "dimension_scores": r.dimension_scores or {},
            }
            for r in records
        ]
    }


@router.get("/activity-summary")
async def get_activity_summary(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """聚合当前用户的学习与考试活跃度统计（数据库单源）"""
    rec_res = await db.execute(
        select(LearningRecord)
        .where(LearningRecord.user_id == current_user.id)
        .order_by(desc(LearningRecord.created_at))
    )
    records = rec_res.scalars().all()

    exam_res = await db.execute(
        select(ExamRecord)
        .where(ExamRecord.user_id == current_user.id)
        .order_by(desc(ExamRecord.timestamp))
    )
    exams = exam_res.scalars().all()

    total_time = sum(r.duration or 0 for r in records)
    lesson_keys = set()
    active_days = set()
    lesson_day_counts: dict[str, int] = {}
    recent_history: list[dict] = []
    seen_history_lessons: set[str] = set()

    for r in records:
        if r.created_at:
            day_key = r.created_at.strftime("%Y-%m-%d")
            active_days.add(day_key)
            if r.action == "lesson_view":
                lesson_day_counts[day_key] = lesson_day_counts.get(day_key, 0) + 1
        if r.action == "lesson_view":
            details = r.details if isinstance(r.details, dict) else {}
            lid = str(details.get("lesson_id") or r.resource_id or "")
            if lid:
                lesson_keys.add(lid)
                if lid not in seen_history_lessons and len(recent_history) < 20:
                    seen_history_lessons.add(lid)
                    recent_history.append({
                        "lesson_id": lid,
                        "course_id": str(details.get("course_id") or ""),
                        "title": str(details.get("title") or lid),
                        "course_name": str(details.get("course_name") or ""),
                        "duration": r.duration or 0,
                        "timestamp": int(r.created_at.timestamp() * 1000) if r.created_at else 0,
                    })

    exam_day_counts: dict[str, int] = {}
    for e in exams:
        if e.timestamp:
            day_key = e.timestamp.strftime("%Y-%m-%d")
            active_days.add(day_key)
            exam_day_counts[day_key] = exam_day_counts.get(day_key, 0) + 1

    today = datetime.utcnow().date()
    weekly_activity = []
    for i in range(6, -1, -1):
        d = today - timedelta(days=i)
        day_key = d.strftime("%Y-%m-%d")
        lc = lesson_day_counts.get(day_key, 0)
        ec = exam_day_counts.get(day_key, 0)
        weekly_activity.append({
            "date": day_key,
            "label": f"{d.month}/{d.day}",
            "lesson_count": lc,
            "exam_count": ec,
            "count": lc + ec,
        })

    recent_mastery = None
    if exams and exams[0].total_questions:
        ratio = exams[0].correct_count / exams[0].total_questions
        recent_mastery = max(0.0, min(1.0, round(ratio, 4)))

    return {
        "total_time": total_time,
        "courses_count": len(lesson_keys),
        "learning_days": len(active_days),
        "exam_count": len(exams),
        "recent_mastery": recent_mastery,
        "weekly_activity": weekly_activity,
        "recent_history": recent_history,
    }


@router.post("/path/generate")
async def generate_learning_path(
    request: PathGenerateRequest,
    current_user: User = Depends(get_current_user),
    _rate_limit: None = Depends(check_llm_rate_limit),
    db: AsyncSession = Depends(get_db),
):
    """生成学习路径"""
    ok, _ = check(request.goal)
    if not ok:
        raise HTTPException(status_code=400, detail=BLOCK_MSG)

    # 加载画像
    profile_data = {}
    result = await db.execute(
        select(StudentProfile).where(StudentProfile.user_id == current_user.id)
    )
    profile = result.scalar_one_or_none()
    if profile:
        dims = await db.execute(
            select(ProfileDimension).where(ProfileDimension.profile_id == profile.id)
        )
        profile_data = {"summary": profile.summary, "dimensions": {d.dimension_type: d.value for d in dims.scalars().all()}}

    result = await orchestrator.path_agent.process({
        "profile": profile_data,
        "goal": request.goal,
        "current_progress": {},
    })

    path = LearningPath(
        user_id=current_user.id,
        title=result.get("title", request.goal),
        description=result.get("description", ""),
        steps=result.get("steps", []),
        progress=0.0,
        status="active",
    )
    db.add(path)
    await db.flush()
    await db.refresh(path)

    return {
        "id": path.id,
        "title": path.title,
        "description": path.description,
        "steps": path.steps,
        "progress": path.progress,
        "status": path.status,
    }


@router.post("/path/save")
async def save_learning_path(
    request: PathSaveRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """保存已有学习路径（从对话中保存）"""
    path = LearningPath(
        user_id=current_user.id,
        title=request.title,
        description=request.description,
        steps=request.steps,
        progress=0.0,
        status="active",
    )
    db.add(path)
    await db.flush()
    await db.refresh(path)

    return {
        "id": path.id,
        "title": path.title,
        "description": path.description,
        "steps": path.steps,
        "progress": path.progress,
        "status": path.status,
    }


@router.put("/progress")
async def update_progress(
    request: ProgressUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """更新学习进度"""
    result = await db.execute(
        select(LearningPath).where(LearningPath.id == request.path_id, LearningPath.user_id == current_user.id)
    )
    path = result.scalar_one_or_none()
    if not path:
        raise HTTPException(status_code=404, detail="学习路径不存在")

    import copy
    steps = copy.deepcopy(path.steps or [])

    # 找到目标步骤的索引
    target_idx = None
    for i, step in enumerate(steps):
        if str(step.get("id")) == str(request.step_id):
            target_idx = i
            break

    if target_idx is None:
        raise HTTPException(status_code=400, detail="步骤不存在")

    if request.completed:
        # 勾选：前一步必须已完成（第一步除外）
        if target_idx > 0 and not steps[target_idx - 1].get("completed"):
            raise HTTPException(status_code=400, detail="请先完成上一步")
        steps[target_idx]["completed"] = True
    else:
        # 取消：只能取消最后一步已完成的步骤，且后续步骤自动取消
        steps[target_idx]["completed"] = False
        for i in range(target_idx + 1, len(steps)):
            steps[i]["completed"] = False

    completed_count = sum(1 for s in steps if s.get("completed"))
    path.progress = (completed_count / len(steps) * 100) if steps else 0
    path.steps = steps
    path.status = "completed" if path.progress >= 100 else "active"

    # 修复：不 commit 的话切页面回来 get_path 拿回旧 steps（脏数据被 session close 回滚）
    await db.commit()
    await db.refresh(path)

    return {"path_id": path.id, "progress": path.progress, "status": path.status, "steps": steps}


@router.delete("/path/{path_id}")
async def delete_learning_path(
    path_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """删除学习路径"""
    result = await db.execute(
        select(LearningPath).where(LearningPath.id == path_id, LearningPath.user_id == current_user.id)
    )
    path = result.scalar_one_or_none()
    if not path:
        raise HTTPException(status_code=404, detail="学习路径不存在")

    await db.delete(path)
    return {"ok": True}


@router.post("/report/evaluate")
async def evaluate_learning_effect(
    current_user: User = Depends(get_current_user),
    _rate_limit: None = Depends(check_llm_rate_limit),
    db: AsyncSession = Depends(get_db),
):
    """基于真实学习行为与测验成绩生成学习效果评估"""
    data = await collect_learning_data(current_user.id, db)
    if not data["records"] and not data["quiz_results"]:
        return {
            "status": "empty",
            "message": "暂无学习与测验数据，完成一节课程学习或一次考试后即可生成评估报告。",
        }

    profile_data = {}
    result = await db.execute(
        select(StudentProfile).where(StudentProfile.user_id == current_user.id)
    )
    profile = result.scalar_one_or_none()
    if profile:
        dims = await db.execute(
            select(ProfileDimension).where(ProfileDimension.profile_id == profile.id)
        )
        profile_data = {"summary": profile.summary, "dimensions": {d.dimension_type: d.value for d in dims.scalars().all()}}

    result = await orchestrator.evaluate_agent.process({
        "action": "evaluate",
        "learning_records": data["records"],
        "quiz_results": data["quiz_results"],
        "profile": profile_data,
    })

    return {
        "status": result.get("status", "partial"),
        "evaluation": result.get("evaluation", {}),
        "raw_response": result.get("raw_response"),
        "data_scale": {
            "records": len(data["records"]),
            "quiz": len(data["quiz_results"]),
        },
    }


@router.get("/report/{user_id}")
async def get_learning_report(
    user_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取学习报告"""
    if current_user.id != user_id and not current_user.is_admin:
        raise HTTPException(status_code=403, detail="无权访问")
    uid = current_user.id
    result = await db.execute(
        select(LearningRecord).where(LearningRecord.user_id == uid)
    )
    records = result.scalars().all()

    from app.models.resource import LearningResource
    result = await db.execute(
        select(LearningResource).where(LearningResource.user_id == uid)
    )
    resources = result.scalars().all()

    result = await db.execute(
        select(LearningPath).where(LearningPath.user_id == uid)
    )
    paths = result.scalars().all()
    completed_paths = sum(1 for p in paths if p.status == "completed")

    # 考试次数 = exam_completed 记录数；学习时长 = 所有记录 duration 之和
    exam_count = sum(1 for r in records if r.action == "exam_completed")

    return {
        "user_id": current_user.id,
        "report": {
            "total_records": exam_count,
            "total_resources": len(resources),
            "total_paths": len(paths),
            "completed_paths": completed_paths,
            "total_time": sum(r.duration or 0 for r in records),
        },
    }


@router.post("/adaptive/decide")
async def adaptive_decide(
    req: AdaptiveDecideRequest,
    current_user: User = Depends(get_current_user),
):
    """P0-5 动态迭代决策：根据答题正确率给每个 topic 分配动作"""
    from app.services.adaptive import decide_actions, summarize

    decisions = decide_actions(req.dimension_scores or {})
    orchestrator._trace(
        "adaptive", "decide", f"{len(decisions)} actions",
        summarize(decisions),
    )
    return {
        "decisions": decisions,
        "summary": summarize(decisions),
    }


class SandboxRunRequest(BaseModel):
    code: str = Field(..., max_length=20000)
    timeout: Optional[int] = Field(default=None, ge=1, le=10)


@router.post("/sandbox/run")
async def run_code_in_sandbox(
    req: SandboxRunRequest,
    _current_user: User = Depends(get_current_user),
    _rate_limit: None = Depends(check_sandbox_rate_limit),
):
    """在禁网只读限额 Docker 容器沙箱中安全执行 Python（CPU torch / sklearn / numpy）。

    若 Docker 沙箱未启动，严格返回 status="sandbox_unavailable"，绝不在宿主机裸跑。
    """
    from app.services.code_sandbox import code_sandbox
    return await code_sandbox.run(req.code, timeout=req.timeout)


@router.get("/domains")
async def list_published_domains():
    """学生端只读：返回已发布的知识库领域列表（严禁暴露 draft 或 _ 前缀目录）。"""
    from app.services.knowledge_base import kb
    domains = kb.list_domains(include_draft=False)
    return {
        "items": [
            {
                "domain_id": d["domain_id"],
                "course_name": d["course_name"],
                "description": d["description"],
                "total_chapters": d["total_chapters"],
                "chunk_count": d["chunk_count"],
                "has_vectors": d["has_vectors"],
            }
            for d in domains
        ]
    }
