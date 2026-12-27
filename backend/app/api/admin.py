"""管理后台API"""
import asyncio
from datetime import datetime, timedelta
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, func, or_, and_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db import get_db
from app.models.user import User
from app.models.exam import ExamQuestion, ExamRecord
from app.models.course import Course, CourseLesson
from app.models.resource import LearningResource
from app.models.learning import LearningRecord
from app.models.chat import ChatSession, ChatMessage
from app.models.profile import StudentProfile, ProfileDimension
from app.models.audit import AdminAuditLog
from app.services.audit import log_admin_action
from app.core.security import get_current_admin, hash_password, get_current_user

router = APIRouter()


async def _get_or_404(db: AsyncSession, model, *where):
    result = await db.execute(select(model).where(*where))
    obj = result.scalar_one_or_none()
    if not obj:
        raise HTTPException(status_code=404, detail=f"{model.__name__}不存在")
    return obj


# ===== Schemas =====

class UserUpdate(BaseModel):
    email: str | None = None
    major: str | None = None
    grade: str | None = None


class PasswordReset(BaseModel):
    new_password: str = Field(..., min_length=8, max_length=128)


class QuestionCreate(BaseModel):
    id: str
    course_id: str
    course_name: str
    dimension: str
    type: Literal["choice", "truefalse", "shortanswer"]
    difficulty: Literal["easy", "medium", "hard"]
    question: str
    options: list[str] | None = None
    answer: int | bool | str
    keywords: list[str] | None = None
    sample_answer: str | None = None


class QuestionUpdate(BaseModel):
    course_id: str | None = None
    course_name: str | None = None
    dimension: str | None = None
    type: Literal["choice", "truefalse", "shortanswer"] | None = None
    difficulty: Literal["easy", "medium", "hard"] | None = None
    question: str | None = None
    options: list[str] | None = None
    answer: int | bool | str | None = None
    keywords: list[str] | None = None
    sample_answer: str | None = None


class CourseCreate(BaseModel):
    id: str
    title: str
    description: str | None = ""


class CourseUpdate(BaseModel):
    title: str | None = None
    description: str | None = None


class LessonCreate(BaseModel):
    id: str
    title: str
    description: str | None = ""
    source: str | None = ""
    url: str | None = ""
    duration: str | None = ""
    level: str | None = ""
    type: str | None = ""
    content: str = ""


class LessonUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    source: str | None = None
    url: str | None = None
    duration: str | None = None
    level: str | None = None
    type: str | None = None
    content: str | None = None
    sort_order: int | None = None


# ===== 用户管理 =====

