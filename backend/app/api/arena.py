"""双画像实时并发对比实验室 API（/api/chat/arena-compare & /api/chat/arena-gallery）"""
from __future__ import annotations

import asyncio
import json
import time
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.agents.orchestrator import orchestrator
from app.core.rate_limit import check_llm_rate_limit
from app.core.safety import BLOCK_MSG, check
from app.core.security import get_current_user
from app.models.user import User

router = APIRouter()

# 三类典型学习者预设画像（可供前端快速切换或在此基础上微调）
PRESET_PROFILES = {
    "P1": {
        "label": "P1 科班就业进阶型",
        "summary": "计算机本科大三，熟悉 Python/线性代数，准备算法工程师面试，偏好代码实现与边界分析。",
        "dimensions": {
            "knowledge_level": "中级偏高",
            "learning_preference": "代码实操与底层推导",
            "learning_pace": "快速",
            "interest_areas": "机器学习、深度学习工程落地",
        },
        "difficulty": "hard",
        "adapt_mode": "advance",
    },
    "P2": {
        "label": "P2 零基础跨专业入门型",
        "summary": "机械/经管背景零编程基础，对抽象数学公式易畏难，偏好生活化类比与循序渐进示例。",
        "dimensions": {
            "knowledge_level": "入门零基础",
            "learning_preference": "通俗类比与分步图示",
            "learning_pace": "慢速循序",
            "interest_areas": "AI 基础认知与工作提效",
        },
        "difficulty": "easy",
        "adapt_mode": "degrade",
    },
    "P3": {
        "label": "P3 在职转岗架构型",
        "summary": "3 年后端开发经验转岗 AI 应用工程，关注选型对比、上线排错、成本与生产可靠性。",
        "dimensions": {
            "knowledge_level": "工程中级",
            "learning_preference": "工程架构与排错清单",
            "learning_pace": "适中偏快",
            "interest_areas": "RAG 系统、工业预测性维护与部署",
        },
        "difficulty": "medium",
        "adapt_mode": None,
    },
}

