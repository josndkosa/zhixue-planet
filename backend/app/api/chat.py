"""对话API"""
import asyncio
import json
import time
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

import app.db as db_mod
from app.db import get_db
from app.models.user import User
from app.models.chat import ChatSession, ChatMessage
from app.models.profile import StudentProfile, ProfileDimension
from app.models.resource import LearningResource
from app.core.security import get_current_user
from app.core.rate_limit import check_llm_rate_limit
from app.agents.orchestrator import orchestrator
from app.services.knowledge_base import kb
from app.services.learning_stats import collect_learning_data
from app.services.profile_merge import merge_profile_dimensions
from app.core.safety import check, BLOCK_MSG, SafeStreamBuffer

router = APIRouter()


def _fmt_ts(dt) -> str:
    """格式化时间为 ISO UTC 格式（带Z后缀），供前端 new Date() 正确解析"""
    if dt is None:
        return ""
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


class SendMessageRequest(BaseModel):
    message: str
    session_id: Optional[int] = None
    context: Optional[dict] = None


class HintRequest(BaseModel):
    question: str
    # Batch 2.2：交互式逐层解锁 —— 前端按需调单层（level=1/2/3）
    level: Optional[int] = 0
    # 掌握度 ∈ [0,1]：提供则走 generate_hints_adaptive（与 level 同时提供时优先 mastery）
    mastery: Optional[float] = None
    # Round 4：可选指定检索领域
    domain_id: Optional[str] = None


async def _save_profile_dimensions(user_id: int, profile_data: dict, db: AsyncSession):
    """将画像分析结果保存到数据库

    P0-4 融合：对话抽取的 prior_* 维度会被忽略（结构化永远赢）。
    入学测评在 submit endpoint 直接覆盖 prior_*。
    """
    dimensions = profile_data.get("dimensions", [])
    summary = profile_data.get("summary", "")

    # 获取或创建 profile
    result = await db.execute(
        select(StudentProfile).where(StudentProfile.user_id == user_id)
    )
    profile = result.scalar_one_or_none()
    if not profile:
        profile = StudentProfile(user_id=user_id, summary=summary)
        db.add(profile)
        await db.flush()
        await db.refresh(profile)
    elif summary:
        profile.summary = summary

    # 加载已有维度（用于 merge：prior_* 永不覆盖）
    existing_result = await db.execute(
        select(ProfileDimension).where(ProfileDimension.profile_id == profile.id)
    )
    existing = [
        {
            "dimension_type": d.dimension_type,
            "value": d.value,
            "confidence": d.confidence,
            "evidence": d.evidence,
        }
        for d in existing_result.scalars().all()
    ]

    # 标准化 new_dims 字段名为 dimension_type（profile_agent 输出是 "type"）
    new_dims = [
        {
            "type": d.get("type", ""),
            "value": d.get("value", ""),
            "confidence": d.get("confidence", 0.5),
            "evidence": d.get("evidence"),
        }
        for d in dimensions
        if d.get("type") and d.get("value")
    ]

    merged = merge_profile_dimensions(existing, new_dims)

    # 写入合并后的维度（已有则更新 value/confidence/evidence，新增则 insert）
    existing_by_type = {
        d["dimension_type"]: next(
            (x for x in existing if x["dimension_type"] == d["dimension_type"]),
            None,
        )
        for d in merged
    }
    for dim in merged:
        dim_type = dim["dimension_type"]
        # 已有 → update
        result = await db.execute(
            select(ProfileDimension).where(
                ProfileDimension.profile_id == profile.id,
                ProfileDimension.dimension_type == dim_type,
            )
        )
        row = result.scalar_one_or_none()
        if row:
            row.value = dim["value"]
            row.confidence = dim["confidence"]
            row.evidence = dim["evidence"]
        else:
            db.add(ProfileDimension(
                profile_id=profile.id,
                dimension_type=dim_type,
                value=dim["value"],
                confidence=dim["confidence"],
                evidence=dim["evidence"],
            ))


async def _build_orchestrator_context(user_id: int, db: AsyncSession) -> dict:
    """构建传递给orchestrator的上下文"""
    context = {}

    # 加载用户画像
    result = await db.execute(
        select(StudentProfile).where(StudentProfile.user_id == user_id)
    )
    profile = result.scalar_one_or_none()
    if profile:
        dims = await db.execute(
            select(ProfileDimension).where(ProfileDimension.profile_id == profile.id)
        )
        dimensions = dims.scalars().all()
        context["profile"] = {
            "summary": profile.summary,
            "dimensions": {d.dimension_type: d.value for d in dimensions}
        }

    # 注入真实学习行为与测验成绩，供评估智能体分析
    context.update(await collect_learning_data(user_id, db))

    return context