@router.get("/users")
async def list_users(
    search: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    query = select(User)
    if search:
        query = query.where(or_(
            User.username.contains(search),
            User.email.contains(search),
        ))
    query = query.order_by(User.id)

    # 获取总数
    count_query = select(func.count()).select_from(User)
    if search:
        count_query = count_query.where(or_(
            User.username.contains(search),
            User.email.contains(search),
        ))
    total = await db.scalar(count_query)

    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    users = result.scalars().all()

    return {
        "items": [
            {
                "id": u.id, "username": u.username, "email": u.email,
                "major": u.major, "grade": u.grade,
                "is_admin": u.is_admin, "is_active": u.is_active,
                "created_at": u.created_at.isoformat() if u.created_at else None,
            }
            for u in users
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/users/{user_id}")
async def get_user_detail(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    user = await _get_or_404(db, User, User.id == user_id)

    return {
        "id": user.id, "username": user.username, "email": user.email,
        "major": user.major, "grade": user.grade,
        "is_admin": user.is_admin, "is_active": user.is_active,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


@router.put("/users/{user_id}")
async def update_user(
    user_id: int,
    data: UserUpdate,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    user = await _get_or_404(db, User, User.id == user_id)

    if data.email is not None:
        user.email = data.email
    if data.major is not None:
        user.major = data.major
    if data.grade is not None:
        user.grade = data.grade

    await db.flush()
    await log_admin_action(db, _admin, "user.update", "user", user_id, f"更新用户 {user.username} 资料")
    return {"ok": True}


@router.post("/users/{user_id}/reset-password")
async def reset_password(
    user_id: int,
    data: PasswordReset,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    user = await _get_or_404(db, User, User.id == user_id)
    user.hashed_password = hash_password(data.new_password)
    await db.flush()
    await log_admin_action(db, _admin, "user.reset_password", "user", user_id, f"重置用户 {user.username} 密码")
    return {"ok": True}


@router.post("/users/{user_id}/toggle-active")
async def toggle_user_active(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    user = await _get_or_404(db, User, User.id == user_id)
    user.is_active = not user.is_active
    await db.flush()
    await log_admin_action(db, _admin, "user.toggle_active", "user", user_id, f"用户 {user.username} 状态设为 {'启用' if user.is_active else '禁用'}")
    return {"ok": True, "is_active": user.is_active}


# ===== 题库管理 =====

@router.get("/questions")
async def list_questions(
    course_id: str = "",
    type: str = "",
    difficulty: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    query = select(ExamQuestion)
    if course_id:
        query = query.where(ExamQuestion.course_id == course_id)
    if type:
        query = query.where(ExamQuestion.type == type)
    if difficulty:
        query = query.where(ExamQuestion.difficulty == difficulty)
    query = query.order_by(ExamQuestion.id)

    count_query = select(func.count()).select_from(ExamQuestion)
    if course_id:
        count_query = count_query.where(ExamQuestion.course_id == course_id)
    if type:
        count_query = count_query.where(ExamQuestion.type == type)
    if difficulty:
        count_query = count_query.where(ExamQuestion.difficulty == difficulty)
    total = await db.scalar(count_query)

    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    questions = result.scalars().all()

    return {
        "items": [_question_to_dict(q) for q in questions],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("/questions")
async def create_question(
    data: QuestionCreate,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    existing = await db.scalar(select(ExamQuestion).where(ExamQuestion.id == data.id))
    if existing:
        raise HTTPException(status_code=400, detail="题目ID已存在")

    q = ExamQuestion(
        id=data.id, course_id=data.course_id, course_name=data.course_name,
        dimension=data.dimension, type=data.type, difficulty=data.difficulty,
        question=data.question, options=data.options, answer=data.answer,
        keywords=data.keywords, sample_answer=data.sample_answer,
    )
    db.add(q)
    await db.flush()
    await log_admin_action(db, _admin, "question.create", "exam_question", q.id, f"新增题目: {q.question[:40]}")
    return {"ok": True, "id": q.id}


@router.put("/questions/{question_id}")
async def update_question(
    question_id: str,
    data: QuestionUpdate,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    q = await _get_or_404(db, ExamQuestion, ExamQuestion.id == question_id)
    for field, value in data.model_dump(exclude_none=True).items():
        setattr(q, field, value)

    await db.flush()
    await log_admin_action(db, _admin, "question.update", "exam_question", question_id, f"修改题目: {q.question[:40]}")
    return {"ok": True}


@router.delete("/questions/{question_id}")
async def delete_question(
    question_id: str,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    q = await _get_or_404(db, ExamQuestion, ExamQuestion.id == question_id)
    await db.delete(q)
    await db.flush()
    await log_admin_action(db, _admin, "question.delete", "exam_question", question_id, f"删除题目 {question_id}")
    return {"ok": True}


def _question_to_dict(q: ExamQuestion) -> dict:
    return {
        "id": q.id, "course_id": q.course_id, "course_name": q.course_name,
        "dimension": q.dimension, "type": q.type, "difficulty": q.difficulty,
        "question": q.question, "options": q.options, "answer": q.answer,
        "keywords": q.keywords, "sample_answer": q.sample_answer,
    }


# ===== 课程管理 =====

@router.get("/courses")
async def list_courses(
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    result = await db.execute(
        select(Course).options(selectinload(Course.lessons)).order_by(Course.id)
    )
    courses = result.scalars().all()
    return {
        "items": [
            {
                "id": c.id, "title": c.title, "description": c.description,
                "lesson_count": len(c.lessons),
                "lessons": [
                    {
                        "id": l.id, "title": l.title, "description": l.description,
                        "source": l.source, "url": l.url, "duration": l.duration,
                        "level": l.level, "type": l.type, "sort_order": l.sort_order,
                    }
                    for l in sorted(c.lessons, key=lambda x: x.sort_order)
                ],
            }
            for c in courses
        ],
        "total": len(courses),
    }


@router.get("/courses/{course_id}")
async def get_course(
    course_id: str,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    course = await _get_or_404(db, Course, Course.id == course_id)
    await db.refresh(course, ["lessons"])

    return {
        "id": course.id, "title": course.title, "description": course.description,
        "lessons": [
            {
                "id": l.id, "title": l.title, "description": l.description,
                "source": l.source, "url": l.url, "duration": l.duration,
                "level": l.level, "type": l.type, "content": l.content,
                "sort_order": l.sort_order,
            }
            for l in sorted(course.lessons, key=lambda x: x.sort_order)
        ],
    }


@router.post("/courses")
async def create_course(
    data: CourseCreate,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    existing = await db.scalar(select(Course).where(Course.id == data.id))
    if existing:
        raise HTTPException(status_code=400, detail="课程ID已存在")

    db.add(Course(id=data.id, title=data.title, description=data.description))
    await db.flush()
    await log_admin_action(db, _admin, "course.create", "course", data.id, f"新增课程: {data.title}")
    return {"ok": True, "id": data.id}


@router.put("/courses/{course_id}")
async def update_course(
    course_id: str,
    data: CourseUpdate,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    course = await _get_or_404(db, Course, Course.id == course_id)
    if data.title is not None:
        course.title = data.title
    if data.description is not None:
        course.description = data.description

    await db.flush()
    await log_admin_action(db, _admin, "course.update", "course", course_id, f"修改课程: {course.title}")
    return {"ok": True}


@router.delete("/courses/{course_id}")
async def delete_course(
    course_id: str,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    course = await _get_or_404(db, Course, Course.id == course_id)
    await db.delete(course)
    await db.flush()
    await log_admin_action(db, _admin, "course.delete", "course", course_id, f"删除课程: {course.title}")
    return {"ok": True}


@router.post("/courses/{course_id}/lessons")
async def create_lesson(
    course_id: str,
    data: LessonCreate,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    course = await db.scalar(select(Course).where(Course.id == course_id))
    if not course:
        raise HTTPException(status_code=404, detail="课程不存在")

    existing = await db.scalar(select(CourseLesson).where(CourseLesson.id == data.id))
    if existing:
        raise HTTPException(status_code=400, detail="课时ID已存在")

    lesson = CourseLesson(
        id=data.id, course_id=course_id, title=data.title,
        description=data.description, source=data.source, url=data.url,
        duration=data.duration, level=data.level, type=data.type,
        content=data.content,
    )
    db.add(lesson)
    await db.flush()
    await log_admin_action(db, _admin, "lesson.create", "lesson", data.id, f"课程 {course_id} 新增课时: {data.title}")
    return {"ok": True, "id": data.id}


@router.put("/courses/lessons/{lesson_id}")
async def update_lesson(
    lesson_id: str,
    data: LessonUpdate,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    lesson = await _get_or_404(db, CourseLesson, CourseLesson.id == lesson_id)
    for field, value in data.model_dump(exclude_none=True).items():
        setattr(lesson, field, value)

    await db.flush()
    await log_admin_action(db, _admin, "lesson.update", "lesson", lesson_id, f"修改课时: {lesson.title}")
    return {"ok": True}


@router.delete("/courses/lessons/{lesson_id}")
async def delete_lesson(
    lesson_id: str,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    lesson = await _get_or_404(db, CourseLesson, CourseLesson.id == lesson_id)
    await db.delete(lesson)
    await db.flush()
    await log_admin_action(db, _admin, "lesson.delete", "lesson", lesson_id, f"删除课时: {lesson.title}")
    return {"ok": True}


# ===== 数据统计 =====

@router.get("/stats/overview")
async def stats_overview(
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    week_ago = datetime.utcnow() - timedelta(days=7)

    total_users, active_users, new_users_week, total_resources, total_questions, total_courses, total_sessions = await asyncio.gather(
        db.scalar(select(func.count()).select_from(User)),
        db.scalar(select(func.count()).select_from(User).where(User.is_active == True)),
        db.scalar(select(func.count()).select_from(User).where(User.created_at >= week_ago)),
        db.scalar(select(func.count()).select_from(LearningResource)),
        db.scalar(select(func.count()).select_from(ExamQuestion)),
        db.scalar(select(func.count()).select_from(Course)),
        db.scalar(select(func.count()).select_from(ChatSession)),
    )

    return {
        "total_users": total_users or 0,
        "active_users": active_users or 0,
        "new_users_week": new_users_week or 0,
        "total_resources": total_resources or 0,
        "total_questions": total_questions or 0,
        "total_courses": total_courses or 0,
        "total_chat_sessions": total_sessions or 0,
    }


@router.get("/stats/exam")
async def stats_exam(
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    # 题目按课程分布
    result = await db.execute(
        select(ExamQuestion.course_name, func.count())
        .group_by(ExamQuestion.course_name)
    )
    by_course = {row[0]: row[1] for row in result.fetchall()}

    # 题目按难度分布
    result = await db.execute(
        select(ExamQuestion.difficulty, func.count())
        .group_by(ExamQuestion.difficulty)
    )
    by_difficulty = {row[0]: row[1] for row in result.fetchall()}

    # 题目按类型分布
    result = await db.execute(
        select(ExamQuestion.type, func.count())
        .group_by(ExamQuestion.type)
    )
    by_type = {row[0]: row[1] for row in result.fetchall()}

    return {
        "by_course": by_course,
        "by_difficulty": by_difficulty,
        "by_type": by_type,
    }


@router.get("/stats/learning")
async def stats_learning(
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    # 资源按类型分布
    result = await db.execute(
        select(LearningResource.resource_type, func.count())
        .group_by(LearningResource.resource_type)
    )
    resources_by_type = {row[0]: row[1] for row in result.fetchall()}

    # 学习记录按动作分布
    result = await db.execute(
        select(LearningRecord.action, func.count())
        .group_by(LearningRecord.action)
    )
    records_by_action = {row[0]: row[1] for row in result.fetchall()}

    total_records = await db.scalar(select(func.count()).select_from(LearningRecord))

    return {
        "resources_by_type": resources_by_type,
        "records_by_action": records_by_action,
        "total_records": total_records or 0,
    }


@router.get("/stats/trends")
async def stats_trends(
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    """最近30天每日新增用户 + 每日对话数"""
    days = 30
    cutoff = datetime.utcnow() - timedelta(days=days)

    # 每日新增用户
    result = await db.execute(
        select(func.date(User.created_at), func.count())
        .where(User.created_at >= cutoff)
        .group_by(func.date(User.created_at))
    )
    daily_users = {str(row[0]): row[1] for row in result.fetchall()}

    # 每日对话数
    result = await db.execute(
        select(func.date(ChatSession.created_at), func.count())
        .where(ChatSession.created_at >= cutoff)
        .group_by(func.date(ChatSession.created_at))
    )
    daily_sessions = {str(row[0]): row[1] for row in result.fetchall()}

    # 生成完整30天数据
    trend = []
    for i in range(days - 1, -1, -1):
        d = (datetime.utcnow() - timedelta(days=i)).strftime("%Y-%m-%d")
        trend.append({
            "date": d,
            "new_users": daily_users.get(d, 0),
            "chat_sessions": daily_sessions.get(d, 0),
        })

    return {"trend": trend}


@router.get("/stats/exam-detail")
async def stats_exam_detail(
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    """考试按课程统计：平均分、及格率、参考人次"""
    result = await db.execute(select(ExamRecord))
    records = result.scalars().all()

    by_course: dict[str, list[float]] = {}
    for r in records:
        for course in (r.courses or []):
            by_course.setdefault(course, []).append(r.composite_score)

    stats = []
    for course, scores in by_course.items():
        avg = sum(scores) / len(scores)
        pass_rate = sum(1 for s in scores if s >= 60) / len(scores) * 100
        stats.append({
            "course": course,
            "avg_score": round(avg, 1),
            "pass_rate": round(pass_rate, 1),
            "count": len(scores),
        })

    # 总体统计
    all_scores = [r.composite_score for r in records]
    total_avg = round(sum(all_scores) / len(all_scores), 1) if all_scores else 0
    total_pass = round(sum(1 for s in all_scores if s >= 60) / len(all_scores) * 100, 1) if all_scores else 0

    return {
        "by_course": stats,
        "total": {"avg_score": total_avg, "pass_rate": total_pass, "count": len(all_scores)},
    }


# ===== 资源管理 =====

@router.get("/resources")
async def list_resources(
    resource_type: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    query = select(LearningResource)
    if resource_type:
        query = query.where(LearningResource.resource_type == resource_type)
    query = query.order_by(LearningResource.created_at.desc())

    count_query = select(func.count()).select_from(LearningResource)
    if resource_type:
        count_query = count_query.where(LearningResource.resource_type == resource_type)
    total = await db.scalar(count_query)

    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    resources = result.scalars().all()

    items = []
    for r in resources:
        user = await db.scalar(select(User).where(User.id == r.user_id))
        items.append({
            "id": r.id,
            "user_id": r.user_id,
            "username": user.username if user else "未知",
            "resource_type": r.resource_type,
            "title": r.title,
            "difficulty": r.difficulty,
            "created_at": r.created_at.strftime("%Y-%m-%dT%H:%M:%SZ") if r.created_at else None,
        })

    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.delete("/resources/{resource_id}")
async def delete_resource_admin(
    resource_id: int,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    r = await _get_or_404(db, LearningResource, LearningResource.id == resource_id)
    await db.delete(r)
    await db.flush()
    await log_admin_action(db, _admin, "resource.delete", "resource", resource_id, f"删除资源: {r.title}")
    return {"ok": True}


# ===== 考试记录 =====

class ExamRecordCreate(BaseModel):
    id: str
    timestamp: int  # unix ms
    difficulty: str
    courses: list[str]
    total_questions: int
    correct_count: int
    exam_score: float
    posture_score: float
    composite_score: float
    dimension_scores: dict


@router.post("/exam-records")
async def save_exam_record(
    data: ExamRecordCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    record = ExamRecord(
        id=data.id,
        user_id=user.id,
        timestamp=datetime.fromtimestamp(data.timestamp / 1000),
        difficulty=data.difficulty,
        courses=data.courses,
        total_questions=data.total_questions,
        correct_count=data.correct_count,
        exam_score=data.exam_score,
        posture_score=data.posture_score,
        composite_score=data.composite_score,
        dimension_scores=data.dimension_scores,
    )
    db.add(record)
    await db.flush()
    return {"ok": True, "id": record.id}


@router.get("/exam-records/{user_id}")
async def get_user_exam_records(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    result = await db.execute(
        select(ExamRecord)
        .where(ExamRecord.user_id == user_id)
        .order_by(ExamRecord.timestamp.desc())
        .limit(50)
    )
    records = result.scalars().all()
    return {
        "records": [
            {
                "id": r.id,
                "timestamp": int(r.timestamp.timestamp() * 1000),
                "difficulty": r.difficulty,
                "courses": r.courses,
                "total_questions": r.total_questions,
                "correct_count": r.correct_count,
                "exam_score": r.exam_score,
                "posture_score": r.posture_score,
                "composite_score": r.composite_score,
                "dimension_scores": r.dimension_scores,
            }
            for r in records
        ]
    }


# ===== AI 对话管理 =====

@router.get("/chat-sessions")
async def list_chat_sessions(
    user_id: int = 0,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    query = select(ChatSession)
    if user_id:
        query = query.where(ChatSession.user_id == user_id)
    query = query.order_by(ChatSession.updated_at.desc())

    count_query = select(func.count()).select_from(ChatSession)
    if user_id:
        count_query = count_query.where(ChatSession.user_id == user_id)
    total = await db.scalar(count_query)

    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    sessions = result.scalars().all()

    items = []
    for s in sessions:
        # 获取用户名
        user = await db.scalar(select(User).where(User.id == s.user_id))
        # 获取消息数和agent分布
        msg_count = await db.scalar(
            select(func.count()).select_from(ChatMessage).where(ChatMessage.session_id == s.id)
        )
        agent_result = await db.execute(
            select(ChatMessage.agent, func.count())
            .where(ChatMessage.session_id == s.id, ChatMessage.role == "assistant")
            .group_by(ChatMessage.agent)
        )
        agents = {row[0] or "orchestrator": row[1] for row in agent_result.fetchall()}

        items.append({
            "id": s.id,
            "user_id": s.user_id,
            "username": user.username if user else "未知",
            "title": s.title,
            "message_count": msg_count or 0,
            "agents": agents,
            "created_at": s.created_at.strftime("%Y-%m-%dT%H:%M:%SZ") if s.created_at else None,
            "updated_at": s.updated_at.strftime("%Y-%m-%dT%H:%M:%SZ") if s.updated_at else None,
        })

    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/chat-sessions/{session_id}/messages")
async def get_session_messages(
    session_id: int,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    session = await _get_or_404(db, ChatSession, ChatSession.id == session_id)
    user = await db.scalar(select(User).where(User.id == session.user_id))

    result = await db.execute(
        select(ChatMessage)
        .where(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at)
    )
    messages = result.scalars().all()

    return {
        "session": {
            "id": session.id,
            "title": session.title,
            "username": user.username if user else "未知",
        },
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "agent": m.agent,
                "created_at": m.created_at.strftime("%Y-%m-%dT%H:%M:%SZ") if m.created_at else None,
            }
            for m in messages
        ],
    }


# ===== 学习画像管理 =====

@router.get("/profiles")
async def list_profiles(
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    result = await db.execute(
        select(StudentProfile).order_by(StudentProfile.updated_at.desc())
    )
    profiles = result.scalars().all()

    items = []
    for p in profiles:
        user = await db.scalar(select(User).where(User.id == p.user_id))
        dims = await db.execute(
            select(ProfileDimension).where(ProfileDimension.profile_id == p.id)
        )
        dimensions = dims.scalars().all()

        items.append({
            "id": p.id,
            "user_id": p.user_id,
            "username": user.username if user else "未知",
            "major": user.major if user else "",
            "summary": p.summary,
            "dimensions": [
                {"type": d.dimension_type, "value": d.value, "confidence": d.confidence, "evidence": d.evidence}
                for d in dimensions
            ],
            "updated_at": p.updated_at.strftime("%Y-%m-%dT%H:%M:%SZ") if p.updated_at else None,
        })

    return {"items": items, "total": len(items)}


# ===== 管理员操作审计日志（Round 6 P1-3）=====

@router.get("/audit-logs")
async def list_audit_logs(
    action: str = "",
    target_type: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    query = select(AdminAuditLog)
    count_query = select(func.count()).select_from(AdminAuditLog)
    if action:
        query = query.where(AdminAuditLog.action.contains(action))
        count_query = count_query.where(AdminAuditLog.action.contains(action))
    if target_type:
        query = query.where(AdminAuditLog.target_type == target_type)
        count_query = count_query.where(AdminAuditLog.target_type == target_type)

    total = await db.scalar(count_query)
    result = await db.execute(
        query.order_by(AdminAuditLog.created_at.desc(), AdminAuditLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = result.scalars().all()
    return {
        "items": [
            {
                "id": r.id,
                "admin_id": r.admin_id,
                "admin_username": r.admin_username,
                "action": r.action,
                "target_type": r.target_type,
                "target_id": r.target_id,
                "summary": r.summary,
                "created_at": r.created_at.strftime("%Y-%m-%dT%H:%M:%SZ") if r.created_at else None,
            }
            for r in rows
        ],
        "total": total or 0,
        "page": page,
        "page_size": page_size,
    }
