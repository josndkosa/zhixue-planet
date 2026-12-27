"""认证API - 登录、注册、找回密码"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.models.user import User
from app.models.profile import StudentProfile, ProfileDimension
from app.core.security import hash_password, verify_password, create_access_token, get_current_user

router = APIRouter()


# ===== Schemas =====

class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=50)
    password: str = Field(..., min_length=1, max_length=128)


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=50)
    password: str = Field(..., min_length=8, max_length=128)
    email: str | None = None
    major: str | None = None
    grade: str | None = None
    education_level: str | None = None  # P0-4：学历背景（专科/本科/研究生）


class ForgotPasswordRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=50)
    new_password: str = Field(..., min_length=8, max_length=128)


class ChangePasswordRequest(BaseModel):
    old_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: int
    username: str
    is_admin: bool = False


# ===== Endpoints =====

@router.post("/login", response_model=TokenResponse)
async def login(req: LoginRequest, db: AsyncSession = Depends(get_db)):
    """用户登录"""
    result = await db.execute(select(User).where(User.username == req.username))
    user = result.scalar_one_or_none()

    if not user or not verify_password(req.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="账号已被禁用")

    token = create_access_token({"sub": str(user.id), "username": user.username})
    return TokenResponse(access_token=token, user_id=user.id, username=user.username, is_admin=user.is_admin)


@router.post("/register", response_model=TokenResponse)
async def register(req: RegisterRequest, db: AsyncSession = Depends(get_db)):
    """用户注册"""
    # 检查用户名是否已存在
    result = await db.execute(select(User).where(User.username == req.username))
    if result.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="用户名已存在")

    # 检查邮箱是否已存在
    if req.email:
        result = await db.execute(select(User).where(User.email == req.email))
        if result.scalar_one_or_none():
            raise HTTPException(status_code=400, detail="邮箱已被注册")

    user = User(
        username=req.username,
        hashed_password=hash_password(req.password),
        email=req.email,
        major=req.major,
        grade=req.grade,
    )
    db.add(user)
    await db.flush()
    await db.refresh(user)

    # P0-4：写入 prior_education 维度（结构化先验）
    if req.education_level:
        profile = StudentProfile(user_id=user.id, summary="")
        db.add(profile)
        await db.flush()
        await db.refresh(profile)
        db.add(ProfileDimension(
            profile_id=profile.id,
            dimension_type="prior_education",
            value=req.education_level,
            confidence=1.0,
            evidence="register_form",
        ))

    token = create_access_token({"sub": str(user.id), "username": user.username})
    return TokenResponse(access_token=token, user_id=user.id, username=user.username)


@router.post("/forgot-password")
async def forgot_password(req: ForgotPasswordRequest, db: AsyncSession = Depends(get_db)):
    """找回密码 - 重置密码"""
    result = await db.execute(select(User).where(User.username == req.username))
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")

    user.hashed_password = hash_password(req.new_password)
    await db.flush()

    return {"message": "密码重置成功", "username": user.username}


@router.post("/change-password")
async def change_password(
    req: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """修改当前登录用户的密码"""
    if not verify_password(req.old_password, current_user.hashed_password):
        raise HTTPException(status_code=400, detail="当前密码错误")

    current_user.hashed_password = hash_password(req.new_password)
    await db.flush()
    return {"ok": True}


@router.get("/me")
async def get_me(current_user: User = Depends(get_current_user)):
    """获取当前登录用户信息"""
    return {
        "user_id": current_user.id,
        "username": current_user.username,
        "email": current_user.email,
        "major": current_user.major,
        "grade": current_user.grade,
        "avatar_url": current_user.avatar_url,
        "is_admin": current_user.is_admin,
    }


PROTECTED_DEMO_USERNAMES = {"admin", "lmc", "zxl", "cyc"}


class DeactivateRequest(BaseModel):
    password: str = Field(..., min_length=1, max_length=128)


@router.delete("/deactivate-me")
async def deactivate_me(
    req: DeactivateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """用户自助注销账号并级联清除全部关联个人数据（保护系统内置演示/管理员账号）。"""
    import os
    from sqlalchemy import delete
    from app.models.chat import ChatMessage, ChatSession
    from app.models.exam import ExamRecord
    from app.models.learning import LearningPath, LearningRecord
    from app.models.resource import LearningResource

    if current_user.username in PROTECTED_DEMO_USERNAMES:
        raise HTTPException(
            status_code=403,
            detail="系统内置演示账号受保护，请注册新账号测试自助注销流程",
        )

    if not verify_password(req.password, current_user.hashed_password):
        raise HTTPException(status_code=400, detail="密码验证失败，无法注销账号")

    uid = current_user.id
    avatar_url = current_user.avatar_url

    # 1. 清除对话消息与会话
    session_ids = (await db.execute(select(ChatSession.id).where(ChatSession.user_id == uid))).scalars().all()
    if session_ids:
        await db.execute(delete(ChatMessage).where(ChatMessage.session_id.in_(session_ids)))
    await db.execute(delete(ChatSession).where(ChatSession.user_id == uid))

    # 2. 清除画像维度与画像
    profile_ids = (await db.execute(select(StudentProfile.id).where(StudentProfile.user_id == uid))).scalars().all()
    if profile_ids:
        await db.execute(delete(ProfileDimension).where(ProfileDimension.profile_id.in_(profile_ids)))
    await db.execute(delete(StudentProfile).where(StudentProfile.user_id == uid))

    # 3. 清除资源、路径、学习记录与考试记录
    await db.execute(delete(LearningResource).where(LearningResource.user_id == uid))
    await db.execute(delete(LearningPath).where(LearningPath.user_id == uid))
    await db.execute(delete(LearningRecord).where(LearningRecord.user_id == uid))
    await db.execute(delete(ExamRecord).where(ExamRecord.user_id == uid))

    # 4. 清除头像文件（best-effort）
    if avatar_url:
        avatar_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "uploads", "avatars")
        fpath = os.path.join(avatar_dir, avatar_url.rsplit("/", 1)[-1])
        try:
            if os.path.isfile(fpath):
                os.remove(fpath)
        except OSError:
            pass

    # 5. 删除用户主体
    await db.execute(delete(User).where(User.id == uid))
    await db.flush()
    return {"ok": True, "deactivated_user_id": uid}
