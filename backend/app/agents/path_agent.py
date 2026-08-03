"""路径规划智能体"""
import logging
from app.agents.base import BaseAgent
from app.services.xinghuo import XinghuoService


class PathAgent(BaseAgent):
    """路径规划智能体 - 负责规划个性化学习路径"""

    def __init__(self, xinghuo_service: XinghuoService):
        super().__init__(
            name="路径规划师",
            role="学习路径规划专家，负责根据学生情况规划最优学习路径",
            xinghuo_service=xinghuo_service
        )

    def _build_system_prompt(self) -> str:
        return """你是路径规划师，专门负责为学生规划个性化的学习路径。

你的任务是：
1. 分析学生的画像和学习目标
2. 设计科学、合理的学习步骤
3. 明确学习顺序和时间安排
4. 推荐合适的学习资源类型

规划要求：
- 符合学生的认知水平
- 循序渐进，由浅入深
- 理论与实践相结合
- 考虑学生的学习节奏偏好"""

    async def process(self, input_data: dict) -> dict:
        """生成学习路径"""
        profile = input_data.get("profile", {})
        goal = input_data.get("goal", "")
        current_progress = input_data.get("current_progress", {})

        prompt = f"""请为学生规划一个个性化学习路径。

学习目标：{goal}

学生画像：
{self._format_profile(profile)}

当前学习进度：
{self._format_progress(current_progress)}

可用资源类型：文档、思维导图、练习题、视频脚本、代码案例

请以JSON格式返回学习路径，格式如下：
{{
    "title": "学习路径标题",
    "description": "路径描述",
    "estimated_time": "预计总时长",
    "steps": [
        {{
            "id": "step_1",
            "title": "步骤标题",
            "description": "步骤描述",
            "resource_types": ["document", "exercises"],
            "estimated_time": "预计时长",
            "prerequisites": [],
            "learning_objectives": ["目标1", "目标2"]
        }}
    ]
}}"""

        response = await self._call_llm(prompt)

        result = self._extract_json(response)
        if result is not None:
            return result

        logging.warning("路径生成未解析出 JSON，原始响应: %s", response[:200])
        return {
            "title": goal,
            "description": "",
            "steps": []
        }

    async def adjust_path(
        self,
        current_path: dict,
        performance: dict,
        feedback: str
    ) -> dict:
        """根据学习表现调整路径"""
        prompt = f"""请根据学生的学习表现调整学习路径。

当前路径：
{self._format_path(current_path)}

学习表现：
{self._format_performance(performance)}

学生反馈：{feedback}

请以JSON格式返回调整后的路径，说明调整原因。"""

        response = await self._call_llm(prompt)

        result = self._extract_json(response)
        if result is not None:
            return result

        logging.warning("路径调整未解析出 JSON，原始响应: %s", response[:200])
        return {"error": "路径调整失败", "raw_response": response}

    def _format_progress(self, progress: dict) -> str:
        """格式化学习进度"""
        if not progress:
            return "尚未开始学习"
        return "\n".join(f"- {k}: {v}" for k, v in progress.items())

    def _format_performance(self, performance: dict) -> str:
        """格式化学习表现"""
        if not performance:
            return "暂无学习表现数据"
        return "\n".join(f"- {k}: {v}" for k, v in performance.items())