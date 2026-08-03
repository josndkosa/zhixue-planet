"""学习数据汇总 - 为评估智能体提供真实学习行为数据"""
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.learning import LearningRecord
from app.models.exam import ExamRecord


async def collect_learning_data(user_id: int, db: AsyncSession) -> dict:
    """汇总学习记录与测验成绩，返回 {"records": [...], "quiz_results": [...]}"""
    result = await db.execute(
        select(LearningRecord)
        .where(LearningRecord.user_id == user_id)
        .order_by(desc(LearningRecord.created_at))
        .limit(50)
    )
    records = [
        {
            "action": r.action,
            "details": f"{r.resource_type or '未分类'}，时长 {r.duration or 0} 秒",
        }
        for r in result.scalars().all()
    ]

    result = await db.execute(
        select(ExamRecord)
        .where(ExamRecord.user_id == user_id)
        .order_by(desc(ExamRecord.timestamp))
        .limit(20)
    )
    exams = result.scalars().all()

    quiz_results = [
        {
            "topic": f"第{i + 1}次测验（难度{e.difficulty}，{e.total_questions}题）",
            "score": round(e.exam_score),
        }
        for i, e in enumerate(exams)
    ]

    # 按知识维度跨次聚合，暴露真实薄弱点
    dim_totals: dict[str, list[int]] = {}
    for e in exams:
        for dim, sc in (e.dimension_scores or {}).items():
            agg = dim_totals.setdefault(dim, [0, 0])
            agg[0] += sc.get("correct", 0)
            agg[1] += sc.get("total", 0)

    quiz_results += [
        {"topic": f"知识点「{dim}」", "score": round(correct / total * 100)}
        for dim, (correct, total) in dim_totals.items()
        if total > 0
    ]

    return {"records": records, "quiz_results": quiz_results}
