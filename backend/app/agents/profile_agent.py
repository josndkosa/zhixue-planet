"""画像构建智能体"""
import logging
from app.agents.base import BaseAgent
from app.services.xinghuo import XinghuoService


class ProfileAgent(BaseAgent):
    """画像构建智能体 - 负责通过对话构建学生学习画像"""

    def __init__(self, xinghuo_service: XinghuoService):
        super().__init__(
            name="画像分析师",
            role="学生学习特征分析专家，负责通过对话提取学生的学习特征，构建个性化学习画像",
            xinghuo_service=xinghuo_service
        )
        self.dimensions = [
            "knowledge_level",
            "cognitive_style",
            "learning_preference",
            "error_patterns",
            "learning_pace",
            "interest_areas",
            "strength_weakness",
            "motivation_type",
        ]

    def _build_system_prompt(self) -> str:
        return """你是画像分析师，专门负责分析学生的学习特征。

你的任务是：
1. 通过自然对话了解学生的学习情况
2. 提取学生的学习特征（至少6个维度）
3. 构建动态学习画像

需要识别的维度：
- knowledge_level (知识基础): 入门/中级/高级
- cognitive_style (认知风格): 视觉型/听觉型/动觉型
- learning_preference (学习偏好): 理论/实践/案例
- error_patterns (易错点): 学生容易犯的错误类型
- learning_pace (学习节奏): 快速/适中/慢速
- interest_areas (兴趣方向): 感兴趣的学习领域
- strength_weakness (优势与薄弱点): 强项和弱项
- motivation_type (动机类型): 内在动机/外在动机/混合动机

分析要求：
- 基于学生的实际回答进行分析
- 给出置信度（0-1）
- 提供分析依据
- 以JSON格式返回结果"""

    async def process(self, input_data: dict) -> dict:
        """处理对话，提取画像特征"""
        conversation = input_data.get("conversation", [])
        current_profile = input_data.get("current_profile", {})

        analysis_prompt = f"""请分析以下对话，提取学生的学习特征。

对话历史：
{self._format_conversation(conversation)}

当前已知画像：
{self._format_profile(current_profile)}

请以JSON格式返回新提取或更新的特征，格式如下：
{{
    "dimensions": [
        {{
            "type": "维度类型",
            "value": "维度值",
            "confidence": 0.8,
            "evidence": "分析依据"
        }}
    ],
    "summary": "学生画像摘要"
}}"""

        response = await self._call_llm(analysis_prompt, tier="fast", max_tokens=800, temperature=0.3)

        result = self._extract_json(response)
        if result is not None:
            return {
                "status": "success",
                "agent": self.name,
                "profile_data": result,
            }

        logging.warning("画像未解析出 JSON，原始响应: %s", response[:200])
        return {
            "status": "partial",
            "agent": self.name,
            "raw_response": response,
        }

    async def generate_initial_questions(self) -> list[str]:
        """生成初始画像构建问题"""
        prompt = """请生成5个用于了解学生学习特征的问题，要求：
1. 自然、友好，像朋友聊天一样
2. 能够了解学生的学习基础、偏好、目标等
3. 问题要具体，避免过于宽泛
4. 以JSON数组格式返回问题列表"""

        response = await self._call_llm(prompt)

        questions = self._extract_json_array(response)
        if questions is not None:
            return questions

        logging.warning("初始问题未解析出 JSON，原始响应: %s", response[:200])
        return [
            "你之前学过人工智能相关的课程吗？",
            "你更喜欢通过什么方式学习？（看书/看视频/动手实践）",
            "你希望在这个课程中学到什么？",
            "你觉得学习中最大的困难是什么？",
            "你每天大概有多少时间用来学习？",
        ]

    def _format_conversation(self, conversation: list) -> str:
        """格式化对话历史"""
        return "\n".join(f"{msg.get('role', 'user')}: {msg.get('content', '')}" for msg in conversation)