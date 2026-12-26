"""智能体基类"""
import json
from abc import ABC, abstractmethod
from typing import Any, Literal, Optional
from app.services.xinghuo import XinghuoService, ConfigError, Message


ModelTier = Literal["main", "fast"]


class BaseAgent(ABC):
    """智能体基类"""

    def __init__(self, name: str, role: str, xinghuo_service: XinghuoService):
        self.name = name
        self.role = role
        self.xinghuo = xinghuo_service

    @abstractmethod
    async def process(self, input_data: dict) -> dict:
        """处理输入数据，返回结果"""
        pass

    def _build_system_prompt(self) -> str:
        """构建系统提示词"""
        return f"""你是{self.name}，角色是{self.role}。
请根据你的角色和专业知识来回答问题和处理任务。"""

    async def _call_llm(
        self,
        user_message: str,
        system_prompt: Optional[str] = None,
        *,
        tier: ModelTier = "main",
        max_tokens: Optional[int] = None,
        temperature: float = 0.7,
    ) -> str:
        """调用大模型（支持 main/fast 分层路由与显式 max_tokens 收紧）。

        LLM 服务未配置时（ConfigError）原样向上抛出，由调用方决定降级策略
        （如 ResourceAgent.process 转为 config_error 状态），
        绝不在这里静默吞掉并返回假模板文案。
        """
        messages = []
        if system_prompt:
            messages.append(Message(role="system", content=system_prompt))
        else:
            messages.append(Message(role="system", content=self._build_system_prompt()))
        messages.append(Message(role="user", content=user_message))

        kwargs: dict[str, Any] = {"temperature": temperature}
        if tier != "main":
            kwargs["tier"] = tier
        if max_tokens is not None:
            kwargs["max_tokens"] = max_tokens

        try:
            return await self.xinghuo.chat_completion(messages, **kwargs)
        except ConfigError:
            raise

    async def _call_llm_stream(
        self,
        user_message: str,
        system_prompt: Optional[str] = None,
        *,
        tier: ModelTier = "main",
        max_tokens: Optional[int] = None,
        temperature: float = 0.7,
    ):
        """流式调用大模型"""
        messages = []
        if system_prompt:
            messages.append(Message(role="system", content=system_prompt))
        else:
            messages.append(Message(role="system", content=self._build_system_prompt()))
        messages.append(Message(role="user", content=user_message))

        kwargs: dict[str, Any] = {"temperature": temperature}
        if tier != "main":
            kwargs["tier"] = tier
        if max_tokens is not None:
            kwargs["max_tokens"] = max_tokens

        async for chunk in self.xinghuo.chat_stream(messages, **kwargs):
            yield chunk

    # ---------- 共享格式化与解析 ----------

    @staticmethod
    def _format_profile(profile: dict) -> str:
        """格式化学生画像为多行文本"""
        if not profile:
            return "暂无学生画像"
        return "\n".join(f"- {k}: {v}" for k, v in profile.items())

    @staticmethod
    def _format_path(path: dict) -> str:
        """格式化学习路径为编号列表"""
        if not path:
            return "暂无学习路径"
        steps = path.get("steps", []) if isinstance(path, dict) else []
        return "\n".join(f"{i+1}. {step.get('title', '')}" for i, step in enumerate(steps))

    @staticmethod
    def _extract_json(response: str) -> Optional[Any]:
        """从 LLM 响应中提取首个 JSON 对象；失败返回 None"""
        if not response:
            return None
        start = response.find("{")
        if start == -1:
            return None

        end = response.rfind("}") + 1
        if end > start:
            try:
                return json.loads(response[start:end])
            except (ValueError, json.JSONDecodeError):
                pass

        # 回退：LLM 可能在 JSON 后面附带含花括号的说明文字，尝试流式解码首个完整对象
        decoder = json.JSONDecoder()
        pos = start
        while pos != -1 and pos < len(response):
            try:
                obj, _ = decoder.raw_decode(response, pos)
                if isinstance(obj, dict):
                    return obj
            except json.JSONDecodeError:
                pass
            pos = response.find("{", pos + 1)

        import logging
        logging.warning("提取 JSON 对象失败，响应片段: %s", response[:200])
        return None

    @staticmethod
    def _extract_json_array(response: str) -> Optional[list]:
        """从 LLM 响应中提取首个 JSON 数组；失败返回 None"""
        if not response:
            return None
        start = response.find("[")
        if start == -1:
            return None
        end = response.rfind("]") + 1
        if end > start:
            try:
                parsed = json.loads(response[start:end])
                if isinstance(parsed, list):
                    return parsed
            except (ValueError, json.JSONDecodeError):
                pass

        decoder = json.JSONDecoder()
        pos = start
        while pos != -1 and pos < len(response):
            try:
                obj, _ = decoder.raw_decode(response, pos)
                if isinstance(obj, list):
                    return obj
            except json.JSONDecodeError:
                pass
            pos = response.find("[", pos + 1)

        import logging
        logging.warning("提取 JSON 数组失败，响应片段: %s", response[:200])
        return None
