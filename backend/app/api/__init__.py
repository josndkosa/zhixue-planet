"""API路由"""
from fastapi import APIRouter

from app.api.auth import router as auth_router
from app.api.chat import router as chat_router
from app.api.arena import router as arena_router
from app.api.profile import router as profile_router
from app.api.resources import router as resources_router
from app.api.learning import router as learning_router
from app.api.admin import router as admin_router
from app.api.admin_kb import router as admin_kb_router
from app.api.admin_eval import router as admin_eval_router
from app.api.health import router as health_router

api_router = APIRouter(prefix="/api")

api_router.include_router(auth_router, prefix="/auth", tags=["认证"])
api_router.include_router(chat_router, prefix="/chat", tags=["对话"])
api_router.include_router(arena_router, prefix="/chat", tags=["双画像对比实验室"])
api_router.include_router(profile_router, prefix="/profile", tags=["画像"])
api_router.include_router(resources_router, prefix="/resources", tags=["资源"])
api_router.include_router(learning_router, prefix="/learning", tags=["学习"])
api_router.include_router(admin_router, prefix="/admin", tags=["管理后台"])
api_router.include_router(admin_kb_router, prefix="/admin/kb", tags=["知识库引擎"])
api_router.include_router(admin_eval_router, prefix="/admin", tags=["评测与消融实证"])
api_router.include_router(health_router, tags=["健康检查与可观测性"])
