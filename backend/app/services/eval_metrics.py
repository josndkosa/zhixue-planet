"""评测指标计算（P0-9 spec §3 + P1-1 重定义）

三项指标：
- 幻觉率（hallucination_rate）：**false content shipped** = 内容出库（pass）+
  high 质疑被 LLM 接受（verdict=accepted）。reject/degrade 不算
  （review 抓到了，问题内容不会到用户手里）。
- 适配率（adaptation_rate）：review fit_check 未标"不匹配/超出/过难/过浅"即适配
  （v3.1 修正：关键词出现在否定语境不计，如"未…超出"——review 实判适配时不再误伤）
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

import math
import statistics

# fit_check 项里出现以下关键词之一 → 判不适配（spec §3.2）
_UNFIT_KEYWORDS = ("不匹配", "超出", "过难", "过浅", "不适合")

# v3.1 否定语境修正：关键词若出现在否定语境（如"未…超出"/"未发现…不匹配"），不算不适配。
# 真实误伤案例（v3 run1 + 复跑）：
#   - "内容未过度简化或超出目标学生认知范围，学情适配良好"（review 判 pass）
#   - "未发现难度不匹配或表述过深/过浅的问题"（review 判 pass）
# —— review 明判适配，但关键词裸匹配把整条判成不适配（测量误差）。
# 对全部关键词做否定扫描：关键词自身的首字"不"（如"不匹配"）位于关键词位置、
# 不在扫描区间内，不会自噬误放行（如"不适合零基础"仍判不适配）。
_NEG_MARKS = ("没有", "不会", "并不", "并无", "避免", "不再", "未")
_CLAUSE_SEP = "。！？；，、"


def _is_negated(text: str, pos: int) -> bool:
    """关键词位置之前、同一分句内（上一个标点之后）是否有否定词"""
    head = text[:pos]
    cut = max(head.rfind(c) for c in _CLAUSE_SEP)
    seg = head[cut + 1:]
    for m in _NEG_MARKS:
        idx = seg.find(m)
        if idx == -1:
            continue
        # "未"出现在"未来"等词中不算否定
        if m == "未" and seg[idx + 1:].startswith("来"):
            continue
        return True
    return False


def _has_unnegated_keyword(text: str, kw: str) -> bool:
    """text 中 kw 是否存在至少一处非否定语境的出现"""
    pos = 0
    while True:
        idx = text.find(kw, pos)
        if idx == -1:
            return False
        if not _is_negated(text, idx):
            return True
        pos = idx + len(kw)

# P1-1：review 状态常量（用于 is_hallucinated 区分）
STATUS_REJECT = "reject"
STATUS_DEGRADE = "degrade"
STATUS_PASS = "pass"

# 主题词 → 同义词/变体表（P1-1 覆盖率重定义）
# 至少一个变体在 content 中出现即视为该 topic 被覆盖
# 涵盖 KB index.json 的 12 个 topics + P1-2 抽取的核心概念术语
TOPIC_KEYWORDS: dict[str, tuple[str, ...]] = {
    # 旧 topics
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
    # P1-2：chapter_1 核心概念
    "system prompt": ("system prompt", "系统提示", "系统提示词", "角色设定"),
    "few-shot": ("few-shot", "few shot", "少样本", "少样本学习", "示例"),
    "温度": ("温度", "temperature", "temperature 参数", "采样温度", "temperature参数"),
    # P1-2：chapter_2 核心概念
    "检索增强生成": ("检索增强生成", "RAG", "rag", "Retrieval-Augmented Generation"),
    "分块": ("分块", "chunking", "切块", "文档切片", "chunk"),
    "嵌入": ("嵌入", "embedding", "向量", "向量化"),
    "重排序": ("重排序", "重排", "rerank", "re-rank", "排序"),
    "检索评估": ("检索评估", "评估", "指标", "metric"),
    # P1-2：chapter_3 核心概念
    "全量微调": ("全量微调", "full fine-tuning", "全参数微调", "完整微调"),
    "QLoRA": ("QLoRA", "qlora", "4-bit 量化", "4bit 量化", "量化"),
    "指令微调": ("指令微调", "SFT", "sft", "instruction tuning", "指令对齐"),
    # 覆盖率修复补录：评测集 core_points 里出现但词表缺失的条目
    "LoRA": ("lora", "低秩适配", "低秩矩阵", "adapter"),
    "过拟合 / 灾难性遗忘": ("过拟合", "灾难性遗忘", "overfitting", "catastrophic forgetting", "遗忘"),
    # Round 6 跨领域扩容（ai_intro + industrial_iot）
    "启发式搜索": ("启发式搜索", "A*", "a*", "估价函数", "heuristic"),
    "马尔可夫决策过程": ("马尔可夫", "MDP", "状态转移", "奖励", "Q-learning"),
    "Modbus TCP": ("modbus", "Modbus", "保持寄存器", "只读权限"),
    "OPC UA": ("opc ua", "OPC UA", "X.509", "信息模型"),
    "断网续传": ("断网续传", "环形缓冲", "WAL", "Store-and-Forward", "幂等"),
    "包络解调": ("包络解调", "希尔伯特", "Hilbert", "BPFO", "BPFI"),
    "峭度": ("峭度", "Kurtosis", "峰值因子", "RMS"),
    "RUL 预测": ("RUL", "剩余使用寿命", "Wiener", "LightGBM", "非对称"),
    "告警分级": ("告警分级", "CMMS", "Shadow Mode", "影子模式", "工单"),
    "防数据泄露": ("防数据泄露", "TimeSeriesSplit", "GroupKFold", "滑窗"),
}


def wilson_ci(k: int, n: int, z: float = 1.959964) -> dict:
    """Wilson 95% 双侧置信区间（适合小样本/零事件比例估计）。"""
    if n <= 0:
        return {"lower": 0.0, "upper": 1.0, "center": 0.0}
    p = k / n
    z2 = z * z
    denom = 1.0 + z2 / n
    center = (p + z2 / (2.0 * n)) / denom
    margin = (z / denom) * math.sqrt((p * (1.0 - p) + z2 / (4.0 * n)) / n)
    return {
        "lower": round(max(0.0, center - margin), 6),
        "upper": round(min(1.0, center + margin), 6),
        "center": round(center, 6),
    }


def rule_of_three_upper(n: int) -> float:
    """零错误下的 3/n 经验 95% 单侧置信上界（例如 n=54 -> 5.56%, n=96 -> 3.13%, n=108 -> 2.78%）。"""
    if n <= 0:
        return 1.0
    return round(min(1.0, 3.0 / n), 6)


def one_sided_95_upper(k: int, n: int) -> float:
    """95% 单侧置信上界：k=0 时用精确二项式 1 - 0.05^(1/n)；k>0 时取 Wilson 上界。"""
    if n <= 0:
        return 1.0
    if k <= 0:
        return round(1.0 - (0.05 ** (1.0 / n)), 6)
    return wilson_ci(k, n, z=1.644854)["upper"]


def is_hallucinated(case: dict) -> bool:
    """P1-1 重定义：false content shipped rate
    - review 给了 reject/degrade → 审核抓到问题，内容**未**出库 → 不算 hallucination
    - review 给了 pass → 内容出库，需检查 high 质疑是否被妥善处理：
      * 任一 high 质疑**无回应**（challenge_responses 缺对应 idx）→ 漏网
      * 任一 high 质疑 verdict=accepted（承认成立）但仍 pass → 自相矛盾 → 漏网
      * 所有 high 质疑 verdict=rejected（反驳成立）→ 合法
    - 无 high 质疑 → 通过审核，不算
    - 错误 / 空 → 不算（数据质量问题，不混进幻觉率）
    """
    rev = case.get("review") or {}
    status = rev.get("status")
    # 抓到问题不算幻觉（review 起作用了）
    if status in (STATUS_REJECT, STATUS_DEGRADE):
        return False
    # pass → 检查 high 质疑
    debate = case.get("debate") or {}
    challenges = debate.get("challenges", []) or []
    high_indices = {
        i + 1 for i, c in enumerate(challenges)
        if str(c.get("risk", "")).lower() == "high"
    }
    if not high_indices:
        return False
    responses = (rev.get("report") or {}).get("challenge_responses") or []
    for idx in high_indices:
        matching = [r for r in responses if r.get("challenge_idx") == idx]
        if not matching:
            return True  # high 质疑无回应 → 漏网
        if any(str(r.get("verdict", "")).lower() == "accepted" for r in matching):
            return True  # 承认成立但仍 pass → 自相矛盾
    return False


def is_fit_matched(case: dict) -> bool:
    """spec §3.2：fit_check 未标记难度不匹配即判适配

    v3.1 修正：关键词若处于否定语境（"未…超出"/"未发现…不匹配"）不算不适配——
    review 实判"学情适配良好"时，裸关键词匹配会把结果反转（测量误差）。
    """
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
            if not _has_unnegated_keyword(text, kw):
                continue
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
    n_caught = sum(
        1 for c in cases
        if (c.get("review") or {}).get("status") in (STATUS_REJECT, STATUS_DEGRADE)
        or bool((c.get("debate") or {}).get("challenges"))
    )
    coverages = [compute_coverage(c.get("content", ""), c.get("core_points", [])) for c in cases]
    coverage_rate = sum(coverages) / n_total

    elapsed_vals = [float(c["elapsed_sec"]) for c in cases if isinstance(c.get("elapsed_sec"), (int, float))]
    token_vals = [int(c["estimated_tokens"]) for c in cases if isinstance(c.get("estimated_tokens"), (int, float))]

    return {
        "n_total": n_total,
        "n_hallucinated": n_hallucinated,
        "n_unfit": n_unfit,
        "n_caught": n_caught,
        "hallucination_rate": n_hallucinated / n_total,
        "adaptation_rate": (n_total - n_unfit) / n_total,
        "coverage_rate": coverage_rate,
        "ci_95_wilson": wilson_ci(n_hallucinated, n_total),
        "rule_of_three_upper": rule_of_three_upper(n_total),
        "one_sided_95_upper": one_sided_95_upper(n_hallucinated, n_total),
        "avg_elapsed_sec": round(sum(elapsed_vals) / len(elapsed_vals), 2) if elapsed_vals else None,
        "p50_elapsed_sec": round(statistics.median(elapsed_vals), 2) if elapsed_vals else None,
        "avg_tokens": round(sum(token_vals) / len(token_vals)) if token_vals else None,
    }
