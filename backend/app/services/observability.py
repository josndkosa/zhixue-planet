"""轻量级全链路可观测性指标采集器（内存环形缓冲区，线程安全）。"""
from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
from threading import Lock
from typing import Literal, Optional


def compute_percentile(values: list[float], pct: float) -> float:
    """计算百分位值（P50/P95 等），空列表返回 0.0。"""
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(float(ordered[0]), 2)
    rank = (max(0.0, min(100.0, pct)) / 100.0) * (len(ordered) - 1)
    low = int(rank)
    high = min(low + 1, len(ordered) - 1)
    frac = rank - low
    val = ordered[low] + (ordered[high] - ordered[low]) * frac
    return round(float(val), 2)


class _TierStats:
    def __init__(self, maxlen: int = 500) -> None:
        self.maxlen = maxlen
        self.reset()

    def reset(self) -> None:
        self.call_count: int = 0
        self.error_count: int = 0
        self.fallback_count: int = 0
        self.prompt_tokens: int = 0
        self.completion_tokens: int = 0
        self.total_tokens: int = 0
        self.durations_ms: deque[float] = deque(maxlen=self.maxlen)
        self.last_call_at: Optional[str] = None
        self.last_status: str = "idle"
        self.last_error: str = ""
        self.last_model: str = ""

    def record(
        self,
        *,
        duration_ms: float,
        model: str = "",
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        total_tokens: int = 0,
        status: str = "ok",
        error: str = "",
        was_fallback: bool = False,
    ) -> None:
        self.call_count += 1
        if status != "ok":
            self.error_count += 1
        if was_fallback:
            self.fallback_count += 1
        pt = max(0, int(prompt_tokens or 0))
        ct = max(0, int(completion_tokens or 0))
        tt = max(0, int(total_tokens or 0))
        if tt == 0 and (pt or ct):
            tt = pt + ct
        self.prompt_tokens += pt
        self.completion_tokens += ct
        self.total_tokens += tt
        self.durations_ms.append(max(0.0, float(duration_ms)))
        self.last_call_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.last_status = status
        self.last_error = str(error)[:200] if error else ""
        if model:
            self.last_model = model

    def snapshot(self) -> dict:
        samples = list(self.durations_ms)
        avg_ms = round(sum(samples) / len(samples), 2) if samples else 0.0
        err_rate = round(self.error_count / self.call_count * 100.0, 2) if self.call_count else 0.0
        return {
            "call_count": self.call_count,
            "error_count": self.error_count,
            "error_rate_pct": err_rate,
            "fallback_count": self.fallback_count,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "avg_ms": avg_ms,
            "p50_ms": compute_percentile(samples, 50),
            "p95_ms": compute_percentile(samples, 95),
            "recent_samples": len(samples),
            "last_call_at": self.last_call_at,
            "last_status": self.last_status,
            "last_error": self.last_error,
            "last_model": self.last_model,
        }


class ObservabilityStore:
    """汇总大小模型调用耗时/Token、Surgical Patch 命中率与代码沙箱执行统计。"""

    def __init__(self, maxlen: int = 500) -> None:
        self._lock = Lock()
        self._maxlen = maxlen
        self._tiers: dict[str, _TierStats] = {
            "main": _TierStats(maxlen=maxlen),
            "fast": _TierStats(maxlen=maxlen),
        }
        self._patch_attempted: int = 0
        self._patch_succeeded: int = 0
        self._patch_fallback: int = 0
        self._sandbox_counts: dict[str, int] = {
            "total": 0,
            "ok": 0,
            "blocked": 0,
            "timeout": 0,
            "error": 0,
            "sandbox_unavailable": 0,
        }
        self._sandbox_durations_ms: deque[float] = deque(maxlen=maxlen)

    def reset(self) -> None:
        with self._lock:
            for stats in self._tiers.values():
                stats.reset()
            self._patch_attempted = 0
            self._patch_succeeded = 0
            self._patch_fallback = 0
            for k in self._sandbox_counts:
                self._sandbox_counts[k] = 0
            self._sandbox_durations_ms.clear()

    def record_llm_call(
        self,
        *,
        tier: str = "main",
        model: str = "",
        duration_ms: float = 0.0,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        total_tokens: int = 0,
        status: str = "ok",
        error: str = "",
        was_fallback: bool = False,
    ) -> None:
        key: Literal["main", "fast"] = "fast" if tier == "fast" else "main"
        with self._lock:
            self._tiers[key].record(
                duration_ms=duration_ms,
                model=model,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                status=status,
                error=error,
                was_fallback=was_fallback,
            )

    def record_patch_attempt(self, *, succeeded: bool) -> None:
        with self._lock:
            self._patch_attempted += 1
            if succeeded:
                self._patch_succeeded += 1
            else:
                self._patch_fallback += 1

    def record_sandbox_run(self, status: str, duration_ms: float = 0.0) -> None:
        with self._lock:
            self._sandbox_counts["total"] += 1
            if status in self._sandbox_counts:
                self._sandbox_counts[status] += 1
            else:
                self._sandbox_counts["error"] += 1
            if status in ("ok", "timeout", "error"):
                self._sandbox_durations_ms.append(max(0.0, float(duration_ms)))

    def snapshot(self) -> dict:
        with self._lock:
            main_snap = self._tiers["main"].snapshot()
            fast_snap = self._tiers["fast"].snapshot()
            total_calls = main_snap["call_count"] + fast_snap["call_count"]
            total_errors = main_snap["error_count"] + fast_snap["error_count"]
            total_tokens = main_snap["total_tokens"] + fast_snap["total_tokens"]
            all_durations = list(self._tiers["main"].durations_ms) + list(self._tiers["fast"].durations_ms)

            hit_rate_pct = (
                round(self._patch_succeeded / self._patch_attempted * 100.0, 2)
                if self._patch_attempted
                else None
            )
            sb_samples = list(self._sandbox_durations_ms)

            return {
                "llm": {
                    "total_calls": total_calls,
                    "total_errors": total_errors,
                    "error_rate_pct": round(total_errors / total_calls * 100.0, 2) if total_calls else 0.0,
                    "total_tokens": total_tokens,
                    "total_prompt_tokens": main_snap["prompt_tokens"] + fast_snap["prompt_tokens"],
                    "total_completion_tokens": main_snap["completion_tokens"] + fast_snap["completion_tokens"],
                    "p50_ms": compute_percentile(all_durations, 50),
                    "p95_ms": compute_percentile(all_durations, 95),
                    "tiers": {
                        "main": main_snap,
                        "fast": fast_snap,
                    },
                },
                "surgical_patch": {
                    "attempted": self._patch_attempted,
                    "succeeded": self._patch_succeeded,
                    "fallback_full_rewrite": self._patch_fallback,
                    "hit_rate_pct": hit_rate_pct,
                },
                "sandbox": {
                    **self._sandbox_counts,
                    "p50_ms": compute_percentile(sb_samples, 50),
                    "p95_ms": compute_percentile(sb_samples, 95),
                },
            }


observability = ObservabilityStore()
