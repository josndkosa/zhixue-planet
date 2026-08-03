"""数据模型"""
from app.models.user import User
from app.models.profile import StudentProfile, ProfileDimension
from app.models.resource import LearningResource
from app.models.learning import LearningPath, LearningRecord
from app.models.chat import ChatSession, ChatMessage
from app.models.exam import ExamQuestion, ExamRecord
from app.models.course import Course, CourseLesson

__all__ = [
    "User",
    "StudentProfile",
    "ProfileDimension",
    "LearningResource",
    "LearningPath",
    "LearningRecord",
    "ChatSession",
    "ChatMessage",
    "ExamQuestion",
    "ExamRecord",
    "Course",
    "CourseLesson",
]