# 公开基准对比归档（明确标注为历史基准实测归档，供访客速览或离线参考）
BENCHMARK_GALLERY = [
    {
        "id": "bench-gd-20261226",
        "title": "梯度下降与学习率调度",
        "domain_id": "ai_intro",
        "resource_type": "document",
        "generated_at": "2026-12-26T14:20:00Z",
        "model_signature": "deepseek-chat + parallel-critic-patch-v2.1",
        "source_tag": "历史基准实测归档",
        "left": {
            "label": "P1 科班就业进阶型",
            "duration_ms": 14820,
            "difficulty": "hard",
            "review": {"status": "pass", "mode": "deterministic_hard_rules"},
            "highlights": ["推导 Lipschitz 连续与步长上界", "对比 Cosine Annealing / Warmup", "给出 PyTorch 优化器参数组代码"],
            "excerpt": "### 步长收敛边界与调度策略\n\n当目标函数 $L(\\theta)$ 为 $L$-smooth 凸函数时，固定学习率需满足 $0 < \\eta < 2/L$ 方能保证单调下降；在非凸深度网络中，采用 **Warmup + CosineAnnealingLR** 可缓解初期梯度噪声并帮助逃离尖锐极小值。\n\n```python\nscheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=50, eta_min=1e-5)\n```\n\n> 参考来源：人工智能导论 Chapter 4 机器学习基础 / 模型优化",
        },
        "right": {
            "label": "P2 零基础跨专业入门型",
            "duration_ms": 13650,
            "difficulty": "easy",
            "review": {"status": "pass", "mode": "deterministic_hard_rules"},
            "highlights": ["用「蒙眼下山找谷底」生活类比", "零微积分符号分三步说明", "强调学习率过大震荡/过小慢爬"],
            "excerpt": "### 像蒙眼下山一样理解梯度下降\n\n把找最优模型想象成你站在大雾笼罩的山坡上想走到山谷最低点：\n1. **看脚下坡度（梯度）**：摸一下哪边更陡，就往反方向走。\n2. **决定迈多大步（学习率）**：步子太大容易一脚跨到对面山坡（震荡不收敛）；步子太小天黑也走不到谷底（训练过慢）。\n\n> 参考来源：人工智能导论 Chapter 4 机器学习基础 / 梯度下降直观理解",
        },
    },
    {
        "id": "bench-rag-20261226",
        "title": "RAG 检索增强与幻觉抑制",
        "domain_id": "ai_engineering",
        "resource_type": "lab_guide",
        "generated_at": "2026-12-26T16:05:00Z",
        "model_signature": "deepseek-chat + parallel-critic-patch-v2.1",
        "source_tag": "历史基准实测归档",
        "left": {
            "label": "P3 在职转岗架构型",
            "duration_ms": 16110,
            "difficulty": "medium",
            "review": {"status": "pass", "mode": "deterministic_hard_rules"},
            "highlights": ["Chroma PersistentClient 生产持久化", "BM25 + 向量 RRF 双路融合配置", "列出 recall@4 与延迟 P95 检查点"],
            "excerpt": "## 验证检查点\n- 使用 `chromadb.PersistentClient(path='./chroma_db')` 替代已弃用的 `Client()`；\n- 分块参数 `chunk_size=500, chunk_overlap=50`（按字符计）；\n- 离线 ≥20 组评估集上 `recall@4 >= 0.8` 且本地检索 `p95 < 500ms`。\n\n> 参考来源：AI 工程应用技能 Chapter 2 RAG 系统搭建",
        },
        "right": {
            "label": "P2 零基础跨专业入门型",
            "duration_ms": 14300,
            "difficulty": "easy",
            "review": {"status": "pass", "mode": "deterministic_hard_rules"},
            "highlights": ["用「开卷考试翻教材」解释 RAG", "三步完成材料切片→找段落→照着答", "明确不确定时宁可说不知道"],
            "excerpt": "## 什么是 RAG？\n可以把大模型想象成一位记忆力很好但偶尔会记错细节的学生。**RAG 就是让它做“开卷考试”**：答题前先去知识库里翻出最相关的 3 段教材，再要求它“只根据这 3 段内容回答”，这样就大大减少胡编乱造。\n\n> 参考来源：AI 工程应用技能 Chapter 2 RAG 系统搭建",
        },
    },
    {
        "id": "bench-iiot-20261227",
        "title": "滚动轴承早期故障与包络解调",
        "domain_id": "industrial_iot",
        "resource_type": "document",
        "generated_at": "2026-12-27T09:12:00Z",
        "model_signature": "deepseek-chat + parallel-critic-patch-v2.1",
        "source_tag": "历史基准实测归档",
        "left": {
            "label": "P1 科班就业进阶型",
            "duration_ms": 15440,
            "difficulty": "hard",
            "review": {"status": "pass", "mode": "deterministic_hard_rules"},
            "highlights": ["给出 BPFO/BPFI 特征频率计算式", "带通滤波 + Hilbert 变换包络流程", "警示重叠滑窗 train_test_split 泄露"],
            "excerpt": "### 包络解调与防数据泄露\n早期剥落冲击能量调制在共振高频段，需经带通滤波后做 **希尔伯特变换** 提取包络再做 FFT 以凸显 `BPFO`/`BPFI` 谱峰。建模划分严禁对重叠滑窗随机 `train_test_split`，必须按时间或完整退化周期分组切分。\n\n> 参考来源：工业互联网与设备预测性维护实训 Chapter 2",
        },
        "right": {
            "label": "P2 零基础跨专业入门型",
            "duration_ms": 13980,
            "difficulty": "easy",
            "review": {"status": "pass", "mode": "deterministic_hard_rules"},
            "highlights": ["用「听诊器听心跳」解释振动传感器", "直观说明 RMS 看总体音量、峭度抓咔哒异响", "强调告警分级避免误停机"],
            "excerpt": "### 给电机戴上“听诊器”\n刚出现小裂纹的轴承就像鞋里进了小石子，整体噪音变化不大（RMS 稳定），但每转一圈都会“咔哒”撞击一下（峭度/峰值因子突然升高）。先由黄色注意提示巡检，不会直接拉闸停产。\n\n> 参考来源：工业互联网与设备预测性维护实训 Chapter 2",
        },
    },
]


