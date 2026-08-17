"""资源API"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel
from typing import Optional

from app.db import get_db
from app.models.user import User
from app.models.resource import LearningResource
from app.models.profile import StudentProfile, ProfileDimension
from app.core.security import get_current_user
from app.agents.orchestrator import orchestrator
from app.services.knowledge_base import kb
from app.core.safety import check, BLOCK_MSG

router = APIRouter()


def _fmt_ts(dt) -> str:
    if dt is None:
        return ""
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


class ResourceGenerateRequest(BaseModel):
    resource_type: str
    topic: str
    chapter: Optional[str] = None
    difficulty: Optional[str] = "medium"
    adapt_mode: Optional[str] = None  # P0-5：动态迭代模式 degrade/advance


@router.post("/generate")
async def generate_resource(
    request: ResourceGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """生成学习资源"""
    ok, _ = check(request.topic)
    if not ok:
        raise HTTPException(status_code=400, detail=BLOCK_MSG)

    result = await orchestrator.resource_agent.process({
        "resource_type": request.resource_type,
        "topic": request.topic,
        "chapter": request.chapter or "",
        "difficulty": request.difficulty or "medium",
        "adapt_mode": request.adapt_mode,  # P0-5 透传
    })

    # 配置错误：明确返回 config_error（前端据此渲染友好提示），不保存空资源
    if result.get("status") == "config_error":
        return {
            "status": "config_error",
            "message": result.get("message", "LLM 服务未配置，请联系管理员"),
            "content": "",
        }

    content = result.get("content", "")
    ok_out, _ = check(content)
    if not ok_out:
        raise HTTPException(status_code=400, detail=BLOCK_MSG)

    resource = LearningResource(
        user_id=current_user.id,
        resource_type=request.resource_type,
        title=result.get("title", request.topic),
        content=content,
        extra_data=result.get("metadata"),
        chapter=request.chapter,
        difficulty=request.difficulty,
    )
    db.add(resource)
    await db.flush()
    await db.refresh(resource)

    return {
        "id": resource.id,
        "resource_type": resource.resource_type,
        "title": resource.title,
        "content": resource.content,
        "extra_data": resource.extra_data,
    }


@router.get("/recommend")
async def recommend_resources(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """基于画像推荐学习资源"""
    keywords_parts = []
    result = await db.execute(
        select(StudentProfile).where(StudentProfile.user_id == current_user.id)
    )
    profile = result.scalar_one_or_none()
    if profile:
        dims = await db.execute(
            select(ProfileDimension).where(ProfileDimension.profile_id == profile.id)
        )
        for d in dims.scalars().all():
            if d.value:
                keywords_parts.append(d.value)

    query = " ".join(keywords_parts) if keywords_parts else "人工智能导论"
    matches = kb.search(query, top_k=5)

    return {
        "recommendations": [
            {
                "source": m["source"],
                "section": m["section_title"],
                "preview": m["content"][:200],
                "score": m["score"],
            }
            for m in matches
        ]
    }


@router.get("/{user_id}")
async def get_user_resources(
    user_id: int,
    resource_type: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取用户资源列表"""
    if current_user.id != user_id and not current_user.is_admin:
        raise HTTPException(status_code=403, detail="无权访问")
    query = select(LearningResource).where(LearningResource.user_id == current_user.id)
    if resource_type:
        query = query.where(LearningResource.resource_type == resource_type)
    query = query.order_by(desc(LearningResource.created_at))

    result = await db.execute(query)
    resources = result.scalars().all()
    return {
        "resources": [
            {
                "id": r.id,
                "resource_type": r.resource_type,
                "title": r.title,
                "content": r.content,
                "extra_data": r.extra_data,
                "chapter": r.chapter,
                "difficulty": r.difficulty,
                "created_at": _fmt_ts(r.created_at),
            }
            for r in resources
        ]
    }


@router.get("/detail/{resource_id}")
async def get_resource_detail(
    resource_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取资源详情"""
    # 资源所有者或管理员可查看
    query = select(LearningResource).where(LearningResource.id == resource_id)
    if not current_user.is_admin:
        query = query.where(LearningResource.user_id == current_user.id)
    result = await db.execute(query)
    resource = result.scalar_one_or_none()
    if not resource:
        raise HTTPException(status_code=404, detail="资源不存在")

    return {
        "id": resource.id,
        "resource_type": resource.resource_type,
        "title": resource.title,
        "content": resource.content,
        "extra_data": resource.extra_data,
        "chapter": resource.chapter,
        "difficulty": resource.difficulty,
        "created_at": _fmt_ts(resource.created_at),
    }


@router.delete("/{resource_id}")
async def delete_resource(
    resource_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """删除资源"""
    result = await db.execute(
        select(LearningResource).where(LearningResource.id == resource_id, LearningResource.user_id == current_user.id)
    )
    resource = result.scalar_one_or_none()
    if not resource:
        raise HTTPException(status_code=404, detail="资源不存在")

    await db.delete(resource)
    return {"status": "deleted", "id": resource_id}
