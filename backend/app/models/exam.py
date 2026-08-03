"""考试题目模型"""
from datetime import datetime
from sqlalchemy import Column, String, Text, JSON, DateTime, Integer, Float, ForeignKey

from app.db import Base


class ExamQuestion(Base):
    __tablename__ = "exam_questions"

    id = Column(String(50), primary_key=True)
    course_id = Column(String(50), nullable=False, index=True)
    course_name = Column(String(100), nullable=False)
    dimension = Column(String(100), nullable=False)
    type = Column(String(20), nullable=False)  # choice / truefalse / shortanswer
    difficulty = Column(String(20), nullable=False)  # easy / medium / hard
    question = Column(Text, nullable=False)
    options = Column(JSON, nullable=True)
    answer = Column(JSON, nullable=False)
    keywords = Column(JSON, nullable=True)
    sample_answer = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ExamRecord(Base):
    __tablename__ = "exam_records"

    id = Column(String(50), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False)
    difficulty = Column(String(20), nullable=False)
    courses = Column(JSON, nullable=False)  # list of course IDs
    total_questions = Column(Integer, nullable=False)
    correct_count = Column(Integer, nullable=False)
    exam_score = Column(Float, nullable=False)
    posture_score = Column(Float, nullable=False)
    composite_score = Column(Float, nullable=False)
    dimension_scores = Column(JSON, nullable=False)  # Record<string, {correct, total}>
