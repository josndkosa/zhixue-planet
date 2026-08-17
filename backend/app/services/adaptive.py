"""动态迭代决策（spec §2）

纯函数 decide_actions：
- 输入：{topic: {correct, total}}
- 输出：[{topic, mastery, action, rationale}]
- action ∈ {degrade, consolidate, advance}
- 阈值：mastery < 0.6 → degrade；< 0.85 → consolidate；≥ 0.85 → advance
"""
from __future__ import annotations


DEGRADE_THRESHOLD = 0.6
ADVANCE_THRESHOLD = 0.85

ACTION_DEGRADE = "degrade"
ACTION_CONSOLIDATE = "consolidate"
ACTION_ADVANCE = "advance"


def quiz_level_for_mastery(mastery: float) -> str:
    """掌握度 → quiz 分阶档位（与 decide_actions 阈值保持一致，spec §2）

    mastery >= 0.85 → advanced（进阶）
    0.6 <= mastery < 0.85 → intermediate（均衡）
    mastery < 0.6 → beginner（基础）
    """
    if mastery >= ADVANCE_THRESHOLD:
        return "advanced"
    if mastery >= DEGRADE_THRESHOLD:
        return "intermediate"
    return "beginner"


def decide_actions(dimension_scores: dict) -> list[dict]:
    """spec §2：根据掌握度返回每个 topic 的 action"""
    out: list[dict] = []
    for topic, score in (dimension_scores or {}).items():
        # 容错：malformed → 跳过
        if not isinstance(score, dict):
            continue
        correct = score.get("correct")
        total = score.get("total")
        if not isinstance(correct, (int, float)) or not isinstance(total, int):
            continue
        if total <= 0:
            continue
        mastery = correct / total
        if mastery < DEGRADE_THRESHOLD:
            action = ACTION_DEGRADE
            rationale = f"掌握度 {mastery:.0%}，建议降维解释"
        elif mastery < ADVANCE_THRESHOLD:
            action = ACTION_CONSOLIDATE
            rationale = f"掌握度 {mastery:.0%}，建议巩固练习"
        else:
            action = ACTION_ADVANCE
            rationale = f"掌握度 {mastery:.0%}，建议进阶挑战"
        out.append({
            "topic": topic,
            "mastery": round(mastery, 4),
            "action": action,
            "rationale": rationale,
        })
    return out


def summarize(decisions: list[dict]) -> str:
    """spec §3 端点：生成中文 summary"""
    if not decisions:
        return "暂无需要调整的知识点"
    counts = {"degrade": 0, "consolidate": 0, "advance": 0}
    for d in decisions:
        counts[d["action"]] = counts.get(d["action"], 0) + 1
    parts = []
    if counts.get("degrade"):
        parts.append(f"{counts['degrade']} 个知识点建议降维")
    if counts.get("consolidate"):
        parts.append(f"{counts['consolidate']} 个建议巩固")
    if counts.get("advance"):
        parts.append(f"{counts['advance']} 个建议进阶")
    return "，".join(parts) + f"（共 {len(decisions)} 个）"