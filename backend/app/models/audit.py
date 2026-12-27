"""管理员操作审计日志模型（Round 6 P1-3 合规闭环）"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime

from app.db import Base


class AdminAuditLog(Base):
    __tablename__ = "admin_audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    admin_id = Column(Integer, nullable=False, index=True)
    admin_username = Column(String(100), nullable=False)
    action = Column(String(80), nullable=False, index=True)
    target_type = Column(String(80), nullable=False, index=True)
    target_id = Column(String(120), nullable=False, default="")
    summary = Column(Text, nullable=False, default="")
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
