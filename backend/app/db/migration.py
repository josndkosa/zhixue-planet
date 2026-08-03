"""数据库迁移 - 处理已有数据库的列添加"""
from sqlalchemy import text
from app.db import async_session


async def run_migrations():
    """为已有数据库添加新列和表"""
    async with async_session() as session:
        # 检查 users 表是否有 is_admin 列
        result = await session.execute(text("PRAGMA table_info(users)"))
        columns = {row[1] for row in result.fetchall()}

        if "is_admin" not in columns:
            await session.execute(text("ALTER TABLE users ADD COLUMN is_admin BOOLEAN DEFAULT 0"))
            print("[OK] 已添加 users.is_admin 列")

        if "is_active" not in columns:
            await session.execute(text("ALTER TABLE users ADD COLUMN is_active BOOLEAN DEFAULT 1"))
            print("[OK] 已添加 users.is_active 列")

        if "avatar_url" not in columns:
            await session.execute(text("ALTER TABLE users ADD COLUMN avatar_url VARCHAR(500)"))
            print("[OK] 已添加 users.avatar_url 列")

        # 设置 admin 用户为管理员
        await session.execute(
            text("UPDATE users SET is_admin = 1 WHERE username = 'admin'")
        )

        await session.commit()
