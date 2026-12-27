"""公网分级滑动窗口速率限制器（防刷爆大模型 API 额度）。"""
from collections import deque
import os
import time
from fastapi import Depends, HTTPException, Request

from app.core.security import get_current_user
from app.models.user import User


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _env_int(name: str, default: int, minimum: int = 1) -> int:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        return max(minimum, int(raw))
    except ValueError:
        return default


def get_client_ip(request: Request) -> str:
    """提取客户端真实 IP（优先反向代理转发头）。"""
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        first = forwarded.split(",")[0].strip()
        if first:
            return first
    real_ip = request.headers.get("x-real-ip", "").strip()
    if real_ip:
        return real_ip
    return request.client.host if request.client and request.client.host else "unknown"


class SlidingWindowRateLimiter:
    """纯内存滑动窗口限流器（按 key + 窗口秒数统计请求时间戳）。"""

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = {}

    def reset(self) -> None:
        """清空所有限流计数（测试与运维热重置用）。"""
        self._buckets.clear()

    def check(
        self,
        key: str,
        *,
        limit: int,
        window_seconds: int,
        now: float | None = None,
    ) -> tuple[bool, int]:
        """检查是否允许请求。

        返回: (allowed, retry_after_seconds)
        """
        current = time.monotonic() if now is None else now
        cutoff = current - window_seconds
        bucket = self._buckets.setdefault(key, deque())

        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

        if len(bucket) >= limit:
            retry_after = max(1, int(window_seconds - (current - bucket[0])) + 1)
            return False, retry_after

        bucket.append(current)
        return True, 0

    def enforce_for_request(
        self,
        request: Request,
        user: User | None = None,
        bucket_prefix: str = "llm",
    ) -> None:
        """结合环境变量与用户角色（管理员高配额 / 普通用户 / 匿名 IP）执行限流。"""
        if not _env_bool("RATE_LIMIT_ENABLED", True):
            return

        window_seconds = _env_int("RATE_LIMIT_WINDOW_SECONDS", 60)
        if user is not None:
            if getattr(user, "is_admin", False):
                limit = _env_int("RATE_LIMIT_ADMIN_PER_WINDOW", 120)
                key = f"{bucket_prefix}:admin:{user.id}"
            else:
                limit = _env_int("RATE_LIMIT_USER_PER_WINDOW", 20)
                key = f"{bucket_prefix}:user:{user.id}"
        else:
            limit = _env_int("RATE_LIMIT_IP_PER_WINDOW", 30)
            key = f"{bucket_prefix}:ip:{get_client_ip(request)}"

        allowed, retry_after = self.check(key, limit=limit, window_seconds=window_seconds)
        if not allowed:
            raise HTTPException(
                status_code=429,
                detail=f"请求过于频繁，已触发 AI 生成限流保护，请在 {retry_after} 秒后重试。",
                headers={"Retry-After": str(retry_after)},
            )


rate_limiter = SlidingWindowRateLimiter()


async def check_llm_rate_limit(
    request: Request,
    current_user: User = Depends(get_current_user),
) -> None:
    """高消耗 LLM 生成接口的 FastAPI 依赖限流器。"""
    rate_limiter.enforce_for_request(request, user=current_user, bucket_prefix="llm")


async def check_sandbox_rate_limit(
    request: Request,
    current_user: User = Depends(get_current_user),
) -> None:
    """代码沙箱执行接口独立严格限流（默认普通用户 10 次/分钟，管理员 60 次/分钟）。"""
    if not _env_bool("RATE_LIMIT_ENABLED", True):
        return
    if getattr(current_user, "is_admin", False):
        limit = _env_int("SANDBOX_ADMIN_RATE_LIMIT_PER_MINUTE", 60)
        key = f"sandbox:admin:{current_user.id}"
    else:
        limit = _env_int("SANDBOX_RATE_LIMIT_PER_MINUTE", 10)
        key = f"sandbox:user:{current_user.id}"

    allowed, retry_after = rate_limiter.check(key, limit=limit, window_seconds=60)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=f"代码沙箱运行过于频繁（限制 {limit} 次/分钟），请在 {retry_after} 秒后重试。",
            headers={"Retry-After": str(retry_after)},
        )
