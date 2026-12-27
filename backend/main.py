"""智学星球 - 多智能体学习系统 主入口"""
import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager
from sqlalchemy import select

from app.api import api_router
from app.db import init_db, async_session
from app.db.migration import run_migrations

from app.db.seed import seed_exam_questions, seed_courses, seed_demo_learners, seed_industrial_iot
from app.config import APP_HOST, APP_PORT, DEBUG
from app.models.user import User
from app.core.security import hash_password


DEFAULT_USERS = [
    {"username": "lmc", "password": "123"},
    {"username": "zxl", "password": "123"},
    {"username": "admin", "password": "123"},
    {"username": "cyc", "password": "123"},
]


async def seed_default_users():
    """创建默认用户（如果不存在）"""
    async with async_session() as session:
        for u in DEFAULT_USERS:
            result = await session.execute(select(User).where(User.username == u["username"]))
            if not result.scalar_one_or_none():
                session.add(User(
                    username=u["username"],
                    hashed_password=hash_password(u["password"]),
                ))
        await session.commit()
    print(f"[OK] 默认用户已就绪: {', '.join(u['username'] for u in DEFAULT_USERS)}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    # 启动时初始化数据库
    await init_db()
    await run_migrations()
    await seed_default_users()
    await seed_exam_questions()
    await seed_courses()
    await seed_industrial_iot()
    await seed_demo_learners()
    print("[OK] 数据库初始化完成")
    yield
    # 关闭时清理资源
    print("[END] 应用关闭")


# 创建FastAPI应用
app = FastAPI(
    title="智学星球 - 多智能体学习系统",
    description="基于大模型的个性化资源生成与学习多智能体系统",
    version="1.0.0",
    lifespan=lifespan
)

# 配置CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],  # 前端地址
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册路由
app.include_router(api_router)

# 头像等上传文件的静态目录
_uploads_dir = os.path.join(os.path.dirname(__file__), "uploads")
os.makedirs(os.path.join(_uploads_dir, "avatars"), exist_ok=True)
app.mount("/uploads", StaticFiles(directory=_uploads_dir), name="uploads")


@app.get("/")
async def root():
    """根路径"""
    return {
        "name": "智学星球",
        "description": "基于大模型的个性化资源生成与学习多智能体系统",
        "version": "1.0.0",
        "status": "running"
    }


@app.get("/health")
async def health_check():
    """健康检查"""
    return {"status": "healthy"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host=APP_HOST,
        port=APP_PORT,
        reload=DEBUG
    )
