"""画像融合 2 用例（spec §8.2）

核心规则：prior_* 类型永不覆盖对话抽取。
"""
import pytest

from app.services.profile_merge import merge_profile_dimensions, PRIOR_PREFIX


# ---------- 1. prior_* 永远赢 ----------

def test_prior_dimensions_always_win():
    """spec §8.2-1：prior_strength=Prompt 工程 vs 对话同类型=RAG 系统 → 保留 prior"""
    existing = [
        {"dimension_type": "prior_strength", "value": "Prompt 工程", "confidence": 1.0},
        {"dimension_type": "knowledge_level", "value": "中级", "confidence": 0.7},
    ]
    new_dims = [
        {"type": "prior_strength", "value": "RAG 系统", "confidence": 0.6},
        {"type": "knowledge_level", "value": "高级", "confidence": 0.8},
    ]
    merged = merge_profile_dimensions(existing, new_dims)
    by_type = {d["dimension_type"]: d for d in merged}
    # prior_* 保留
    assert by_type["prior_strength"]["value"] == "Prompt 工程"
    assert by_type["prior_strength"]["confidence"] == 1.0
    # 其他维度被新值覆盖
    assert by_type["knowledge_level"]["value"] == "高级"


# ---------- 2. 无冲突正常合并 ----------

def test_no_conflict_merge():
    """spec §8.2-2：prior_* 与对话抽取不同维度 → 全部保留"""
    existing = [
        {"dimension_type": "prior_strength", "value": "Prompt 工程", "confidence": 1.0},
    ]
    new_dims = [
        {"type": "interest_areas", "value": "AI 工程", "confidence": 0.8},
    ]
    merged = merge_profile_dimensions(existing, new_dims)
    by_type = {d["dimension_type"]: d for d in merged}
    assert by_type["prior_strength"]["value"] == "Prompt 工程"
    assert by_type["interest_areas"]["value"] == "AI 工程"
    assert len(merged) == 2


# ---------- 3. 边界：空输入 ----------

def test_empty_inputs_safe():
    """补充：existing 和 new_dims 都空 → 返回空 list"""
    assert merge_profile_dimensions([], []) == []


def test_prior_prefix_exposed():
    """PRIOR_PREFIX 常量应暴露给其他模块引用（如 chat.py 过滤）"""
    assert PRIOR_PREFIX == "prior_"
