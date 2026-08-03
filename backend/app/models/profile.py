"""学习画像模型"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, JSON, Float
from sqlalchemy.orm import relationship

from app.db import Base


class StudentProfile(Base):
    """学生学习画像"""
    __tablename__ = "student_profiles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False)
    summary = Column(String(500), nullable=True)  # 画像摘要
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # 关系
    user = relationship("User", back_populates="profile")
    dimensions = relationship("ProfileDimension", back_populates="profile", cascade="all, delete-orphan")


class ProfileDimension(Base):
    """画像维度"""
    __tablename__ = "profile_dimensions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    profile_id = Column(Integer, ForeignKey("student_profiles.id"), nullable=False)
    dimension_type = Column(String(50), nullable=False)  # 维度类型
    value = Column(String(200), nullable=False)           # 维度值
    confidence = Column(Float, default=0.5)               # 置信度
    evidence = Column(String(500), nullable=True)         # 依据
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # 关系
    profile = relationship("StudentProfile", back_populates="dimensions")