async def _get_or_create_session(user_id: int, session_id: Optional[int], message: str, db: AsyncSession) -> ChatSession:
    """获取或创建对话会话"""
    if session_id:
        result = await db.execute(
            select(ChatSession).where(
                ChatSession.id == session_id,
                ChatSession.user_id == user_id,
            )
        )
        session = result.scalar_one_or_none()
        if session:
            return session

    session = ChatSession(
        user_id=user_id,
        title=message[:50],
    )
    db.add(session)
    await db.flush()
    await db.refresh(session)
    return session


async def _load_recent_messages(session_id: int, db: AsyncSession, limit: int = 20) -> list[dict]:
    """加载最近的对话消息作为上下文"""
    result = await db.execute(
        select(ChatMessage)
        .where(ChatMessage.session_id == session_id)
        .order_by(desc(ChatMessage.created_at))
        .limit(limit)
    )
    messages = list(reversed(result.scalars().all()))
    return [{"role": m.role, "content": m.content} for m in messages]


@router.post("/send")
async def send_message(
    req: SendMessageRequest,
    current_user: User = Depends(get_current_user),
    _rate_limit: None = Depends(check_llm_rate_limit),
):
    """发送消息（SSE流式响应 — 三段式短事务：流式推理期间不持有任何数据库连接）"""
    # 输入安全检查（零 DB 连接）
    ok_input, _ = check(req.message)
    if not ok_input:
        async def reject():
            yield f"data: {json.dumps({'type': 'message', 'content': BLOCK_MSG, 'agent': 'system'}, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"
        return StreamingResponse(reject(), media_type="text/event-stream")

    user_id = current_user.id

    # 阶段 A（前置短事务）：创建/加载会话、落库 user_msg、读取画像与历史后立即释放连接
    async with db_mod.async_session() as db:
        session = await _get_or_create_session(user_id, req.session_id, req.message, db)
        session_id = session.id
        db.add(ChatMessage(session_id=session_id, role="user", content=req.message))

        context = await _build_orchestrator_context(user_id, db)
        recent = await _load_recent_messages(session_id, db)
        context["conversation"] = recent
        if req.context:
            context.update(req.context)
        await db.commit()

    # 阶段 B（无 DB 连接的纯异步推理期：实时 pipeline_step 队列 + SafeStreamBuffer 真流式风控） + 阶段 C（后置短事务落库）
    async def generate():
        yield f"data: {json.dumps({'type': 'session', 'session_id': session_id}, ensure_ascii=False)}\n\n"

        full_content = ""
        agent_name = "orchestrator"
        extra_data = None
        pending_resource: dict | None = None
        pending_profile_data: dict | None = None

        event_queue: asyncio.Queue[dict | None] = asyncio.Queue()
        stream_buf = SafeStreamBuffer(holdback_chars=20)
        streamed_any = False
        revoked = False

        def on_step(step: dict) -> None:
            event_queue.put_nowait({"type": "pipeline_step", "step": step})

        def on_chunk(delta: str, chunk_agent: str) -> bool:
            nonlocal streamed_any, revoked
            if revoked:
                return False
            safe_slice, blocked = stream_buf.push(delta)
            if blocked:
                revoked = True
                event_queue.put_nowait({"type": "revoke", "content": BLOCK_MSG, "agent": "system"})
                return False
            if safe_slice:
                streamed_any = True
                event_queue.put_nowait({"type": "chunk", "content": safe_slice, "agent": chunk_agent})
            return True

        async def run_orchestrator():
            try:
                with orchestrator.trace_scope(on_step=on_step, on_chunk=on_chunk) as trace_collector:
                    res = await orchestrator.handle_message(user_id, req.message, context)
                    return res, list(trace_collector), None
            except Exception as exc:
                return None, [], exc
            finally:
                event_queue.put_nowait(None)

        task = asyncio.create_task(run_orchestrator())

        # 实时消费 pipeline_step / chunk / revoke 事件，零攒批延迟
        while True:
            item = await event_queue.get()
            if item is None:
                break
            yield f"data: {json.dumps(item, ensure_ascii=False)}\n\n"

        result, request_pipeline, exc = await task

        if exc is not None:
            detail = str(exc).strip() or type(exc).__name__
            error_msg = f"处理消息时出现错误：{detail}"
            full_content = error_msg
            yield f"data: {json.dumps({'type': 'message', 'content': error_msg, 'agent': 'system'}, ensure_ascii=False)}\n\n"
        else:
            full_content = result.get("response", "处理完成")
            agent_name = result.get("agent", "orchestrator")
            was_streamed = bool((result.get("data") or {}).get("streamed"))

            if revoked:
                full_content = BLOCK_MSG
                agent_name = "system"
            elif was_streamed:
                tail, blocked = stream_buf.flush()
                if blocked:
                    full_content = BLOCK_MSG
                    agent_name = "system"
                    yield f"data: {json.dumps({'type': 'revoke', 'content': BLOCK_MSG, 'agent': 'system'}, ensure_ascii=False)}\n\n"
                elif tail:
                    yield f"data: {json.dumps({'type': 'chunk', 'content': tail, 'agent': agent_name}, ensure_ascii=False)}\n\n"
            elif result.get("type") == "answer":
                # 兼容非直通流式 answer 返回（如测试 mock），同样经过 SafeStreamBuffer 过滤
                answer_buf = SafeStreamBuffer(holdback_chars=20)
                chunk_size = 20
                blocked_answer = False
                for i in range(0, len(full_content), chunk_size):
                    safe_slice, blocked = answer_buf.push(full_content[i:i+chunk_size])
                    if blocked:
                        blocked_answer = True
                        full_content = BLOCK_MSG
                        agent_name = "system"
                        yield f"data: {json.dumps({'type': 'revoke', 'content': BLOCK_MSG, 'agent': 'system'}, ensure_ascii=False)}\n\n"
                        break
                    if safe_slice:
                        yield f"data: {json.dumps({'type': 'chunk', 'content': safe_slice, 'agent': agent_name}, ensure_ascii=False)}\n\n"
                if not blocked_answer:
                    tail, blocked = answer_buf.flush()
                    if blocked:
                        full_content = BLOCK_MSG
                        agent_name = "system"
                        yield f"data: {json.dumps({'type': 'revoke', 'content': BLOCK_MSG, 'agent': 'system'}, ensure_ascii=False)}\n\n"
                    elif tail:
                        yield f"data: {json.dumps({'type': 'chunk', 'content': tail, 'agent': agent_name}, ensure_ascii=False)}\n\n"
            else:
                ok_out, _ = check(full_content)
                if not ok_out:
                    full_content = BLOCK_MSG

                msg_data = {'type': 'message', 'content': full_content, 'agent': agent_name}
                if result.get("type") == "path_generated" and result.get("data"):
                    msg_data['path_data'] = result["data"]
                    extra_data = {"path_data": result["data"]}
                if result.get("type") == "resource_generated" and result.get("data"):
                    rd = result["data"]
                    revisions = rd.get("revisions") or []
                    resource = {
                        "id": f"res_{session_id}_{int(time.time())}",
                        "type": rd.get("resource_type", "document"),
                        "title": req.message[:50],
                        "content": rd.get("content", ""),
                        "metadata": rd.get("metadata") or {},
                        "review": rd.get("review"),
                        "debate": rd.get("debate"),
                        "revisions": revisions,
                        "pipeline": request_pipeline,
                    }
                    msg_data['resource'] = resource
                    extra_data = {"resource": resource}

                    res_extra = dict(rd.get("metadata") or {})
                    if rd.get("review") is not None:
                        res_extra["review"] = rd["review"]
                    if rd.get("debate") is not None:
                        res_extra["debate"] = rd["debate"]
                    if revisions:
                        res_extra["revisions"] = revisions
                    if request_pipeline:
                        res_extra["pipeline"] = request_pipeline
                    pending_resource = {
                        "resource_type": rd.get("resource_type", "document"),
                        "title": req.message[:50],
                        "content": rd.get("content", ""),
                        "extra_data": res_extra,
                    }
                if result.get("type") == "profile_update" and result.get("data"):
                    pending_profile_data = result["data"].get("profile_data", {})
                    msg_data['profile_updated'] = True
                yield f"data: {json.dumps(msg_data, ensure_ascii=False)}\n\n"

        # 阶段 C（后置短事务）：推理结束后新开毫秒级事务落库 AI 回复、资源与画像
        async with db_mod.async_session() as db:
            if pending_resource is not None:
                db.add(LearningResource(
                    user_id=user_id,
                    resource_type=pending_resource["resource_type"],
                    title=pending_resource["title"],
                    content=pending_resource["content"],
                    extra_data=pending_resource["extra_data"],
                ))
            if pending_profile_data is not None:
                await _save_profile_dimensions(user_id, pending_profile_data, db)
            db.add(ChatMessage(
                session_id=session_id,
                role="assistant",
                content=full_content,
                agent=agent_name,
                extra_data=extra_data,
            ))
            await db.commit()

        yield "data: [DONE]\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")


