"""画像API"""
import os
import uuid
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel
from typing import Optional

from app.db import get_db
from app.models.user import User
from app.models.profile import StudentProfile, ProfileDimension
from app.core.security import get_current_user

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
