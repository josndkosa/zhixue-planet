"""全链路深度健康检查与生产运维观测 API（/api/health/full）。"""
from __future__ import annotations

import asyncio
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy import text

from app import config as app_config
from app.core.security import get_optional_user
from app.db import async_session
from app.models.user import User
from app.services.code_sandbox import code_sandbox
from app.services.knowledge_base import kb
from app.services.observability import observability
from app.services.xinghuo import xinghuo_service

router = APIRouter()

# 项目根目录定位：backend/app/api/health.py -> parents[3] == 项目代码/
PROJECT_ROOT = Path(__file__).resolve().parents[3]
MEDIAPIPE_PUBLIC_DIR = PROJECT_ROOT / "frontend" / "public" / "mediapipe"


async def _probe_database() -> dict:
    db_url = str(getattr(app_config, "DATABASE_URL", "") or "")
    engine_type = "postgresql" if db_url.startswith("postgres") else "sqlite"
    t0 = time.perf_counter()
    try:
        async with async_session() as session:
            await session.execute(text("SELECT 1"))
        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        return {
            "status": "healthy",
            "engine": engine_type,
            "latency_ms": latency_ms,
        }
    except Exception as exc:
        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        return {
            "status": "unhealthy",
            "engine": engine_type,
            "latency_ms": latency_ms,
            "detail": str(exc)[:200],
        }


async def _probe_knowledge_base() -> dict:
    try:
        all_domains = kb.list_domains(include_draft=True)
        published = [d for d in all_domains if d.get("status") == "published"]
        drafts = [d for d in all_domains if d.get("status") != "published"]
        total_chunks = sum(int(d.get("chunk_count") or 0) for d in published)
        vector_domains = sum(1 for d in published if d.get("has_vectors"))
        hybrid_cfg = bool(
            (getattr(app_config, "EMBEDDING_API_KEY", "") or "").strip()
            and (getattr(app_config, "EMBEDDING_MODEL", "") or "").strip()
            and (getattr(app_config, "EMBEDDING_BASE_URL", "") or "").strip()
        )
        return {
            "status": "healthy" if published else "degraded",
            "published_domains": len(published),
            "draft_domains": len(drafts),
            "total_chunks": total_chunks,
            "vector_enabled_domains": vector_domains,
            "hybrid_rag_configured": hybrid_cfg,
            "retrieval_mode": "hybrid_rrf" if (hybrid_cfg and vector_domains > 0) else "bm25_fallback",
        }
    except Exception as exc:
        return {
            "status": "unhealthy",
            "published_domains": 0,
            "draft_domains": 0,
            "total_chunks": 0,
            "vector_enabled_domains": 0,
            "hybrid_rag_configured": False,
            "detail": str(exc)[:200],
        }


async def _probe_llm() -> dict:
    main_url, main_key, main_model = xinghuo_service.resolve_endpoint("main")
    fast_url, fast_key, fast_model = xinghuo_service.resolve_endpoint("fast")
    main_ready = bool((main_key or "").strip())
    fast_ready = bool((fast_key or "").strip())
    snap = observability.snapshot()["llm"]

    if not main_ready:
        status = "degraded"
    elif snap["total_calls"] >= 3 and snap["error_rate_pct"] >= 50.0:
        status = "degraded"
    else:
        status = "healthy"

    return {
        "status": status,
        "main_model": {
            "name": main_model or "unset",
            "configured": main_ready,
            "endpoint_configured": bool((main_url or "").strip()),
        },
        "fast_model": {
            "name": fast_model or "unset",
            "configured": fast_ready,
            "endpoint_configured": bool((fast_url or "").strip()),
            "independent_tier": bool(getattr(xinghuo_service, "fast_model", None)),
        },
        "recent_error_rate_pct": snap["error_rate_pct"],
        "last_status": snap["tiers"]["main"]["last_status"],
    }


async def _probe_mediapipe() -> dict:
    expected = [
        MEDIAPIPE_PUBLIC_DIR / "wasm" / "vision_wasm_internal.wasm",
        MEDIAPIPE_PUBLIC_DIR / "models" / "pose_landmarker_lite.task",
        MEDIAPIPE_PUBLIC_DIR / "models" / "face_landmarker.task",
    ]
    present = [p.name for p in expected if p.exists() and p.stat().st_size > 0]
    wasm_dir = MEDIAPIPE_PUBLIC_DIR / "wasm"
    wasm_ready = wasm_dir.exists() and any(wasm_dir.glob("*.wasm"))
    local_ready = wasm_ready and len(present) == len(expected)
    return {
        "status": "healthy" if local_ready else "degraded",
        "local_ready": local_ready,
        "wasm_ready": wasm_ready,
        "files_present": len(present),
        "files_expected": len(expected),
        "present_files": present,
        "detail": (
            "本地同源 MediaPipe WASM 与模型文件齐全"
            if local_ready
            else "部分本地模型文件未放置，前端将按优雅降级策略回退官方源或标记不可用"
        ),
    }


def _aggregate_overall_status(components: dict[str, dict]) -> str:
    statuses = [str(c.get("status", "degraded")) for c in components.values()]
    # 数据库故障直接判 unhealthy；其余可选/可降级组件异常判 degraded
    if components.get("database", {}).get("status") == "unhealthy":
        return "unhealthy"
    if any(s == "unhealthy" for s in statuses):
        return "unhealthy"
    if any(s != "healthy" for s in statuses):
        return "degraded"
    return "healthy"


@router.get("/health/full")
async def get_full_health(
    current_user: Optional[User] = Depends(get_optional_user),
):
    """全链路五维健康检查。

    - 基础存活状态与各子系统状态灯对所有访客公开（便于容器探针与监控）；
    - 数据库耗时、大小模型配额与 Token/P50/P95 遥测明细仅向管理员返回。
    """
    db_res, kb_res, llm_res, sb_res, mp_res = await asyncio.gather(
        _probe_database(),
        _probe_knowledge_base(),
        _probe_llm(),
        code_sandbox.probe_health(),
        _probe_mediapipe(),
    )

    components = {
        "database": db_res,
        "knowledge_base": kb_res,
        "llm": llm_res,
        "code_sandbox": sb_res,
        "mediapipe_assets": mp_res,
    }
    overall = _aggregate_overall_status(components)
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    is_admin = bool(current_user and getattr(current_user, "is_admin", False))
    if not is_admin:
        # 匿名与普通用户仅返回状态灯，不泄漏内部耗时/Token/配置细节
        return {
            "status": overall,
            "timestamp": now_iso,
            "detailed": False,
            "checks": {
                k: {"status": v.get("status", "degraded")}
                for k, v in components.items()
            },
        }

    return {
        "status": overall,
        "timestamp": now_iso,
        "detailed": True,
        "checks": components,
        "telemetry": observability.snapshot(),
    }
