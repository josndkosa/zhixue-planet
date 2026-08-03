"""用户模型"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Boolean
from sqlalchemy.orm import relationship

from app.db import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    hashed_password = Column(String(128), nullable=False)
    email = Column(String(100), unique=True, nullable=True)
    major = Column(String(100), nullable=True)  # 专业
    grade = Column(String(20), nullable=True)    # 年级
    avatar_url = Column(String(500), nullable=True)
    is_admin = Column(Boolean, default=False, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # 关系
    profile = relationship("StudentProfile", back_populates="user", uselist=False)
    resources = relationship("LearningResource", back_populates="user")
    learning_paths = relationship("LearningPath", back_populates="user")
    learning_records = relationship("LearningRecord", back_populates="user")
    chat_sessions = relationship("ChatSession", back_populates="user")
