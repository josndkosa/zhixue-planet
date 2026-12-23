"""对话API"""
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import Optional
import json

from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db import get_db
from app.models.user import User
from app.models.chat import ChatSession, ChatMessage
from app.models.profile import StudentProfile, ProfileDimension
from app.models.resource import LearningResource
from app.core.security import get_current_user
from app.agents.orchestrator import orchestrator
from app.services.knowledge_base import kb
from app.services.learning_stats import collect_learning_data
from app.services.profile_merge import merge_profile_dimensions
from app.core.safety import check, BLOCK_MSG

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


class ConnectionManager:
    def __init__(self):
        self.active_connections: dict[int, WebSocket] = {}

    async def connect(self, websocket: WebSocket, user_id: int):
        await websocket.accept()
        self.active_connections[user_id] = websocket

    def disconnect(self, user_id: int):
        if user_id in self.active_connections:
            del self.active_connections[user_id]

    async def send_message(self, user_id: int, message: dict):
        if user_id in self.active_connections:
            await self.active_connections[user_id].send_json(message)


manager = ConnectionManager()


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


async def _load_recent_messages_for_ws(
    session_id: int | None,
    user_id: int,
    db: AsyncSession,
    limit: int = 20,
) -> list[dict]:
    """WebSocket 用的会话上下文加载：有 session_id 用之，否则取最近一个"""
    target_id = session_id
    if target_id is None:
        result = await db.execute(
            select(ChatSession.id)
            .where(ChatSession.user_id == user_id)
            .order_by(desc(ChatSession.updated_at))
            .limit(1)
        )
        target_id = result.scalar_one_or_none()
    if target_id is None:
        return []
    return await _load_recent_messages(target_id, db, limit)


