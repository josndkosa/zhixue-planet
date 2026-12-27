"""智能体协调器"""
import asyncio
from contextlib import contextmanager
from contextvars import ContextVar
import logging
import time
from datetime import datetime, timezone
from typing import AsyncGenerator, Callable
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
from app.services.observability import observability
from app.core.safety import check as safety_check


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
        self._trace_callback: ContextVar[Callable[[dict], None] | None] = ContextVar(
            "agent_orchestrator_trace_cb", default=None
        )
        self._chunk_callback: ContextVar[Callable[[str, str], None] | None] = ContextVar(
            "agent_orchestrator_chunk_cb", default=None
        )

    def _trace(
        self,
        agent: str,
        action: str,
        status: str,
        summary: str = "",
        duration_ms: int | None = None,
    ) -> dict:
        """记录协同轨迹，若存在请求级 on_step 回调则实时通知。"""
        event = {
            "agent": agent,
            "action": action,
            "status": status,
            "ts": datetime.now(timezone.utc).isoformat(),
            "summary": summary,
        }
        if duration_ms is not None:
            event["duration_ms"] = max(0, int(duration_ms))

        target = self._trace_context.get()
        if target is None:
            target = self.trace
        target.append(event)

        cb = self._trace_callback.get()
        if cb is not None:
            try:
                cb(dict(event))
            except Exception as e:
                logging.debug("trace on_step callback skipped: %s", e)
        return event

    def get_trace(self) -> list[dict]:
        """公开读取轨迹（副本），不暴露内部 list 引用"""
        trace = self._trace_context.get()
        if trace is not None:
            return list(trace)
        return list(self.trace)

    @contextmanager
    def trace_scope(
        self,
        on_step: Callable[[dict], None] | None = None,
        on_chunk: Callable[[str, str], None] | None = None,
    ):
        """为一次请求分配独立 trace（及可选实时步骤/流式 token 回调），并发严格隔离。"""
        token = self._trace_context.set([])
        cb_token = self._trace_callback.set(on_step)
        chunk_token = self._chunk_callback.set(on_chunk)
        try:
            yield self._trace_context.get()
        finally:
            self._chunk_callback.reset(chunk_token)
            self._trace_callback.reset(cb_token)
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

        # 根据意图路由到相应的智能体（learning_question 与 general 均走真流式）
        if intent["type"] in ("learning_question", "general"):
            async for chunk in self.stream_learning_answer(message, context):
                yield chunk
        else:
            result = await self.handle_message(user_id, message, context)
            yield result.get("response", "处理完成")

    def _kb_search(self, query: str, top_k: int = 3, domain_id: str | None = None) -> list[dict]:
        """兼容旧单测 mock 的多领域知识库检索辅助函数。"""
        if domain_id:
            return kb.search(query, top_k=top_k, domain_id=domain_id)
        return kb.search(query, top_k=top_k)

    async def stream_learning_answer(self, message: str, context: dict | None = None) -> AsyncGenerator[str, None]:
        """TutorAgent 真流式答疑（注入知识库检索切片，支持多领域隔离）。"""
        context = context or {}
        search_results = self._kb_search(message, top_k=3, domain_id=context.get("domain_id") or None)
        kb_context = ""
        if search_results:
            kb_context = "\n\n".join(
                f"【参考：{r['source']} / {r['section_title']}】\n{r['content']}"
                for r in search_results
            )
        async for chunk in self.tutor_agent._call_llm_stream(
            self._build_tutor_prompt(message, context, kb_context)
        ):
            yield chunk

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
        ], temperature=0.3, max_tokens=256, tier="fast")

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
        domain_id: str | None = None,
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
                    domain_id=domain_id,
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
            domain_id=domain_id,
            trace_collector=active_trace,
            start_idx=start_idx,
        )

    async def _pedagogy_check(
        self,
        content: str,
        profile: dict,
        adapt_mode: str | None,
        kb_sources: list[str],
    ) -> dict:
        """轻量学情/规范并行核查（tier=fast，解析失败安全放行，不阻塞主流程）。"""
        has_citation = (
            not kb_sources
            or "参考来源" in content
            or "来源" in content
            or any(src.split(" / ")[0] in content for src in kb_sources if src)
        )
        if not profile and not adapt_mode:
            return {
                "issues": [],
                "has_citation": has_citation,
                "summary": "无画像约束，仅检查来源引用",
            }

        prompt = (
            "你是学情与规范审查员。请判断以下学习资源草稿的难度是否明显偏离目标学习者画像或 adapt_mode，"
            "以及是否缺少必要来源标注。仅输出严格 JSON：\n"
            '{"issues": [{"quote": "原文片段", "issue": "偏离说明", "risk": "low|medium"}], "summary": "一句话总结"}\n'
            '没有明显问题时返回 {"issues": [], "summary": "难度与规范匹配"}。\n\n'
            f"学习者画像：{profile}\n"
            f"adapt_mode：{adapt_mode or 'none'}\n"
            f"知识库来源：{kb_sources}\n"
            f"草稿片段（前1200字）：\n{content[:1200]}"
        )
        try:
            raw = await self.review_agent._call_llm(prompt, tier="fast", max_tokens=500, temperature=0.2)
            parsed = BaseAgent._extract_json(raw)
            if isinstance(parsed, dict) and isinstance(parsed.get("issues"), list):
                return {
                    "issues": parsed["issues"][:2],
                    "has_citation": has_citation,
                    "summary": str(parsed.get("summary", "")),
                }
        except Exception as e:
            logging.debug("pedagogy_check skipped: %s", e)

        return {"issues": [], "has_citation": has_citation, "summary": "学情核查跳过"}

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
        domain_id: str | None = None,
    ) -> dict:
        challenges: list[dict] = []
        revisions: list[dict] = []
        pedagogy_res: dict | None = None

        search_results = self._kb_search(topic, top_k=3, domain_id=domain_id)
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

        t0 = time.perf_counter()
        result = await self.resource_agent.process(dict(base_payload))
        gen_ms = int((time.perf_counter() - t0) * 1000)

        self._trace(
            "resource", "generate", result.get("status", "error"),
            f"生成{self._get_resource_type_name(resource_type)}：{topic[:40]}",
            duration_ms=gen_ms,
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
                "revisions": [],
                "pipeline": list(trace_collector[start_idx:]),
                "message": result.get("message", "LLM 服务未配置，请联系管理员"),
            }

        # 并行双维审查（Round 3 P0-1）：FactCritic || PedagogyCritic
        debate = None
        review = None
        if (resource_type in DEBATE_TYPES
                and result.get("status") == "success" and result.get("content")):
            t_critique = time.perf_counter()
            debate_raw, pedagogy_res = await asyncio.gather(
                self.challenge_agent.process({
                    "content": result["content"],
                    "kb_hits": search_results,
                }),
                self._pedagogy_check(result["content"], profile or {}, adapt_mode, kb_sources),
            )
            critique_ms = int((time.perf_counter() - t_critique) * 1000)

            debate = debate_raw if isinstance(debate_raw, dict) else {"challenges": [], "summary": ""}
            challenges = list(debate.get("challenges", []))
            # 合并轻量学情核查问题（不覆盖事实高危项）
            for pi in (pedagogy_res or {}).get("issues", []):
                if isinstance(pi, dict) and pi.get("issue"):
                    challenges.append({
                        "quote": pi.get("quote", ""),
                        "issue": f"[学情适配] {pi.get('issue', '')}",
                        "risk": str(pi.get("risk", "low")).lower(),
                        "kb_source": "学生画像 / 课程规范",
                    })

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
                f"并行核查 · 质疑 {len(challenges)} 条：{debate.get('summary', '')[:40]}",
                duration_ms=critique_ms,
            )

            if challenges:
                high_count = sum(1 for c in challenges if str(c.get("risk", "")).lower() == "high")
                patched_ok = False

                # 快路径：high <= 3 优先走局部补丁修正（Surgical Patch）+ Python 硬规则毫秒放行
                if high_count <= 3:
                    t_patch = time.perf_counter()
                    patch_res = await self.resource_agent.apply_surgical_patches(
                        content=result["content"],
                        challenges=challenges,
                        kb_context=kb_context,
                        profile=profile or {},
                        adapt_mode=adapt_mode,
                    )
                    patch_ms = int((time.perf_counter() - t_patch) * 1000)

                    if patch_res.get("ok") and patch_res.get("content"):
                        observability.record_patch_attempt(succeeded=True)
                        result = {**result, "content": patch_res["content"]}
                        revisions = list(patch_res.get("revisions") or [])
                        patched_ok = True
                        self._trace(
                            "resource", "patch", "success",
                            f"局部补丁修正 {len(revisions)} 处",
                            duration_ms=patch_ms,
                        )

                        # Python 硬规则确定性终审（省去冗余 6~8s 二次 LLM 终审）
                        t_verify = time.perf_counter()
                        safe_ok, _ = safety_check(result["content"])
                        has_citation = (
                            not kb_sources
                            or "参考来源" in result["content"]
                            or "来源" in result["content"]
                            or any(src.split(" / ")[0] in result["content"] for src in kb_sources if src)
                        )
                        if safe_ok and has_citation:
                            verify_ms = int((time.perf_counter() - t_verify) * 1000)
                            review = {
                                "status": "pass",
                                "reasons": [],
                                "evidence": kb_sources,
                                "mode": "deterministic_hard_rules",
                                "report": {
                                    "fact_check": "all_high_patches_applied",
                                    "norm_check": "safety_and_citation_passed",
                                    "patched_count": len(revisions),
                                },
                            }
                            self._trace(
                                "review", "verify", "pass",
                                f"pass：硬规则确定性放行（补丁 {len(revisions)} 处）",
                                duration_ms=verify_ms,
                            )

                # 回退路径：高危 > 3 或补丁无法唯一定位 → 全文重写，随后走 ReviewAgent 终审
                if not patched_ok:
                    observability.record_patch_attempt(succeeded=False)
                    t_rebut = time.perf_counter()
                    rebutted = await self.resource_agent.process({
                        **base_payload,
                        "challenges": challenges,
                    })
                    rebut_ms = int((time.perf_counter() - t_rebut) * 1000)
                    self._trace(
                        "resource", "rebut", rebutted.get("status", "error"),
                        f"据 {len(challenges)} 条质疑全文修正",
                        duration_ms=rebut_ms,
                    )
                    if rebutted.get("status") == "success" and rebutted.get("content"):
                        result = rebutted

        # 若未由 Python 硬规则确定性放行，则走完整 ReviewAgent 终审（含打回重试一次）
        if review is None and result.get("status") == "success" and result.get("content"):
            t_rev = time.perf_counter()
            review = await self.review_agent.process({
                "content": result["content"],
                "kb_hits": search_results,
                "profile": profile or {},
                "challenges": challenges,
            })
            rev_ms = int((time.perf_counter() - t_rev) * 1000)
            if review.get("status") == STATUS_REJECT:
                reject_reasons = "/".join(review.get("reasons", []) or [""])[:50]
                self._trace(
                    "review", "verify", review.get("status", "error"),
                    f"{review.get('status', '')}：{reject_reasons}",
                    duration_ms=rev_ms,
                )
                t_retry = time.perf_counter()
                retried = await self.resource_agent.process({
                    **base_payload,
                    "review_feedback": review.get("reasons", []),
                })
                retry_ms = int((time.perf_counter() - t_retry) * 1000)
                self._trace(
                    "resource", "retry", retried.get("status", "error"),
                    f"据审核意见重写：{reject_reasons[:30]}",
                    duration_ms=retry_ms,
                )
                if retried.get("status") == "success" and retried.get("content"):
                    t_rev2 = time.perf_counter()
                    review = await self.review_agent.process({
                        "content": retried["content"],
                        "kb_hits": search_results,
                        "profile": profile or {},
                        "challenges": challenges,
                    })
                    rev_ms = int((time.perf_counter() - t_rev2) * 1000)
                    result = retried
            reasons_text = "/".join(review.get("reasons", []) or [""])[:50]
            self._trace(
                "review", "verify", review.get("status", "error"),
                f"{review.get('status', '')}：{reasons_text}",
                duration_ms=rev_ms,
            )

        metadata = dict(result.get("metadata") or {})
        if kb_sources and "kb_sources" not in metadata:
            metadata["kb_sources"] = kb_sources
        if adapt_mode is not None and "adapt_mode" not in metadata:
            metadata["adapt_mode"] = adapt_mode
        if revisions:
            metadata["revisions"] = revisions
        if pedagogy_res is not None:
            metadata["pedagogy_check"] = pedagogy_res

        response = {
            "status": result.get("status", "error"),
            "agent": result.get("agent", "resource"),
            "content": result.get("content", ""),
            "title": result.get("title") or topic,
            "resource_type": result.get("resource_type", resource_type),
            "metadata": metadata,
            "review": review,
            "debate": debate,
            "revisions": revisions,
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
            domain_id=context.get("domain_id") or None,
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
        """处理学习问题 - 注入知识库检索（有 on_chunk 时直通 TutorAgent 真流式）"""
        profile = context.get("profile", {})

        search_results = self._kb_search(message, top_k=3, domain_id=context.get("domain_id") or None)
        kb_context = ""
        if search_results:
            kb_context = "\n\n".join(
                f"【参考：{r['source']} / {r['section_title']}】\n{r['content']}"
                for r in search_results
            )

        chunk_cb = self._chunk_callback.get()
        if chunk_cb is not None:
            parts: list[str] = []
            async for delta in self.tutor_agent._call_llm_stream(
                self._build_tutor_prompt(message, context, kb_context)
            ):
                if not delta:
                    continue
                parts.append(delta)
                if chunk_cb(delta, "tutor") is False:
                    # 下游风控触发拦截，立即终止上游流式生成
                    break
            full_answer = "".join(parts)
            return {
                "type": "answer",
                "agent": "tutor",
                "response": full_answer,
                "data": {"status": "streamed", "agent": self.tutor_agent.name, "streamed": True},
            }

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

            # 从知识库检索相关内容（透传领域过滤）
            search_results = self._kb_search(
                message + " " + step_title,
                top_k=2,
                domain_id=context.get("domain_id") or None,
            )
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
        """处理一般对话（有 on_chunk 时直通 TutorAgent 真流式）"""
        chunk_cb = self._chunk_callback.get()
        if chunk_cb is not None:
            parts: list[str] = []
            async for delta in self.tutor_agent._call_llm_stream(
                self._build_tutor_prompt(message, context, "")
            ):
                if not delta:
                    continue
                parts.append(delta)
                if chunk_cb(delta, "tutor") is False:
                    break
            return {
                "type": "answer",
                "agent": "tutor",
                "response": "".join(parts),
                "data": {"status": "streamed", "agent": self.tutor_agent.name, "streamed": True},
            }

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
