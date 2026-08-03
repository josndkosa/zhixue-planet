"""种子数据 - 从JSON文件导入题库和课程"""
import json
import os
from sqlalchemy import select, func
from app.db import async_session
from app.models.exam import ExamQuestion
from app.models.course import Course, CourseLesson

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


async def seed_exam_questions():
    """从JSON导入考试题目（仅在表为空时执行）"""
    async with async_session() as session:
        count = await session.scalar(select(func.count()).select_from(ExamQuestion))
        if count and count > 0:
            return

        json_path = os.path.join(PROJECT_ROOT, "frontend", "src", "data", "exam-questions.json")
        if not os.path.exists(json_path):
            print(f"[WARN] 题库文件不存在: {json_path}")
            return

        with open(json_path, "r", encoding="utf-8") as f:
            questions = json.load(f)

        for q in questions:
            answer = q.get("answer")
            if answer is None:
                answer = q.get("sampleAnswer", "")
            session.add(ExamQuestion(
                id=q["id"],
                course_id=q["courseId"],
                course_name=q["courseName"],
                dimension=q["dimension"],
                type=q["type"],
                difficulty=q["difficulty"],
                question=q["question"],
                options=q.get("options"),
                answer=answer,
                keywords=q.get("keywords"),
                sample_answer=q.get("sampleAnswer"),
            ))

        await session.commit()
        print(f"[OK] 已导入 {len(questions)} 道考试题目")


async def seed_courses():
    """从JSON导入课程和课时（仅在表为空时执行）"""
    async with async_session() as session:
        count = await session.scalar(select(func.count()).select_from(Course))
        if count and count > 0:
            return

        learning_dir = os.path.join(PROJECT_ROOT, "frontend", "src", "data", "learning")
        if not os.path.isdir(learning_dir):
            print(f"[WARN] 课程目录不存在: {learning_dir}")
            return

        course_files = [
            "ai-basics.json", "python-basics.json", "data-structures.json",
            "machine-learning.json", "deep-learning.json", "nlp.json",
            "computer-vision.json", "recommend-search.json",
        ]

        total_lessons = 0
        for filename in course_files:
            filepath = os.path.join(learning_dir, filename)
            if not os.path.exists(filepath):
                continue

            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)

            session.add(Course(
                id=data["id"],
                title=data["title"],
                description=data.get("description", ""),
            ))

            for i, lesson in enumerate(data.get("lessons", [])):
                session.add(CourseLesson(
                    id=lesson["id"],
                    course_id=data["id"],
                    title=lesson["title"],
                    description=lesson.get("description", ""),
                    source=lesson.get("source", ""),
                    url=lesson.get("url", ""),
                    duration=lesson.get("duration", ""),
                    level=lesson.get("level", ""),
                    type=lesson.get("type", ""),
                    content=lesson.get("content", ""),
                    sort_order=i,
                ))
                total_lessons += 1

        await session.commit()
        print(f"[OK] 已导入 {len(course_files)} 门课程, {total_lessons} 个课时")
