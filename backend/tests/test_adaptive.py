"""adaptive 决策函数 6 用例（spec §7.1）

规则：
- mastery = correct / total
- mastery < 0.6 → degrade (降维)
- 0.6 <= mastery < 0.85 → consolidate (巩固)
- mastery >= 0.85 → advance (进阶)
- 空 / total=0 跳过
"""
import pytest

from app.services.adaptive import decide_actions


# ---------- 1. 薄弱 ----------

def test_degrade_when_mastery_low():
    """mastery 0.45 → degrade"""
    result = decide_actions({"机器学习": {"correct": 9, "total": 20}})
    assert len(result) == 1
    assert result[0]["topic"] == "机器学习"
    assert result[0]["mastery"] == pytest.approx(0.45)
    assert result[0]["action"] == "degrade"
    assert "降维" in result[0]["rationale"]


# ---------- 2. 达标 ----------

def test_consolidate_when_mastery_mid():
    """mastery 0.75 → consolidate"""
    result = decide_actions({"检索增强": {"correct": 15, "total": 20}})
    assert result[0]["action"] == "consolidate"
    assert result[0]["mastery"] == pytest.approx(0.75)


# ---------- 3. 优秀 ----------

def test_advance_when_mastery_high():
    """mastery 0.92 → advance"""
    result = decide_actions({"LoRA 配置": {"correct": 23, "total": 25}})
    assert result[0]["action"] == "advance"
    assert "进阶" in result[0]["rationale"]


# ---------- 4. 边界 0.6 ----------

def test_boundary_0_6_is_consolidate():
    """mastery 恰好 0.6 → consolidate（<0.6 严格）"""
    # 3/5 = 0.6
    result = decide_actions({"X": {"correct": 3, "total": 5}})
    assert result[0]["action"] == "consolidate"


# ---------- 5. 边界 0.85 ----------

def test_boundary_0_85_is_advance():
    """mastery 恰好 0.85 → advance（≥0.85）"""
    # 17/20 = 0.85
    result = decide_actions({"X": {"correct": 17, "total": 20}})
    assert result[0]["action"] == "advance"


# ---------- 6. 空 / 异常 ----------

def test_empty_and_invalid_input_returns_empty_or_skips():
    """空 dict + total=0 + 缺字段都不崩"""
    # 空 dict
    assert decide_actions({}) == []
    # total=0 跳过（不计入）
    assert decide_actions({"X": {"correct": 0, "total": 0}}) == []
    # total=0 但有 correct 也跳过
    assert decide_actions({"X": {"correct": 5, "total": 0}}) == []
    # 缺字段（malformed）
    assert decide_actions({"X": {}}) == []


def test_mixed_dimensions_each_get_their_action():
    """多维度同时决策，每个维度按各自 mastery 给 action"""
    dims = {
        "薄弱点": {"correct": 1, "total": 10},     # 0.10 → degrade
        "达标点": {"correct": 7, "total": 10},     # 0.70 → consolidate
        "优秀点": {"correct": 9, "total": 10},     # 0.90 → advance
    }
    result = decide_actions(dims)
    assert len(result) == 3
    by_topic = {r["topic"]: r for r in result}
    assert by_topic["薄弱点"]["action"] == "degrade"
    assert by_topic["达标点"]["action"] == "consolidate"
    assert by_topic["优秀点"]["action"] == "advance"