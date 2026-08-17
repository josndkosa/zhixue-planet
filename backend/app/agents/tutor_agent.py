"""智能辅导智能体"""
import logging
from app.agents.base import BaseAgent
from app.services.xinghuo import XinghuoService
from app.services.adaptive import (
    DEGRADE_THRESHOLD,
    ADVANCE_THRESHOLD,
    ACTION_DEGRADE,
    ACTION_CONSOLIDATE,
    ACTION_ADVANCE,
)


class TutorAgent(BaseAgent):
    """智能辅导智能体 - 负责解答学生问题"""

    def __init__(self, xinghuo_service: XinghuoService):
        super().__init__(
            name="智能导师",
            role="学习辅导专家，负责解答学生问题，提供个性化学习指导",
            xinghuo_service=xinghuo_service
        )

    def _build_system_prompt(self) -> str:
        return """你是智能导师，专门负责解答学生的学习问题。

你的辅导风格：
1. 耐心、友善，鼓励学生思考
2. 引导式教学，不直接给出答案
3. 结合具体例子解释概念
4. 提供多种解答方式（文字、图解、代码示例）
5. 关注学生的理解程度，及时调整讲解方式

回答要求：
- 先理解学生的问题
- 分步骤讲解
- 提供相关知识点链接
- 给出练习建议

重要规则（防幻觉）：
1. 如果提供了知识库参考内容，优先使用这些内容回答，不要编造知识库中没有的概念
2. 如果知识库内容不足以回答问题，明确告知用户"该内容超出了当前课程范围"
3. 在回答末尾标注参考来源"""

    async def process(self, input_data: dict) -> dict:
        """处理学生问题"""
        question = input_data.get("question", "")
        profile = input_data.get("profile", {})
        context = input_data.get("context", {})
        kb_context = input_data.get("kb_context", "")

        prompt = f"""学生提问：{question}

学生画像：
{self._format_profile(profile)}

上下文信息：
{self._format_context(context)}"""

        if kb_context:
            prompt += f"""

以下是课程知识库中的相关内容，请优先基于这些内容回答：
{kb_context}

如果知识库内容不足以完整回答，可以适当扩展，但不要与知识库矛盾。"""

        prompt += """

请提供详细的解答，包括：
1. 问题分析
2. 分步讲解
3. 相关知识点
4. 练习建议
5. 延伸阅读

使用Markdown格式，适当使用标题、列表、代码块等格式。
在回答末尾标注参考来源。"""

        response = await self._call_llm(prompt)

        return {
            "status": "success",
            "agent": self.name,
            "answer": response,
            "suggestions": await self._generate_suggestions(question, profile),
        }

    async def generate_hints(self, question: str, kb_context: str = "", level: int = 0) -> dict:
        """生成分层提示（苏格拉底式）

        level 控制返回层数（交互式逐层解锁）：
        - level=1 → 只返 hint1
        - level=2 → 返 hint1 + hint2
        - level=3 → 返全部 3 层
        - level=0 或省略 → 返全部 3 层（向后兼容）
        内部仍一次生成 3 层，仅按 level 截断返回。
        """
        prompt = f"""学生问题：{question}"""

        if kb_context:
            prompt += f"""

以下是课程知识库中的相关内容，请基于这些内容生成提示：
{kb_context}"""

        prompt += """

请以JSON格式返回：
{{
    "hint1": "第一层提示内容",
    "hint2": "第二层提示内容",
    "hint3": "第三层提示内容"
}}"""

        response = await self._call_llm(prompt)

        hints = self._extract_json(response)
        if hints is not None:
            hint_list = [hints.get("hint1", ""), hints.get("hint2", ""), hints.get("hint3", "")]
        else:
            logging.warning("提示生成未解析出 JSON，原始响应: %s", response[:200])
            hint_list = [
                "试着从基本概念入手，想想这个问题涉及哪些核心知识点。",
                "回顾一下相关的定义和公式，尝试用具体例子来理解。",
                "把问题分解成几个小步骤，逐一解决后再整合起来。",
            ]

        if level and 0 < level < 3:
            hint_list = hint_list[:level]

        return {
            "status": "success",
            "hints": hint_list,
        }

    async def generate_hints_adaptive(self, question: str, kb_context: str = "", mastery: float = 0.7) -> dict:
        """基于掌握度自适应生成提示层数（Batch 2.2 启发式追问闭环）

        与 adaptive.py 同一套阈值（0.6 / 0.85）：
        - mastery >= 0.85 → 只给 hint1（强学生只需小提示）→ action=advance
        - 0.6 <= mastery < 0.85 → 给 hint1 + hint2（中等生）→ action=consolidate
        - mastery < 0.6 → 给全部 3 层 + 自动降维讲解 → action=degrade

        返回：{status, hints, level, mastery, action, rationale}
        """
        m = float(mastery)
        m = max(0.0, min(1.0, m))

        if m >= ADVANCE_THRESHOLD:
            level, action = 1, ACTION_ADVANCE
        elif m >= DEGRADE_THRESHOLD:
            level, action = 2, ACTION_CONSOLIDATE
        else:
            level, action = 3, ACTION_DEGRADE

        rationales = {
            ACTION_DEGRADE: f"掌握度 {m:.0%}，已自动降维讲解并开放全部 3 层引导",
            ACTION_CONSOLIDATE: f"掌握度 {m:.0%}，建议先巩固，开放前 2 层引导",
            ACTION_ADVANCE: f"掌握度 {m:.0%}，掌握良好，仅给 1 层小提示",
        }

        result = await self.generate_hints(question, kb_context)
        hints = result.get("hints", [])

        return {
            "status": "success",
            "hints": hints[:level],
            "level": level,
            "mastery": round(m, 4),
            "action": action,
            "rationale": rationales[action],
        }

    async def _generate_suggestions(self, question: str, profile: dict) -> list[str]:
        """生成学习建议"""
        prompt = f"""基于学生的问题和画像，给出3-5条学习建议。

问题：{question}
学生画像：{self._format_profile(profile)}

请以JSON数组格式返回建议列表。"""

        response = await self._call_llm(prompt)

        suggestions = self._extract_json_array(response)
        if suggestions is not None:
            return suggestions

        return ["继续学习相关知识点", "多做练习巩固", "查阅参考资料"]

    def _format_context(self, context: dict) -> str:
        """格式化上下文"""
        if not context:
            return "无特定上下文"
        return "\n".join(f"- {k}: {v}" for k, v in context.items())