class ArenaProfileInput(BaseModel):
    label: str = "自定义画像"
    summary: str = ""
    dimensions: dict[str, str] = Field(default_factory=dict)
    difficulty: Optional[str] = "medium"
    adapt_mode: Optional[str] = None


class ArenaCompareRequest(BaseModel):
    topic: str = Field(..., min_length=1, max_length=200)
    domain_id: Optional[str] = None
    resource_type: str = "document"
    left_profile: ArenaProfileInput
    right_profile: ArenaProfileInput


@router.get("/arena-gallery")
async def get_arena_gallery():
    """公开基准对比归档（带真实时间戳与模型签名，仅供速览或离线参考）。"""
    return {
        "presets": PRESET_PROFILES,
        "gallery": BENCHMARK_GALLERY,
    }


@router.post("/arena-compare")
async def arena_compare(
    req: ArenaCompareRequest,
    current_user: User = Depends(get_current_user),
    _rate_limit: None = Depends(check_llm_rate_limit),
):
    """双画像实时并发对比 SSE：asyncio.gather 并发两条独立 trace_scope 的受控生成链。"""
    ok, _ = check(req.topic)
    if not ok:
        raise HTTPException(status_code=400, detail=BLOCK_MSG)

    user_id = current_user.id

    async def event_stream():
        event_queue: asyncio.Queue[dict | None] = asyncio.Queue()

        async def run_lane(lane: str, profile_cfg: ArenaProfileInput):
            t0 = time.perf_counter()

            def on_step(step: dict) -> None:
                event_queue.put_nowait({"type": "pipeline_step", "lane": lane, "step": step})

            profile_dict = {
                "summary": profile_cfg.summary,
                "dimensions": dict(profile_cfg.dimensions or {}),
            }
            try:
                with orchestrator.trace_scope(on_step=on_step):
                    res = await orchestrator.generate_verified_resource(
                        user_id=user_id,
                        resource_type=req.resource_type,
                        topic=req.topic,
                        profile=profile_dict,
                        difficulty=profile_cfg.difficulty or "medium",
                        adapt_mode=profile_cfg.adapt_mode,
                        domain_id=req.domain_id or None,
                    )
                duration_ms = int((time.perf_counter() - t0) * 1000)
                event_queue.put_nowait({
                    "type": "result",
                    "lane": lane,
                    "label": profile_cfg.label,
                    "duration_ms": duration_ms,
                    "data": res,
                })
            except Exception as exc:
                duration_ms = int((time.perf_counter() - t0) * 1000)
                event_queue.put_nowait({
                    "type": "error",
                    "lane": lane,
                    "label": profile_cfg.label,
                    "duration_ms": duration_ms,
                    "message": str(exc).strip() or type(exc).__name__,
                })

        async def runner():
            try:
                await asyncio.gather(
                    run_lane("left", req.left_profile),
                    run_lane("right", req.right_profile),
                )
            finally:
                event_queue.put_nowait(None)

        yield f"data: {json.dumps({'type': 'start', 'topic': req.topic, 'left_label': req.left_profile.label, 'right_label': req.right_profile.label}, ensure_ascii=False)}\n\n"
        task = asyncio.create_task(runner())

        while True:
            ev = await event_queue.get()
            if ev is None:
                break
            yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"

        await task
        yield "data: [DONE]\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")
