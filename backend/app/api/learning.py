"""学习路径API"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel
from typing import Optional

from app.db import get_db
from app.models.user import User
from app.models.learning import LearningPath, LearningRecord
from app.models.profile import StudentProfile, ProfileDimension
from app.core.security import get_current_user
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
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取学习路径"""
    if current_user.id != user_id and not current_user.is_admin:
        raise HTTPException(status_code=403, detail="无权访问")
    result = await db.execute(
        select(LearningPath)
        .where(LearningPath.user_id == current_user.id, LearningPath.status == "active")
        .order_by(desc(LearningPath.created_at))
    )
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


@router.post("/path/generate")
async def generate_learning_path(
    request: PathGenerateRequest,
    current_user: User = Depends(get_current_user),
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