@router.post("/send")
async def send_message(
    req: SendMessageRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """发送消息（SSE流式响应）"""
    # 输入安全检查
    ok_input, _ = check(req.message)
    if not ok_input:
        async def reject():
            yield f"data: {json.dumps({'type': 'message', 'content': BLOCK_MSG, 'agent': 'system'}, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"
        return StreamingResponse(reject(), media_type="text/event-stream")

    session = await _get_or_create_session(current_user.id, req.session_id, req.message, db)

    # 保存用户消息
    user_msg = ChatMessage(session_id=session.id, role="user", content=req.message)
    db.add(user_msg)

    # 构建上下文
    context = await _build_orchestrator_context(current_user.id, db)
    recent = await _load_recent_messages(session.id, db)
    context["conversation"] = recent
    if req.context:
        context.update(req.context)

    async def generate():
        # 先发session信息
        yield f"data: {json.dumps({'type': 'session', 'session_id': session.id}, ensure_ascii=False)}\n\n"

        full_content = ""
        agent_name = "orchestrator"
        extra_data = None  # 保存到数据库的附加数据

        try:
            # 统一调用handle_message获取完整结果（含type、data等结构化字段）
            # 请求级 trace：并发时每条 SSE 轨迹只收集本请求事件，读取时不再混入其他请求。
            with orchestrator.trace_scope() as trace_collector:
                result = await orchestrator.handle_message(current_user.id, req.message, context)
                request_pipeline = list(trace_collector)
            full_content = result.get("response", "处理完成")
            agent_name = result.get("agent", "orchestrator")

            # 输出安全检查（必须在 yield 之前，确保违规内容不推到前端）
            ok_out, _ = check(full_content)
            if not ok_out:
                full_content = BLOCK_MSG

            # 学习问题走流式：逐chunk发送
            if result.get("type") == "answer":
                chunk_size = 20
                for i in range(0, len(full_content), chunk_size):
                    chunk = full_content[i:i+chunk_size]
                    yield f"data: {json.dumps({'type': 'chunk', 'content': chunk, 'agent': agent_name}, ensure_ascii=False)}\n\n"
            else:
                # 非流式：一次性返回
                msg_data = {'type': 'message', 'content': full_content, 'agent': agent_name}
                # 如果是路径规划，附带结构化数据供前端保存
                if result.get("type") == "path_generated" and result.get("data"):
                    msg_data['path_data'] = result["data"]
                    extra_data = {"path_data": result["data"]}
                # 如果是资源生成，附带资源内容并保存到数据库
                if result.get("type") == "resource_generated" and result.get("data"):
                    rd = result["data"]
                    resource = {
                        "id": f"res_{session.id}_{int(__import__('time').time())}",
                        "type": rd.get("resource_type", "document"),
                        "title": req.message[:50],
                        "content": rd.get("content", ""),
                        "metadata": rd.get("metadata") or {},            # 难度档位等元信息（前端徽章）
                        "review": rd.get("review"),                       # 终审裁决（前端渲染徽章）
                        "debate": rd.get("debate"),                       # 辩论记录（质疑条数等）
                        "pipeline": request_pipeline,
                    }
                    msg_data['resource'] = resource
                    extra_data = {"resource": resource}
                    # 保存到资源表
                    db.add(LearningResource(
                        user_id=current_user.id,
                        resource_type=rd.get("resource_type", "document"),
                        title=req.message[:50],
                        content=rd.get("content", ""),
                        extra_data=rd.get("metadata"),
                    ))
                # 如果是画像更新，自动保存到数据库
                if result.get("type") == "profile_update" and result.get("data"):
                    profile_data = result["data"].get("profile_data", {})
                    await _save_profile_dimensions(current_user.id, profile_data, db)
                    msg_data['profile_updated'] = True
                yield f"data: {json.dumps(msg_data, ensure_ascii=False)}\n\n"
        except Exception as e:
            detail = str(e).strip() or type(e).__name__
            error_msg = f"处理消息时出现错误：{detail}"
            full_content = error_msg
            yield f"data: {json.dumps({'type': 'message', 'content': error_msg, 'agent': 'system'}, ensure_ascii=False)}\n\n"

        # 保存AI回复（含附加数据）
        assistant_msg = ChatMessage(
            session_id=session.id,
            role="assistant",
            content=full_content,
            agent=agent_name,
            extra_data=extra_data,
        )
        db.add(assistant_msg)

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

    search_results = kb.search(req.question, top_k=3)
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


@router.websocket("/ws")
async def websocket_chat(websocket: WebSocket):
    """WebSocket 实时对话

    鉴权：客户端在 query 参数携带 token (`/api/chat/ws?token=xxx`)，
    否则拒绝连接并 1008 关闭。
    """
    from app.core.security import decode_access_token
    from app.models.user import User
    from app.db import async_session
    from sqlalchemy import select

    token = websocket.query_params.get("token", "")
    payload = decode_access_token(token) if token else None
    if not payload or not payload.get("sub"):
        await websocket.close(code=1008, reason="未授权")
        return
    try:
        user_id = int(payload["sub"])
    except (TypeError, ValueError):
        await websocket.close(code=1008, reason="无效的用户标识")
        return

    # 校验用户存在
    async with async_session() as db:
        result = await db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        if user is None:
            await websocket.close(code=1008, reason="用户不存在")
            return
        if not user.is_active:
            await websocket.close(code=1008, reason="账号已被禁用")
            return

    await manager.connect(websocket, user_id)
    try:
        while True:
            data = await websocket.receive_text()
            message = json.loads(data)
            content = message.get("content", "")

            ok, _ = check(content)
            if not ok:
                await manager.send_message(user_id, {"type": "message", "content": BLOCK_MSG, "agent": "system"})
                continue

            # 与 /send 一致：拉画像 + 历史 + 学习数据
            async with async_session() as db:
                context = await _build_orchestrator_context(user_id, db)
                recent = await _load_recent_messages_for_ws(message.get("session_id"), user_id, db)
                context["conversation"] = recent

            with orchestrator.trace_scope():
                result = await orchestrator.handle_message(user_id, content, context)

            reply = result.get("response", "")
            ok_out, _ = check(reply)
            if not ok_out:
                reply = BLOCK_MSG

            response = {
                "type": "message",
                "content": reply,
                "agent": result.get("agent", "orchestrator"),
            }
            await manager.send_message(user_id, response)

    except WebSocketDisconnect:
        manager.disconnect(user_id)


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