@router.get("/initial-questions")
async def get_initial_questions(
    current_user: User = Depends(get_current_user),
):
    """获取画像构建初始问题"""
    questions = await orchestrator.profile_agent.generate_initial_questions()
    return {"questions": questions}


@router.post("/hint")
async def get_hint(
    req: HintRequest,
    current_user: User = Depends(get_current_user),
):
    """获取分层提示（引导式教学）

    Batch 2.2 交互式逐层解锁：
    - 仅 level（无 mastery）→ generate_hints(level=level)：按需取前 level 层
    - 提供 mastery → generate_hints_adaptive：按掌握度决定给几层
      （与 level 同时提供时优先 mastery）
    """
    ok, _ = check(req.question)
    if not ok:
        raise HTTPException(status_code=400, detail=BLOCK_MSG)

    search_results = kb.search(req.question, top_k=3, domain_id=req.domain_id or None)
    kb_context = ""
    if search_results:
        kb_context = "\n\n".join(
            f"【参考：{r['source']} / {r['section_title']}】\n{r['content']}"
            for r in search_results
        )

    if req.mastery is not None:
        result = await orchestrator.tutor_agent.generate_hints_adaptive(
            req.question, kb_context, req.mastery
        )
    else:
        # mastery 缺失时的中性默认：0.7 → 2 层（consolidate，巩固练习）
        # 不走 0.5 → 3 层降维，避免无考试历史用户被误判为弱生
        result = await orchestrator.tutor_agent.generate_hints_adaptive(
            req.question, kb_context, 0.7
        )
    return result


