"""智能体协调器"""
from contextlib import contextmanager
from contextvars import ContextVar
import logging
from datetime import datetime, timezone
from typing import AsyncGenerator
from app.agents.base import BaseAgent
from app.agents.profile_agent import ProfileAgent
from app.agents.resource_agent import ResourceAgent
from app.agents.path_agent import PathAgent
from app.agents.tutor_agent import TutorAgent
from app.agents.evaluate_agent import EvaluateAgent
from app.agents.review_agent import ReviewAgent, STATUS_REJECT
from app.agents.challenge_agent import ChallengeAgent
from app.services.xinghuo import xinghuo_service, Message
from app.services.knowledge_base import kb


# P0-2 辩论触发范围：仅高风险类型（事实/步骤内容）走"生成→质疑→答辩→裁决"
# mind_map / html_animation / exercises 不触发辩论（结构化内容风险低）
DEBATE_TYPES = {"document", "code_case", "reading_material", "quiz"}


class AgentOrchestrator:
    """智能体协调器 - 负责协调各个智能体的工作"""

    def __init__(self):
        # 初始化所有智能体
        self.profile_agent = ProfileAgent(xinghuo_service)
        self.resource_agent = ResourceAgent(xinghuo_service)
        self.path_agent = PathAgent(xinghuo_service)
        self.tutor_agent = TutorAgent(xinghuo_service)
        self.evaluate_agent = EvaluateAgent(xinghuo_service)
        self.review_agent = ReviewAgent(xinghuo_service)
        self.challenge_agent = ChallengeAgent(xinghuo_service)

        # 智能体映射
        self.agents = {
            "profile": self.profile_agent,
            "resource": self.resource_agent,
            "path": self.path_agent,
            "tutor": self.tutor_agent,
            "evaluate": self.evaluate_agent,
            "review": self.review_agent,
            "challenge": self.challenge_agent,
        }

        # 协同决策中间数据（W2 内存版，P0-6 可视化 / P0-10 交付数据用）
        self.trace: list[dict] = []
        self._trace_context: ContextVar[list[dict] | None] = ContextVar(
            "agent_orchestrator_trace", default=None
        )

    def _trace(self, agent: str, action: str, status: str, summary: str = "") -> None:
        """记录协同轨迹"""
        target = self._trace_context.get()
        if target is None:
            target = self.trace
        target.append({
            "agent": agent,
            "action": action,
            "status": status,
            "ts": datetime.now(timezone.utc).isoformat(),
            "summary": summary,
        })

    def get_trace(self) -> list[dict]:
        """公开读取轨迹（副本），不暴露内部 list 引用"""
        trace = self._trace_context.get()
        if trace is not None:
            return list(trace)
        return list(self.trace)

    @contextmanager
    def trace_scope(self):
        """为一次请求分配独立 trace，避免并发生成时轨迹串台。"""
        token = self._trace_context.set([])
        try:
            yield self._trace_context.get()
        finally:
            self._trace_context.reset(token)

    def reset_trace(self) -> None:
        """测试用：清空轨迹"""
        self.trace.clear()

    async def handle_message(
        self,
        user_id: int,
        message: str,
        context: dict | None = None
    ) -> dict:
        """处理用户消息"""
        context = context or {}

        # 分析消息意图
        intent = await self._analyze_intent(message, context)

        # 根据意图路由到相应的智能体
        if intent["type"] == "profile_build":
            return await self._handle_profile_build(user_id, message, context)
        elif intent["type"] == "resource_request":
            return await self._handle_resource_request(user_id, message, context, intent)
        elif intent["type"] == "learning_question":
            return await self._handle_learning_question(user_id, message, context)
        elif intent["type"] == "path_planning":
            return await self._handle_path_planning(user_id, message, context)
        elif intent["type"] == "evaluation":
            return await self._handle_evaluation(user_id, message, context)
        else:
            return await self._handle_general(user_id, message, context)

    async def handle_message_stream(
        self,
        user_id: int,
        message: str,
        context: dict | None = None
    ) -> AsyncGenerator[str, None]:
        """流式处理用户消息"""
        context = context or {}

        # 分析消息意图
        intent = await self._analyze_intent(message, context)

        # 根据意图路由到相应的智能体
        if intent["type"] == "learning_question":
            # 从知识库检索相关内容
            search_results = kb.search(message, top_k=3)
            kb_context = ""
            if search_results:
                kb_context = "\n\n".join(
                    f"【参考：{r['source']} / {r['section_title']}】\n{r['content']}"
                    for r in search_results
                )
            # 流式返回辅导回答
            async for chunk in self.tutor_agent._call_llm_stream(
                self._build_tutor_prompt(message, context, kb_context)
            ):
                yield chunk
        else:
            # 非流式处理，然后返回结果
            result = await self.handle_message(user_id, message, context)
            yield result.get("response", "处理完成")

    async def _analyze_intent(self, message: str, context: dict) -> dict:
        """分析消息意图"""
        # 关键词预检查：资源请求特征明显时直接判定，避免LLM误分类
        resource_keywords = [
            "文档", "思维导图", "脑图", "关系图",
            "练习", "题目", "试题", "测试题", "分阶", "出题", "测验", "quiz",
            "阅读", "资料", "文献",
            "视频", "脚本", "动画", "演示动画", "教学动画", "交互演示",
            "代码", "案例",
            "实操", "指南", "教程",
        ]
        action_keywords = [
            "生成", "创建", "帮我", "给我", "来一份", "来一套", "来几道",
            "写一份", "写个", "做一个", "做一份", "做个",
            "出一份", "出一套", "出几道", "出点", "给一份", "画一个", "画个",
        ]
        msg_lower = message.lower()
        if any(rk in msg_lower for rk in resource_keywords) and any(ak in msg_lower for ak in action_keywords):
            return {"type": "resource_request", "confidence": 0.95, "details": "关键词匹配：包含资源类型词+动作词"}

        prompt = f"""请分析以下消息的意图。

消息：{message}

可能的意图类型：
- profile_build: 构建或更新学习画像（如"生成学习画像"、"分析我的学习特征"、"了解我的学习情况"、谈论学习背景、偏好等）
- resource_request: 请求生成学习资源（如"帮我生成思维导图"、"写一份文档"、"出几道练习题"、"生成代码案例"、"出一套分阶测试题"、"写一份实操指南"、"做一个教学动画"等，用户想要一个具体的学习材料）
- learning_question: 学习问题（如"什么是梯度下降"、"解释一下神经网络"、"这道题怎么做"，用户在问一个知识点或概念）
- path_planning: 学习路径规划（如"帮我规划学习路径"、"制定学习计划"）
- evaluation: 学习效果评估（询问学习报告、掌握程度等）
- general: 一般对话

注意区分：
- "帮我生成XX文档/思维导图/练习题" → resource_request（用户要生成资源）
- "什么是XX"、"解释XX" → learning_question（用户在问问题）

请以JSON格式返回：
{{
    "type": "意图类型",
    "confidence": 0.9,
    "details": "详细说明"
}}"""

        response = await xinghuo_service.chat_completion([
            Message(role="system", content="你是一个意图分析专家。"),
            Message(role="user", content=prompt)
        ], temperature=0.3)

        result = BaseAgent._extract_json(response)
        if isinstance(result, dict) and result.get("type"):
            return result

        logging.warning("意图分析未解析出有效意图，原始响应: %s", response[:200])
        return {"type": "general", "confidence": 0.5, "details": "无法确定意图"}

    async def _handle_profile_build(self, user_id: int, message: str, context: dict) -> dict:
        """处理画像构建请求 - 先问引导问题，再分析生成画像"""
        conversation = context.get("conversation", [])
        current_profile = context.get("profile", {})

        # 统计用户消息数量（不含当前这条）
        user_msg_count = sum(1 for m in conversation if m.get("role") == "user")

        # 用户消息少于 3 条 → 先问引导问题
        if user_msg_count < 3:
            questions = await self.profile_agent.generate_initial_questions()
            questions_text = "\n".join(f"{i+1}. {q}" for i, q in enumerate(questions))
            return {
                "type": "profile_questions",
                "agent": "profile",
                "response": f"好的，为了更好地了解你的学习情况，请回答以下问题：\n\n{questions_text}\n\n你可以逐一回答，也可以一次性回答所有问题。",
            }

        # 有足够对话 → 分析生成画像
        result = await self.profile_agent.process({
            "conversation": conversation + [{"role": "user", "content": message}],
            "current_profile": current_profile
        })

        return {
            "type": "profile_update",
            "agent": "profile",
            "response": "我已经根据你的回答更新了学习画像！你可以在「个人中心」查看完整的画像分析。",
            "data": result
        }

    async def generate_verified_resource(
        self,
        user_id: int,
        resource_type: str,
        topic: str,
        profile: dict,
        chapter: str = "",
        difficulty: str = "medium",
        adapt_mode: str | None = None,
        core_points: list[str] | None = None,
    ) -> dict:
        """统一受控资源生成网关。

        串联：知识库检索(top_k=3) → ResourceAgent 初稿（透传 profile 与 adapt_mode）
              → DEBATE_TYPES 质疑与答辩修正 → ReviewAgent 终审（打回重试一次）
              → 收集 trace_scope 轨迹。
        """
        active_trace = self._trace_context.get()
        if active_trace is None:
            with self.trace_scope() as trace_collector:
                result = await self._run_verified_resource(
                    user_id=user_id,
                    resource_type=resource_type,
                    topic=topic,
                    profile=profile,
                    chapter=chapter,
                    difficulty=difficulty,
                    adapt_mode=adapt_mode,
                    core_points=core_points,
                    trace_collector=trace_collector,
                    start_idx=0,
                )
            # 无外层 trace_scope 时同步追加到实例默认轨迹，兼容直接调用 orch.get_trace()
            self.trace.extend(result.get("pipeline") or [])
            return result
        start_idx = len(active_trace)
        return await self._run_verified_resource(
            user_id=user_id,
            resource_type=resource_type,
            topic=topic,
            profile=profile,
            chapter=chapter,
            difficulty=difficulty,
            adapt_mode=adapt_mode,
            core_points=core_points,
            trace_collector=active_trace,
            start_idx=start_idx,
        )

    async def _run_verified_resource(
        self,
        user_id: int,
        resource_type: str,
        topic: str,
        profile: dict,
        chapter: str,
        difficulty: str,
        adapt_mode: str | None,
        core_points: list[str] | None,
        trace_collector: list[dict],
        start_idx: int,
    ) -> dict:
        challenges: list[dict] = []
        search_results = kb.search(topic, top_k=3)
        kb_context = ""
        if search_results:
            kb_context = "\n\n".join(
                f"【参考：{r['source']} / {r['section_title']}】\n{r['content']}"
                for r in search_results
            )
        kb_sources = [f"{r['source']} / {r['section_title']}" for r in search_results]

        base_payload = {
            "resource_type": resource_type,
            "topic": topic,
            "profile": profile or {},
            "chapter": chapter or "",
            "difficulty": difficulty or "medium",
            "kb_context": kb_context,
            "core_points": core_points or [],
        }
        if adapt_mode is not None:
            base_payload["adapt_mode"] = adapt_mode

        result = await self.resource_agent.process(dict(base_payload))

        self._trace(
            "resource", "generate", result.get("status", "error"),
            f"生成{self._get_resource_type_name(resource_type)}：{topic[:40]}",
        )

        # 配置错误（缺 key / key 失效）：直接透传，不走辩论与终审
        if result.get("status") == "config_error":
            return {
                "status": "config_error",
                "agent": result.get("agent", "resource"),
                "content": "",
                "title": result.get("title") or topic,
                "resource_type": result.get("resource_type", resource_type),
                "metadata": result.get("metadata") or {},
                "review": None,
                "debate": None,
                "pipeline": list(trace_collector[start_idx:]),
                "message": result.get("message", "LLM 服务未配置，请联系管理员"),
            }

        # 辩论环节（P0-2）：高风险类型先质疑再答辩，然后才终审
        debate = None
        if (resource_type in DEBATE_TYPES
                and result.get("status") == "success" and result.get("content")):
            debate = await self.challenge_agent.process({
                "content": result["content"],
                "kb_hits": search_results,
            })
            challenges = debate.get("challenges", [])
            risk_order = {"high": 0, "medium": 1, "low": 2}
            challenges = sorted(
                challenges,
                key=lambda c: risk_order.get(str(c.get("risk", "low")), 9),
            )[:5]
            debate = {**debate, "challenges": challenges}
            critique_status = (
                "error" if debate.get("parse_error")
                else ("found" if challenges else "none")
            )
            self._trace(
                "challenge", "critique",
                critique_status,
                f"质疑 {len(challenges)} 条：{debate.get('summary', '')[:40]}",
            )
            if challenges:
                rebutted = await self.resource_agent.process({
                    **base_payload,
                    "challenges": challenges,
                })
                self._trace(
                    "resource", "rebut", rebutted.get("status", "error"),
                    f"据 {len(challenges)} 条质疑修正",
                )
                if rebutted.get("status") == "success" and rebutted.get("content"):
                    result = rebutted

        # 审核环节：生成成功 + 有内容才走审核；打回重试一次
        review = None
        if result.get("status") == "success" and result.get("content"):
            review = await self.review_agent.process({
                "content": result["content"],
                "kb_hits": search_results,
                "profile": profile or {},
                "challenges": challenges,
            })
            if review.get("status") == STATUS_REJECT:
                reject_reasons = "/".join(review.get("reasons", []) or [""])[:50]
                self._trace(
                    "review", "verify", review.get("status", "error"),
                    f"{review.get('status', '')}：{reject_reasons}",
                )
                retried = await self.resource_agent.process({
                    **base_payload,
                    "review_feedback": review.get("reasons", []),
                })
                self._trace(
                    "resource", "retry", retried.get("status", "error"),
                    f"据审核意见重写：{reject_reasons[:30]}",
                )
                if retried.get("status") == "success" and retried.get("content"):
                    review = await self.review_agent.process({
                        "content": retried["content"],
                        "kb_hits": search_results,
                        "profile": profile or {},
                        "challenges": challenges,
                    })
                    result = retried
            reasons_text = "/".join(review.get("reasons", []) or [""])[:50]
            self._trace(
                "review", "verify", review.get("status", "error"),
                f"{review.get('status', '')}：{reasons_text}",
            )

        metadata = dict(result.get("metadata") or {})
        if kb_sources and "kb_sources" not in metadata:
            metadata["kb_sources"] = kb_sources
        if adapt_mode is not None and "adapt_mode" not in metadata:
            metadata["adapt_mode"] = adapt_mode

        response = {
            "status": result.get("status", "error"),
            "agent": result.get("agent", "resource"),
            "content": result.get("content", ""),
            "title": result.get("title") or topic,
            "resource_type": result.get("resource_type", resource_type),
            "metadata": metadata,
            "review": review,
            "debate": debate,
            "pipeline": list(trace_collector[start_idx:]),
        }
        if "message" in result:
            response["message"] = result["message"]
        return response

    async def _handle_resource_request(
        self,
        user_id: int,
        message: str,
        context: dict,
        intent: dict
    ) -> dict:
        """处理资源生成请求 - 复用统一受控生成网关"""
        profile = context.get("profile", {})

        # 如果上下文中没有画像，先获取
        if not profile:
            try:
                profile_result = await self.profile_agent.process({
                    "conversation": context.get("conversation", []),
                    "current_profile": {},
                })
                if profile_result.get("status") == "success":
                    profile = profile_result.get("profile_data", {})
            except Exception as e:
                logging.debug("best-effort 跳过: %s", e)

        resource_type = self._detect_resource_type(message)

        result = await self.generate_verified_resource(
            user_id=user_id,
            resource_type=resource_type,
            topic=message,
            profile=profile,
            chapter=context.get("chapter", ""),
            difficulty=context.get("difficulty", "medium"),
            adapt_mode=context.get("adapt_mode"),
            core_points=context.get("core_points") or [],
        )

        if result.get("status") == "config_error":
            return {
                "type": "config_error",
                "agent": "resource",
                "response": result.get("message", "LLM 服务未配置，请联系管理员"),
                "data": result,
            }

        return {
            "type": "resource_generated",
            "agent": "resource",
            "response": f"我已经为你生成了{self._get_resource_type_name(resource_type)}。",
            "data": result
        }

    async def _handle_learning_question(
        self,
        user_id: int,
        message: str,
        context: dict
    ) -> dict:
        """处理学习问题 - 注入知识库检索"""
        profile = context.get("profile", {})

        # 从知识库检索相关内容
        search_results = kb.search(message, top_k=3)
        kb_context = ""
        if search_results:
            kb_context = "\n\n".join(
                f"【参考：{r['source']} / {r['section_title']}】\n{r['content']}"
                for r in search_results
            )

        result = await self.tutor_agent.process({
            "question": message,
            "profile": profile,
            "context": context,
            "kb_context": kb_context,
        })

        return {
            "type": "answer",
            "agent": "tutor",
            "response": result.get("answer", ""),
            "data": result
        }

    async def _handle_path_planning(
        self,
        user_id: int,
        message: str,
        context: dict
    ) -> dict:
        """处理路径规划请求 - 多智能体协作：画像→路径→资源预览"""
        # Step 1: 获取学生画像（如果上下文中没有）
        profile = context.get("profile", {})
        if not profile:
            try:
                profile_result = await self.profile_agent.process({
                    "conversation": context.get("conversation", []),
                    "current_profile": {},
                })
                if profile_result.get("status") == "success":
                    profile = profile_result.get("profile_data", {})
            except Exception as e:
                logging.debug("best-effort 跳过: %s", e)

        # Step 2: 生成学习路径
        path_result = await self.path_agent.process({
            "profile": profile,
            "goal": message,
            "current_progress": context.get("progress", {})
        })

        # Step 3: 为路径第一步生成资源预览
        preview_resource = None
        steps = path_result.get("steps", [])
        if steps:
            first_step = steps[0]
            step_title = first_step.get("title", "")
            resource_types = first_step.get("resource_types", ["document"])
            resource_type = resource_types[0] if resource_types else "document"

            # 从知识库检索相关内容
            search_results = kb.search(message + " " + step_title, top_k=2)
            kb_context = ""
            if search_results:
                kb_context = "\n\n".join(
                    f"【参考：{r['source']} / {r['section_title']}】\n{r['content']}"
                    for r in search_results
                )

            try:
                preview_resource = await self.resource_agent.process({
                    "resource_type": resource_type,
                    "topic": step_title,
                    "profile": profile,
                    "kb_context": kb_context,
                })
            except Exception as e:
                logging.debug("best-effort 跳过: %s", e)

        # 构建可读的路径摘要
        title = path_result.get("title", "学习路径")
        summary_lines = [f"**{title}**\n"]
        for i, step in enumerate(steps, 1):
            step_title = step.get("title", f"步骤{i}")
            step_desc = step.get("description", "")
            est = step.get("estimated_time", "")
            line = f"{i}. {step_title}"
            if step_desc:
                line += f" - {step_desc}"
            if est:
                line += f" ({est})"
            summary_lines.append(line)

        summary_lines.append(f"\n共 {len(steps)} 个步骤，你可以在「学习规划」页面查看和管理进度。")

        # 如果有资源预览，附加到响应中
        if preview_resource and preview_resource.get("status") == "success":
            summary_lines.append(f"\n---\n**第一步学习资源预览：**\n")
            content = preview_resource.get("content", "")
            # 截取前 500 字符作为预览
            if len(content) > 500:
                content = content[:500] + "...\n\n（完整资源请在资源页面查看）"
            summary_lines.append(content)

        return {
            "type": "path_generated",
            "agent": "path",
            "response": "\n".join(summary_lines),
            "data": path_result
        }

    async def _handle_evaluation(
        self,
        user_id: int,
        message: str,
        context: dict
    ) -> dict:
        """处理评估请求 - 基于真实学习记录与测验成绩"""
        records = context.get("records", [])
        quiz_results = context.get("quiz_results", [])

        # 无真实数据时明确说明，不让模型凭空编造评分
        if not records and not quiz_results:
            return {
                "type": "evaluation",
                "agent": "evaluate",
                "response": "目前还没有你的学习记录和测验成绩，我无法给出可靠的评估。"
                            "先去「学习中心」学完一节内容，或在「智能考试」完成一次测验，之后我就能基于真实数据分析了。",
            }

        result = await self.evaluate_agent.process({
            "action": "evaluate",
            "learning_records": records,
            "quiz_results": quiz_results,
            "profile": context.get("profile", {})
        })

        return {
            "type": "evaluation",
            "agent": "evaluate",
            "response": self._format_evaluation_summary(result, len(records), len(quiz_results)),
            "data": result
        }

    def _format_evaluation_summary(self, result: dict, record_count: int, quiz_count: int) -> str:
        """把评估结果整理成可读的 Markdown"""
        evaluation = result.get("evaluation", {})
        if not evaluation:
            return result.get("raw_response") or "评估结果解析失败，请稍后重试。"

        lines = []
        if evaluation.get("overall_score") is not None:
            lines.append(f"**综合评分：{evaluation['overall_score']}**")

        mastery = evaluation.get("knowledge_mastery") or {}
        if mastery:
            lines.append("\n**知识掌握度**")
            lines += [f"- {topic}：{score}" for topic, score in mastery.items()]

        for key, label in (("strengths", "优势"), ("weaknesses", "薄弱点"), ("recommendations", "改进建议")):
            items = evaluation.get(key) or []
            if items:
                lines.append(f"\n**{label}**")
                lines += [f"- {item}" for item in items]

        lines.append(f"\n*分析依据：{record_count} 条学习记录、{quiz_count} 项测验数据*")
        return "\n".join(lines)

    async def _handle_general(self, user_id: int, message: str, context: dict) -> dict:
        """处理一般对话"""
        # 默认使用辅导智能体
        result = await self.tutor_agent.process({
            "question": message,
            "profile": context.get("profile", {}),
            "context": context
        })

        return {
            "type": "general",
            "agent": "tutor",
            "response": result.get("answer", ""),
            "data": result
        }

    def _detect_resource_type(self, message: str) -> str:
        """检测资源类型"""
        message = message.lower()

        if any(word in message for word in ["实操指南", "操作指南", "上手指南", "step by step"]):
            return "lab_guide"
        elif any(word in message for word in ["文档", "讲解", "说明"]):
            return "document"
        elif any(word in message for word in ["思维导图", "脑图", "关系图"]):
            return "mind_map"
        # Batch 1.2：quiz 分阶测试题——必须在 exercises 之前判断，
        # 否则"分阶测试"含"测试"会被 exercises 关键词（题目/练习/试题/测试）抢走；
        # "测试"单独出现仍走 exercises（不进本分支）
        elif any(word in message for word in ["分阶", "分阶测试", "出题", "测验", "quiz"]):
            return "quiz"
        elif any(word in message for word in ["题目", "练习", "试题", "测试"]):
            return "exercises"
        elif any(word in message for word in ["阅读", "资料", "文献", "参考"]):
            return "reading_material"
        elif any(word in message for word in ["动画", "演示动画", "教学动画", "可视化", "交互演示"]):
            return "html_animation"
        elif any(word in message for word in ["视频", "脚本"]):
            return "video_script"
        elif any(word in message for word in ["代码", "编程", "案例", "实践"]):
            return "code_case"
        elif any(word in message for word in ["实操", "上手", "教程", "怎么做"]):
            return "lab_guide"
        else:
            return "document"  # 默认生成文档

    def _get_resource_type_name(self, resource_type: str) -> str:
        """获取资源类型名称"""
        names = {
            "document": "学习文档",
            "mind_map": "思维导图",
            "exercises": "练习题目",
            "reading_material": "拓展阅读材料",
            "video_script": "教学视频脚本",
            "code_case": "代码实操案例",
            "html_animation": "HTML5 教学动画",
            "lab_guide": "实操指南",
            "quiz": "分阶测试题"
        }
        return names.get(resource_type, "学习资源")

    def _build_tutor_prompt(self, message: str, context: dict, kb_context: str = "") -> str:
        """构建辅导提示词"""
        profile = context.get("profile", {})
        profile_str = ", ".join([f"{k}: {v}" for k, v in profile.items()]) if profile else "暂无画像"

        prompt = f"""学生问题：{message}

学生画像：{profile_str}"""

        if kb_context:
            prompt += f"""

以下是课程知识库中的相关内容，请优先基于这些内容回答：
{kb_context}

如果知识库内容不足以回答问题，可以适当扩展，但不要与知识库矛盾。在回答末尾标注参考来源。"""

        prompt += "\n\n请提供详细的解答，使用Markdown格式。"
        return prompt


# 创建全局实例
orchestrator = AgentOrchestrator()
