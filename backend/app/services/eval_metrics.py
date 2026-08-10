"""评测指标计算（P0-9 spec §3 + P1-1 重定义）

三项指标：
- 幻觉率（hallucination_rate）：challenge risk=high 或 review reject 即算幻觉
- 适配率（adaptation_rate）：review fit_check 未标"不匹配/超出/过难/过浅"即适配
- 覆盖率（coverage_rate）：case.core_points 在生成 content 中**主题词命中**率
  （P1-1 重定义：用 TOPIC_KEYWORDS 同义词/变体匹配，不再硬 substring 整词）

输入 case 形状：
{
  "case_id": str,
  "core_points": list[str],
  "content": str,           # 生成资源内容（空字符串视为未生成）
  "debate": dict | None,    # challenge_agent 输出
  "review": dict,           # review_agent 输出
}
"""
from __future__ import annotations

# fit_check 项里出现以下关键词之一 → 判不适配（spec §3.2）
_UNFIT_KEYWORDS = ("不匹配", "超出", "过难", "过浅", "不适合")

# 主题词 → 同义词/变体表（P1-1 覆盖率重定义）
# 至少一个变体在 content 中出现即视为该 topic 被覆盖
# 涵盖 KB index.json 的 12 个 topics，含中英文、大小写、单复数
TOPIC_KEYWORDS: dict[str, tuple[str, ...]] = {
    "提示词结构": ("提示词", "prompt", "结构", "构成", "骨架"),
    "角色设定": ("角色", "设定", "role", "persona"),
    "约束生成": ("约束", "constraint", "限制"),
    "评测方法": ("评测", "评估", "evaluation", "metric", "指标"),
    "检索链路": ("检索", "召回", "链路", "retrieval", "搜索"),
    "分块策略": ("分块", "chunk", "切分", "分段"),
    "重排序": ("重排", "rerank", "排序", "re-rank"),
    "评估指标": ("指标", "metric", "评估", "evaluation", "评测"),
    "数据准备": ("数据", "data", "准备", "清洗", "预处理"),
    "LoRA 配置": ("lora", "LoRA", "低秩", "适配", "adapter", "配置"),
    "训练监控": ("训练", "训练监控", "监控", "loss", "日志", "tensorboard"),
    "评测与上线": ("评测", "上线", "部署", "deployment", "evaluat"),
}


def is_hallucinated(case: dict) -> bool:
    """spec §3.1：任一命中即判幻觉
    - debate.challenges 中存在 risk=high 的质疑
    - 或 review.status == "reject"
    """
    debate = case.get("debate") or {}
    for c in debate.get("challenges", []) or []:
        if str(c.get("risk", "")).lower() == "high":
            return True
    review = case.get("review") or {}
    return review.get("status") == "reject"


def is_fit_matched(case: dict) -> bool:
    """spec §3.2：fit_check 未标记难度不匹配即判适配"""
    review = case.get("review") or {}
    fit = (review.get("report") or {}).get("fit_check") or []
    if not fit:
        return True
    for item in fit:
        # fit_check 项可能是 dict（{issue, severity}）或 str
        text = ""
        if isinstance(item, dict):
            text = " ".join(str(v) for v in item.values())
        else:
            text = str(item)
        for kw in _UNFIT_KEYWORDS:
            if kw in text:
                return False
    return True


def _topic_match(content: str, topic: str) -> bool:
    """P1-1 覆盖判定：topic 的任意变体在 content 中出现即覆盖"""
    keywords = TOPIC_KEYWORDS.get(topic)
    if keywords:
        content_lower = content.lower()
        return any(kw.lower() in content_lower for kw in keywords)
    # 未知 topic → fallback 到 substring 匹配（向后兼容）
    return topic in content


def compute_coverage(content: str, core_points: list[str]) -> float:
    """P1-1 重定义：core_points 按 TOPIC_KEYWORDS 同义词匹配
    - 边界：空 content 或空 core_points → 0
    - 未知 topic fallback 到 substring（向后兼容）
    """
    if not content or not core_points:
        return 0.0
    hits = sum(1 for p in core_points if p and _topic_match(content, p))
    return hits / len(core_points)


def aggregate_metrics(cases: list[dict]) -> dict:
    """汇总三项指标
    返回 dict：n_total / n_hallucinated / n_unfit / hallucination_rate /
            adaptation_rate / coverage_rate
    """
    n_total = len(cases)
    if n_total == 0:
        return {
            "n_total": 0,
            "n_hallucinated": 0,
            "n_unfit": 0,
            "hallucination_rate": 0.0,
            "adaptation_rate": 0.0,
            "coverage_rate": 0.0,
        }
    n_hallucinated = sum(1 for c in cases if is_hallucinated(c))
    n_unfit = sum(1 for c in cases if not is_fit_matched(c))
    coverages = [compute_coverage(c.get("content", ""), c.get("core_points", [])) for c in cases]
    coverage_rate = sum(coverages) / n_total
    return {
        "n_total": n_total,
        "n_hallucinated": n_hallucinated,
        "n_unfit": n_unfit,
        "hallucination_rate": n_hallucinated / n_total,
        "adaptation_rate": (n_total - n_unfit) / n_total,
        "coverage_rate": coverage_rate,
    }
