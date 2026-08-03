"""效果评估智能体"""
import logging
from app.agents.base import BaseAgent
from app.services.xinghuo import XinghuoService


class EvaluateAgent(BaseAgent):
    """效果评估智能体 - 负责评估学习效果"""

    def __init__(self, xinghuo_service: XinghuoService):
        super().__init__(
            name="评估分析师",
            role="学习效果评估专家，负责分析学习数据，评估学习效果，优化学习策略",
            xinghuo_service=xinghuo_service
        )

    def _build_system_prompt(self) -> str:
        return """你是评估分析师，专门负责评估学生的学习效果。

你的任务是：
1. 分析学生的学习行为数据
2. 评估知识掌握程度
3. 生成学习报告
4. 提供优化建议

评估维度：
- 知识掌握度（0-100）
- 学习效率
- 薄弱环节
- 进步趋势
- 学习习惯"""

    async def process(self, input_data: dict) -> dict:
        """处理评估请求"""
        action = input_data.get("action", "evaluate")

        if action == "evaluate":
            return await self._evaluate_performance(input_data)
        elif action == "report":
            return await self._generate_report(input_data)
        elif action == "optimize":
            return await self._optimize_strategy(input_data)
        else:
            return {"status": "error", "message": f"未知操作: {action}"}

    async def _evaluate_performance(self, data: dict) -> dict:
        """评估学习表现"""
        learning_records = data.get("learning_records", [])
        quiz_results = data.get("quiz_results", [])
        profile = data.get("profile", {})

        prompt = f"""请评估学生的学习表现。

学习记录：
{self._format_records(learning_records)}

测验结果：
{self._format_quiz_results(quiz_results)}

学生画像：
{self._format_profile(profile)}

请以JSON格式返回评估结果：
{{
    "overall_score": 85,
    "knowledge_mastery": {{
        "topic1": 90,
        "topic2": 75
    }},
    "strengths": ["优势1", "优势2"],
    "weaknesses": ["薄弱点1", "薄弱点2"],
    "efficiency": "high/medium/low",
    "trend": "improving/stable/declining",
    "recommendations": ["建议1", "建议2"]
}}"""

        response = await self._call_llm(prompt)

        result = self._extract_json(response)
        if result is not None:
            return {
                "status": "success",
                "agent": self.name,
                "evaluation": result,
            }

        logging.warning("评估未解析出 JSON，原始响应: %s", response[:200])
        return {
            "status": "partial",
            "agent": self.name,
            "raw_response": response,
        }

    async def _generate_report(self, data: dict) -> dict:
        """生成学习报告"""
        evaluation = data.get("evaluation", {})
        learning_path = data.get("learning_path", {})

        prompt = f"""请生成一份详细的学习报告。

评估结果：
{self._format_evaluation(evaluation)}

学习路径：
{self._format_path(learning_path)}

请生成包含以下内容的报告（Markdown格式）：
1. 学习概览
2. 知识掌握分析
3. 学习效率评估
4. 优势与不足
5. 改进建议
6. 下一步学习计划"""

        report = await self._call_llm(prompt)

        return {
            "status": "success",
            "agent": self.name,
            "report": report,
        }

    async def _optimize_strategy(self, data: dict) -> dict:
        """优化学习策略"""
        evaluation = data.get("evaluation", {})
        feedback = data.get("feedback", "")

        prompt = f"""请根据评估结果优化学习策略。

当前评估：
{self._format_evaluation(evaluation)}

学生反馈：{feedback}

请提供优化建议，以JSON格式返回：
{{
    "resource_adjustments": {{
        "increase": ["增加的资源类型"],
        "decrease": ["减少的资源类型"]
    }},
    "pace_adjustment": "调整建议",
    "focus_areas": ["重点关注领域"],
    "new_recommendations": ["新建议"]
}}"""

        response = await self._call_llm(prompt)

        result = self._extract_json(response)
        if result is not None:
            return {
                "status": "success",
                "agent": self.name,
                "optimization": result,
            }

        logging.warning("策略优化未解析出 JSON，原始响应: %s", response[:200])
        return {
            "status": "partial",
            "agent": self.name,
            "raw_response": response,
        }

    def _format_records(self, records: list) -> str:
        """格式化学习记录"""
        if not records:
            return "暂无学习记录"
        return "\n".join(f"- {r.get('action', '')}: {r.get('details', '')}" for r in records)

    def _format_quiz_results(self, results: list) -> str:
        """格式化测验结果"""
        if not results:
            return "暂无测验结果"
        return "\n".join(f"- {r.get('topic', '')}: {r.get('score', 0)}分" for r in results)

    def _format_evaluation(self, evaluation: dict) -> str:
        """格式化评估结果"""
        if not evaluation:
            return "暂无评估结果"
        return "\n".join(f"- {k}: {v}" for k, v in evaluation.items())