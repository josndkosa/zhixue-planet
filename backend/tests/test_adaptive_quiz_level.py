"""quiz_level_for_mastery 掌握度→分阶档位映射用例（Batch 1.2）

阈值与 decide_actions 一致：mastery >= 0.85 → advanced；0.6 <= mastery < 0.85 → intermediate；< 0.6 → beginner
"""
from app.services.adaptive import quiz_level_for_mastery


def test_adapt_quiz_level_advanced_high_mastery():
    """高掌握度（>= 0.85）→ advanced 高级档"""
    assert quiz_level_for_mastery(0.95) == "advanced"
    assert quiz_level_for_mastery(1.0) == "advanced"


def test_adapt_quiz_level_intermediate_mid():
    """中等掌握度（0.6 <= mastery < 0.85）→ intermediate 均衡档"""
    assert quiz_level_for_mastery(0.7) == "intermediate"
    assert quiz_level_for_mastery(0.8) == "intermediate"


def test_adapt_quiz_level_beginner_low():
    """低掌握度（< 0.6）→ beginner 初级档"""
    assert quiz_level_for_mastery(0.4) == "beginner"
    assert quiz_level_for_mastery(0.0) == "beginner"


def test_adapt_quiz_level_boundary():
    """边界：0.6 归 intermediate，0.85 归 advanced"""
    assert quiz_level_for_mastery(0.6) == "intermediate"
    assert quiz_level_for_mastery(0.85) == "advanced"
    assert quiz_level_for_mastery(0.5999) == "beginner"
    assert quiz_level_for_mastery(0.8499) == "intermediate"
