"""DeepSeek 大模型服务"""
import asyncio
import json
import time
from typing import AsyncGenerator, Optional

import aiohttp
from pydantic import BaseModel

from app.config import (
    DEEPSEEK_API_KEY,
    DEEPSEEK_MODEL,
    DEEPSEEK_API_URL as CONFIG_DEEPSEEK_API_URL,
    LLM_MAIN_MODEL,
    LLM_MAIN_API_KEY,
    LLM_MAIN_BASE_URL,
    LLM_FAST_MODEL,
    LLM_FAST_API_KEY,
    LLM_FAST_BASE_URL,
)
from app.services.observability import observability


class Message(BaseModel):
    """对话消息"""
    role: str  # system, user, assistant
    content: str


class ConfigError(Exception):
    """LLM 服务配置错误（如缺少 API key），禁止静默降级为模板文案"""


# DeepSeek API endpoint (OpenAI 兼容)
DEEPSEEK_API_URL = CONFIG_DEEPSEEK_API_URL


class XinghuoService:
    """DeepSeek 大模型服务（支持 main / fast 双档分层路由）"""

    def __init__(self):
        self.api_key = DEEPSEEK_API_KEY
        self.model = DEEPSEEK_MODEL
        self.api_url = DEEPSEEK_API_URL
        # 仅当环境变量显式配置独立 main/fast 路由时覆盖；否则始终动态回落至 self.api_key / self.model / self.api_url
        self.main_model: str | None = LLM_MAIN_MODEL or None
        self.main_api_key: str | None = LLM_MAIN_API_KEY or None
        self.main_api_url: str | None = LLM_MAIN_BASE_URL or None
        self.fast_model: str | None = LLM_FAST_MODEL or None
        self.fast_api_key: str | None = LLM_FAST_API_KEY or None
        self.fast_api_url: str | None = LLM_FAST_BASE_URL or None
        # 最近一次调用是否走了 fallback 降级（供 agent 层识别"假成功"）
        self._last_was_fallback = False

    def resolve_endpoint(self, tier: str = "main", model_override: str | None = None) -> tuple[str, str, str]:
        """按 tier（main/fast）解析 (api_url, api_key, model)。"""
        if tier == "fast":
            url = self.fast_api_url if self.fast_api_url is not None else (
                self.main_api_url if self.main_api_url is not None else self.api_url
            )
            key = self.fast_api_key if self.fast_api_key is not None else (
                self.main_api_key if self.main_api_key is not None else self.api_key
            )
            model = model_override or (
                self.fast_model if self.fast_model is not None else (
                    self.main_model if self.main_model is not None else self.model
                )
            )
        else:
            url = self.main_api_url if self.main_api_url is not None else self.api_url
            key = self.main_api_key if self.main_api_key is not None else self.api_key
            model = model_override or (self.main_model if self.main_model is not None else self.model)
        return url, key, model

    @staticmethod
    def is_fallback_response(text: str) -> bool:
        """检测 LLM 输出是否为降级模板文案（含"AI服务暂未配置"标志）"""
        return "AI服务暂未配置" in (text or "")

    def _get_headers(self, api_key: str | None = None) -> dict:
        key = api_key if api_key is not None else self.api_key
        return {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {key}",
        }

    def _fallback_response(self, messages: list[Message]) -> str:
        """API不可用时的智能降级回复（仅 401/403 等"已配置但失效"场景）

        调用后置 _last_was_fallback=True，供上层用 is_fallback_response 识别。
        """
        self._last_was_fallback = True
        last_msg = messages[-1].content.lower() if messages else ""
        user_msg = messages[-1].content if messages else ""

        if any(k in last_msg for k in ["学习", "学", "教程", "入门", "基础"]):
            return (
                f"好的！关于「{user_msg}」的学习，我为你整理了一个学习框架：\n\n"
                "## 学习建议\n\n"
                "1. **基础知识** — 先了解核心概念和基本原理\n"
                "2. **动手实践** — 通过小项目巩固所学\n"
                "3. **深入理解** — 学习底层原理和最佳实践\n"
                "4. **持续练习** — 通过练习题检验掌握程度\n\n"
                "你目前的基础如何？我可以根据你的水平调整学习计划。\n\n"
                "---\n"
                "*提示：AI服务暂未配置，请在 .env 中设置 DEEPSEEK_API_KEY。*"
            )

        if any(k in last_msg for k in ["练习", "题目", "测试", "考试"]):
            return (
                f"好的，针对「{user_msg}」，我准备了一些练习：\n\n"
                "## 练习题\n\n"
                "**1. 基础题** — 请简述该主题的核心概念。\n\n"
                "**2. 应用题** — 请举一个实际应用场景的例子。\n\n"
                "**3. 思考题** — 该领域目前面临的主要挑战是什么？\n\n"
                "试着回答一下，我可以帮你检查和补充。\n\n"
                "---\n"
                "*提示：AI服务暂未配置，请在 .env 中设置 DEEPSEEK_API_KEY。*"
            )

        if any(k in last_msg for k in ["资源", "文档", "资料", "推荐"]):
            return (
                f"关于「{user_msg}」的学习资源，我推荐以下方向：\n\n"
                "## 推荐资源\n\n"
                "入门书籍 — 搜索该主题的经典教材\n"
                "视频课程 — B站/Coursera 上的优质课程\n"
                "实践平台 — 动手做项目是最好的学习方式\n"
                "笔记整理 — 用思维导图梳理知识结构\n\n"
                "需要我帮你生成详细的学习文档或思维导图吗？\n\n"
                "---\n"
                "*提示：AI服务暂未配置，请在 .env 中设置 DEEPSEEK_API_KEY。*"
            )

        if any(k in last_msg for k in ["路径", "计划", "规划", "安排"]):
            return (
                f"关于「{user_msg}」的学习路径规划：\n\n"
                "## 建议的学习路径\n\n"
                "**阶段一：基础入门**（1-2周）\n"
                "- 了解基本概念和术语\n"
                "- 完成入门教程\n\n"
                "**阶段二：深入学习**（2-4周）\n"
                "- 学习核心原理\n"
                "- 完成小项目实践\n\n"
                "**阶段三：综合应用**（2-4周）\n"
                "- 完成综合项目\n"
                "- 总结和复盘\n\n"
                "你想从哪个阶段开始？\n\n"
                "---\n"
                "*提示：AI服务暂未配置，请在 .env 中设置 DEEPSEEK_API_KEY。*"
            )

        return (
            f"你好！关于「{user_msg}」的问题：\n\n"
            "我理解你的问题，但AI服务暂未配置，暂时无法提供深度的个性化回答。\n\n"
            "你可以尝试：\n"
            "1. 告诉我你想学什么，我会提供学习框架\n"
            "2. 请求生成练习题来检验学习效果\n"
            "3. 请求推荐学习资源\n\n"
            "---\n"
            "*提示：请在 .env 中设置 DEEPSEEK_API_KEY 以启用完整AI功能。*"
        )

    async def chat_completion(
        self,
        messages: list[Message],
        model: str = None,
        temperature: float = 0.7,
        max_tokens: int = 4096,
        tier: str = "main",
    ) -> str:
        """普通对话（非流式，支持 main/fast 分层路由）"""
        api_url, api_key, resolved_model = self.resolve_endpoint(tier=tier, model_override=model)

        # 缺 key（或仅含空白）直接抛 ConfigError，不静默降级为模板文案（防"假成功"）
        if not api_key or not api_key.strip():
            raise ConfigError("LLM API key not configured")

        headers = self._get_headers(api_key)

        data = {
            "model": resolved_model,
            "messages": [msg.model_dump() for msg in messages],
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }

        timeout = aiohttp.ClientTimeout(total=90, sock_connect=15, sock_read=90)
        t0 = time.perf_counter()
        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(api_url, headers=headers, json=data) as response:
                    if response.status == 200:
                        result = await response.json()
                        # 正常返回前重置 fallback 标志
                        self._last_was_fallback = False
                        usage = result.get("usage") or {}
                        observability.record_llm_call(
                            tier=tier,
                            model=resolved_model,
                            duration_ms=(time.perf_counter() - t0) * 1000,
                            prompt_tokens=usage.get("prompt_tokens", 0),
                            completion_tokens=usage.get("completion_tokens", 0),
                            total_tokens=usage.get("total_tokens", 0),
                            status="ok",
                        )
                        return result.get("choices", [{}])[0].get("message", {}).get("content", "")
                    else:
                        error = await response.text()
                        raise Exception(f"DeepSeek API调用失败: {response.status} - {error}")
        except asyncio.TimeoutError as e:
            observability.record_llm_call(
                tier=tier,
                model=resolved_model,
                duration_ms=(time.perf_counter() - t0) * 1000,
                status="timeout",
                error="timeout",
            )
            raise TimeoutError("DeepSeek API 响应超时，请稍后重试") from e
        except Exception as e:
            err_str = str(e)
            if any(k in err_str for k in ["401", "403", "invalid_api_key", "authentication"]):
                observability.record_llm_call(
                    tier=tier,
                    model=resolved_model,
                    duration_ms=(time.perf_counter() - t0) * 1000,
                    status="fallback",
                    error=err_str,
                    was_fallback=True,
                )
                # 已配置但 key 失效：向后兼容降级，且标记 fallback 供上层识别
                return self._fallback_response(messages)
            observability.record_llm_call(
                tier=tier,
                model=resolved_model,
                duration_ms=(time.perf_counter() - t0) * 1000,
                status="error",
                error=err_str,
            )
            raise

    async def chat_stream(
        self,
        messages: list[Message],
        model: str = None,
        temperature: float = 0.7,
        max_tokens: int = 4096,
        tier: str = "main",
    ) -> AsyncGenerator[str, None]:
        """流式对话（支持 main/fast 分层路由）"""
        api_url, api_key, resolved_model = self.resolve_endpoint(tier=tier, model_override=model)

        # 缺 key 直接抛 ConfigError（config_error 统一走非流式路径）
        if not api_key or not api_key.strip():
            raise ConfigError("LLM API key not configured")

        headers = self._get_headers(api_key)

        data = {
            "model": resolved_model,
            "messages": [msg.model_dump() for msg in messages],
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
            "stream_options": {"include_usage": True},
        }

        timeout = aiohttp.ClientTimeout(total=90, sock_connect=15, sock_read=90)
        t0 = time.perf_counter()
        stream_usage: dict = {}
        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(api_url, headers=headers, json=data) as response:
                    if response.status == 200:
                        async for line in response.content:
                            line = line.decode('utf-8').strip()
                            if line.startswith("data:"):
                                data_str = line[5:].strip()
                                if data_str == "[DONE]":
                                    break
                                try:
                                    chunk_data = json.loads(data_str)
                                    if chunk_data.get("usage"):
                                        stream_usage = chunk_data["usage"]
                                    choices = chunk_data.get("choices") or []
                                    if choices:
                                        content = choices[0].get("delta", {}).get("content", "")
                                        if content:
                                            yield content
                                except json.JSONDecodeError:
                                    continue
                        observability.record_llm_call(
                            tier=tier,
                            model=resolved_model,
                            duration_ms=(time.perf_counter() - t0) * 1000,
                            prompt_tokens=stream_usage.get("prompt_tokens", 0),
                            completion_tokens=stream_usage.get("completion_tokens", 0),
                            total_tokens=stream_usage.get("total_tokens", 0),
                            status="ok",
                        )
                    else:
                        error = await response.text()
                        raise Exception(f"DeepSeek API调用失败: {response.status} - {error}")
        except asyncio.TimeoutError as e:
            observability.record_llm_call(
                tier=tier,
                model=resolved_model,
                duration_ms=(time.perf_counter() - t0) * 1000,
                status="timeout",
                error="timeout",
            )
            raise TimeoutError("DeepSeek API 流式响应超时，请稍后重试") from e
        except Exception as e:
            err_str = str(e)
            if any(k in err_str for k in ["401", "403", "invalid_api_key", "authentication"]):
                observability.record_llm_call(
                    tier=tier,
                    model=resolved_model,
                    duration_ms=(time.perf_counter() - t0) * 1000,
                    status="fallback",
                    error=err_str,
                    was_fallback=True,
                )
                yield self._fallback_response(messages)
            else:
                observability.record_llm_call(
                    tier=tier,
                    model=resolved_model,
                    duration_ms=(time.perf_counter() - t0) * 1000,
                    status="error",
                    error=err_str,
                )
                raise

    async def extract_profile(
        self,
        conversation: list[Message]
    ) -> dict:
        """从对话中提取学生画像"""
        system_prompt = """你是一个学生画像分析专家。请从对话中提取学生的以下特征：

1. knowledge_level (知识基础): 入门/中级/高级
2. cognitive_style (认知风格): 视觉型/听觉型/动觉型
3. learning_preference (学习偏好): 理论/实践/案例
4. error_patterns (易错点): 描述学生容易犯的错误类型
5. learning_pace (学习节奏): 快速/适中/慢速
6. interest_areas (兴趣方向): 学生感兴趣的学习领域
7. strength_weakness (优势与薄弱点): 学生的强项和弱项
8. motivation_type (动机类型): 内在动机/外在动机/混合动机

请以JSON格式返回分析结果，只包含已识别的特征。"""

        messages = [
            Message(role="system", content=system_prompt),
            *conversation,
            Message(role="user", content="请根据以上对话分析我的学习特征，以JSON格式返回。")
        ]

        response = await self.chat_completion(messages, temperature=0.3)

        try:
            json_start = response.find("{")
            json_end = response.rfind("}") + 1
            if json_start != -1 and json_end != -1:
                json_str = response[json_start:json_end]
                return json.loads(json_str)
        except json.JSONDecodeError:
            pass

        return {"error": "无法解析画像", "raw_response": response}

    async def generate_resource(
        self,
        prompt: str,
        resource_type: str,
        context: Optional[dict] = None
    ) -> str:
        """生成学习资源"""
        type_prompts = {
            "document": "请生成一份详细的学习文档，包含知识点讲解、示例和总结。使用Markdown格式。",
            "mind_map": "请生成一个思维导图，使用Mermaid格式。包含主题、子主题和关键概念。",
            "exercises": "请生成练习题目，包含选择题、填空题和简答题，附带答案和解析。",
            "reading_material": "请生成拓展阅读材料，包含延伸知识点和参考文献。",
            "video_script": "请生成教学视频脚本，包含分镜说明和讲解内容。",
            "code_case": "请生成代码实操案例，包含完整代码、注释和运行说明。使用Python。"
        }

        system_prompt = type_prompts.get(resource_type, "请生成学习资源。")

        if context:
            system_prompt += f"\n\n上下文信息：{json.dumps(context, ensure_ascii=False)}"

        messages = [
            Message(role="system", content=system_prompt),
            Message(role="user", content=prompt)
        ]

        return await self.chat_completion(messages, temperature=0.7, max_tokens=4096)


# 创建全局实例（保留旧名称以兼容 agent 层引用）
xinghuo_service = XinghuoService()