@router.get("/sessions/{user_id}")
async def get_sessions(
    user_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取用户的对话会话列表"""
    if current_user.id != user_id and not current_user.is_admin:
        raise HTTPException(status_code=403, detail="无权访问")
    result = await db.execute(
        select(ChatSession)
        .where(ChatSession.user_id == user_id)
        .order_by(desc(ChatSession.updated_at))
    )
    sessions = result.scalars().all()
    return {
        "sessions": [
            {"id": s.id, "title": s.title, "created_at": _fmt_ts(s.created_at), "updated_at": _fmt_ts(s.updated_at)}
            for s in sessions
        ]
    }


@router.delete("/sessions/{session_id}")
async def delete_session(
    session_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """删除对话会话"""
    result = await db.execute(
        select(ChatSession).where(
            ChatSession.id == session_id,
            ChatSession.user_id == current_user.id,
        )
    )
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    await db.delete(session)
    return {"ok": True}


@router.get("/history/{user_id}")
async def get_chat_history(
    user_id: int,
    session_id: Optional[int] = None,
    limit: int = 50,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取对话历史"""
    if current_user.id != user_id and not current_user.is_admin:
        raise HTTPException(status_code=403, detail="无权访问")
    if session_id:
        result = await db.execute(
            select(ChatMessage)
            .where(ChatMessage.session_id == session_id)
            .order_by(ChatMessage.created_at)
            .limit(limit)
        )
        messages = result.scalars().all()
        return {
            "session_id": session_id,
            "messages": [
                {"id": m.id, "role": m.role, "content": m.content, "agent": m.agent, "created_at": _fmt_ts(m.created_at), "extra_data": m.extra_data}
                for m in messages
            ],
        }

    # 返回最近一个session的消息
    result = await db.execute(
        select(ChatSession)
        .where(ChatSession.user_id == user_id)
        .order_by(desc(ChatSession.updated_at))
        .limit(1)
    )
    session = result.scalar_one_or_none()
    if not session:
        return {"session_id": None, "messages": []}

    result = await db.execute(
        select(ChatMessage)
        .where(ChatMessage.session_id == session.id)
        .order_by(ChatMessage.created_at)
        .limit(limit)
    )
    messages = result.scalars().all()
    return {
        "session_id": session.id,
        "messages": [
            {"id": m.id, "role": m.role, "content": m.content, "agent": m.agent, "created_at": _fmt_ts(m.created_at), "extra_data": m.extra_data}
            for m in messages
        ],
    }
