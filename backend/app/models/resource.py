"""学习资源模型"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, JSON, Text
from sqlalchemy.orm import relationship

from app.db import Base


class LearningResource(Base):
    """学习资源"""
    __tablename__ = "learning_resources"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    resource_type = Column(String(50), nullable=False)  # 资源类型
    title = Column(String(200), nullable=False)          # 标题
    content = Column(Text, nullable=False)                # 内容
    extra_data = Column(JSON, nullable=True)              # 元数据
    chapter = Column(String(100), nullable=True)          # 所属章节
    difficulty = Column(String(20), nullable=True)        # 难度等级
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # 关系
    user = relationship("User", back_populates="resources")
