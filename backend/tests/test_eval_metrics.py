"""评测指标计算 6 用例（spec §6）

mock 策略：不调真实 LLM，只用纯函数 + mock 输入验证判定逻辑。
覆盖：幻觉率(2) + 适配率(2) + 覆盖率(1) + 边界(1)
"""
import pytest

from app.services.eval_metrics import (
    is_hallucinated,
    is_fit_matched,
    compute_coverage,
    aggregate_metrics,
)


def _ok_review(status="pass", fit_check=None, reasons=None):
    return {"status": status, "report": {"fit_check": fit_check or []}, "reasons": reasons or []}


def _ok_debate(challenges, summary=""):
    return {"challenges": challenges, "summary": summary}


# ---------- 幻觉率 ----------

def test_hallucination_high_risk_challenge():
    """spec §6-1：challenge 中 risk=high → 判幻觉"""
    case = {
        "debate": _ok_debate([{"quote": "q", "issue": "i", "risk": "high"}]),
        "review": _ok_review("pass"),
    }
    assert is_hallucinated(case) is True


def test_hallucination_reject_also_counts():
    """spec §6-2：review reject 即便无 high 质疑也算幻觉"""
    case = {
        "debate": _ok_debate([{"quote": "q", "issue": "i", "risk": "medium"}]),
        "review": _ok_review("reject", reasons=["事实偏差"]),
    }
    assert is_hallucinated(case) is True


def test_hallucination_no_high_no_reject_passes():
    """补充：纯 medium/low 质疑 + pass → 不算幻觉"""
    case = {
        "debate": _ok_debate([{"quote": "q", "issue": "i", "risk": "medium"}]),
        "review": _ok_review("pass"),
    }
    assert is_hallucinated(case) is False


# ---------- 适配率 ----------

def test_adaptation_empty_fit_check_passes():
    """spec §6-3：fit_check 空 → 判适配"""
    case = {"review": _ok_review("pass", fit_check=[])}
    assert is_fit_matched(case) is True


def test_adaptation_mismatch_marked_fails():
    """spec §6-4：fit_check 含"难度不匹配" → 判不适配"""
    case = {"review": _ok_review("pass", fit_check=[
        {"issue": "难度不匹配，目标用户是入门但用了大量术语", "severity": "medium"}
    ])}
    assert is_fit_matched(case) is False


# ---------- 覆盖率 ----------

def test_coverage_3_of_4():
    """spec §6-5：4 要点命中 3 → 0.75（兼容旧 substring）"""
    content = "本文介绍提示词结构和 few-shot 约束生成的基本方法。"  # 缺"temperature"
    pts = ["提示词结构", "few-shot", "约束生成", "temperature"]
    assert compute_coverage(content, pts) == pytest.approx(0.75)


def test_coverage_empty_inputs_safe():
    """spec §6-6：空 content / 空 core_points → 不崩，0"""
    assert compute_coverage("", ["a", "b"]) == 0.0
    assert compute_coverage("anything", []) == 0.0
    assert compute_coverage("", []) == 0.0


# ---------- P1-1 覆盖率指标重定义 ----------

def test_coverage_lora_via_lowercase_variant():
    """P1-1：'LoRA 配置' 通过变体 'lora' 命中（不再是硬 substring）"""
    content = "本文介绍 lora 低秩适配技术。"
    assert compute_coverage(content, ["LoRA 配置"]) == 1.0


def test_coverage_lora_via_chinese_variant():
    """P1-1：'LoRA 配置' 通过中文变体 '低秩' 命中"""
    content = "本节讨论低秩适配的具体配置。"
    assert compute_coverage(content, ["LoRA 配置"]) == 1.0


def test_coverage_topic_with_no_keyword_match():
    """P1-1：变体都不在 content 中 → 不命中"""
    content = "本文介绍 RAG 系统的整体架构。"
    assert compute_coverage(content, ["检索链路"]) == 0.0


def test_coverage_unknown_topic_falls_back_to_substring():
    """P1-1：未在 TOPIC_KEYWORDS 注册的 topic → fallback substring（向后兼容）"""
    content = "本节讨论 some custom concept 的细节"
    # "some custom concept" 不在 keyword 表里，走 fallback
    assert compute_coverage(content, ["some custom concept"]) == 1.0


def test_coverage_real_world_loose_match():
    """P1-1：真实场景——内容不出现'重排序'原词，但出现'rerank'也应命中"""
    content = "Pipeline 中加入 rerank 步骤可显著提升 RAG 质量。"
    assert compute_coverage(content, ["重排序"]) == 1.0


# ---------- 聚合 ----------

def test_aggregate_metrics_2_of_10_hallucinated():
    """补充：spec §6-1 在聚合层验证 = 0.2（10 组里 2 组幻觉）"""
    cases = []
    for i in range(10):
        if i < 2:
            cases.append({
                "debate": _ok_debate([{"risk": "high", "quote": "q", "issue": "i"}]),
                "review": _ok_review("pass"),
                "content": "",
                "core_points": [],
            })
        else:
            cases.append({
                "debate": _ok_debate([], "ok"),
                "review": _ok_review("pass"),
                "content": "ok",
                "core_points": [],
            })
    m = aggregate_metrics(cases)
    assert m["n_total"] == 10
    assert m["n_hallucinated"] == 2
    assert m["hallucination_rate"] == pytest.approx(0.2)
