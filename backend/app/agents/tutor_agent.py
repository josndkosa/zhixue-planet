"""智能辅导智能体"""
import logging
from app.agents.base import BaseAgent
from app.services.xinghuo import XinghuoService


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

    async def generate_hints(self, question: str, kb_context: str = "") -> dict:
        """生成分层提示（苏格拉底式）"""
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
            return {
                "status": "success",
                "hints": [hints.get("hint1", ""), hints.get("hint2", ""), hints.get("hint3", "")],
            }

        logging.warning("提示生成未解析出 JSON，原始响应: %s", response[:200])
        return {
            "status": "success",
            "hints": [
                "试着从基本概念入手，想想这个问题涉及哪些核心知识点。",
                "回顾一下相关的定义和公式，尝试用具体例子来理解。",
                "把问题分解成几个小步骤，逐一解决后再整合起来。",
            ],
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