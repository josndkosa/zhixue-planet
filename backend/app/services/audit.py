"""管理员审计日志写入服务"""
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AdminAuditLog
from app.models.user import User


async def log_admin_action(
    db: AsyncSession,
    admin: User,
    action: str,
    target_type: str,
    target_id: str | int,
    summary: str = "",
) -> AdminAuditLog:
    """在当前事务中记录一条管理员写操作审计流水。"""
    entry = AdminAuditLog(
        admin_id=int(getattr(admin, "id", 0) or 0),
        admin_username=str(getattr(admin, "username", "admin") or "admin"),
        action=action,
        target_type=target_type,
        target_id=str(target_id),
        summary=summary[:500],
    )
    db.add(entry)
    await db.flush()
    return entry
