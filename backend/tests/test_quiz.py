"""quiz 分阶测试题资源类型用例（Batch 1.2）

mock 策略：patch _call_llm 抓 prompt 字符串（同 test_lab_guide.py 风格），
orchestrator 用例用 conftest 的 orch fixture（纯同步分支，不调 LLM）。
"""
import pytest
from unittest.mock import patch


@pytest.fixture
def resource_agent(mock_xinghuo):
    from app.agents.resource_agent import ResourceAgent
    from app.services.xinghuo import XinghuoService
    _, _ = mock_xinghuo
    return ResourceAgent(XinghuoService())


async def _capture_prompt(resource_agent, **kwargs):
    """调用 _generate_quiz 并返回拼好的 prompt 字符串"""
    captured = {}

    async def fake_call_llm(user_message, system_prompt=None):
        captured["prompt"] = user_message
        return "分阶测试题内容"

    with patch.object(resource_agent, "_call_llm", fake_call_llm):
        await resource_agent._generate_quiz(
            kwargs.get("topic", "X"),
            kwargs.get("profile", {}),
            kwargs.get("chapter", "chapter_1"),
            kwargs.get("difficulty", "medium"),
            kb_context=kwargs.get("kb_context", ""),
        )
    return captured["prompt"]


def test_quiz_registered_in_resource_types(resource_agent):
    """resource_types dict 注册了 quiz 生成器"""
    assert "quiz" in resource_agent.resource_types
    assert callable(resource_agent.resource_types["quiz"])


async def test_quiz_prompt_three_tiers(resource_agent):
    """默认 medium：标题 + 初/中/高三个段落标题齐全"""
    p = await _capture_prompt(resource_agent, difficulty="medium")
    for marker in ["# 分阶测试题：", "## 初级", "## 中级", "## 高级"]:
        assert marker in p, f"缺少分阶段落标题: {marker}"


async def test_quiz_prompt_adaptive_easy_emphasizes_beginner(resource_agent):
    """difficulty=easy → prompt 含「初级」重点档指令（分阶差异化）"""
    p = await _capture_prompt(resource_agent, difficulty="easy")
    assert "重点档为「初级」" in p
    assert "题量最多" in p


async def test_quiz_prompt_hard_emphasizes_advanced(resource_agent):
    """difficulty=hard → prompt 含「高级」重点档指令"""
    p = await _capture_prompt(resource_agent, difficulty="hard")
    assert "重点档为「高级」" in p


async def test_quiz_profile_level_overrides_difficulty(resource_agent):
    """画像 knowledge_level=高级 优先于 difficulty=medium → 高级重点档"""
    p = await _capture_prompt(resource_agent, profile={"knowledge_level": "高级"}, difficulty="medium")
    assert "重点档为「高级」" in p


async def test_quiz_profile_mastery_uses_quiz_level_for_mastery(resource_agent):
    """画像 mastery=0.3（低掌握度）→ quiz_level_for_mastery 映射为 beginner 重点档"""
    p = await _capture_prompt(resource_agent, profile={"mastery": 0.3}, difficulty="medium")
    assert "重点档为「初级」" in p


def test_quiz_adaptive_quiz_level_for_mastery():
    """quiz_level_for_mastery 三档映射（与 decide_actions 阈值一致）"""
    from app.services.adaptive import quiz_level_for_mastery
    assert quiz_level_for_mastery(0.95) == "advanced"
    assert quiz_level_for_mastery(0.7) == "intermediate"
    assert quiz_level_for_mastery(0.4) == "beginner"


async def test_quiz_each_tier_has_min_questions(resource_agent):
    """prompt 含"每档 ≥ 2 题"最低题量指令"""
    p = await _capture_prompt(resource_agent, difficulty="medium")
    assert "每档 ≥ 2 题" in p


async def test_quiz_prompt_contains_kb_source_marker(resource_agent):
    """带 kb_context 时，prompt 含"参考来源"指令（防幻觉，与 lab_guide 一致）"""
    p = await _capture_prompt(resource_agent, kb_context="知识库片段")
    assert "参考来源" in p


def test_orchestrator_quiz_keyword(orch):
    """"分阶测试题"等消息命中 quiz"""
    assert orch._detect_resource_type("帮我出分阶测试题") == "quiz"
    assert orch._detect_resource_type("给我一份分阶测试") == "quiz"
    assert orch._detect_resource_type("帮我出题") == "quiz"
    assert orch._detect_resource_type("做一个测验") == "quiz"
    assert orch._detect_resource_type("给我出点 quiz 题目") == "quiz"


def test_orchestrator_quiz_does_not_steal_exercises(orch):
    """"测试"单独出现（无分阶/测验/出题）仍走 exercises"""
    assert orch._detect_resource_type("帮我出10道测试题") == "exercises"
    assert orch._detect_resource_type("来几道练习题") == "exercises"


def test_orchestrator_resource_type_name_quiz(orch):
    """_get_resource_type_name 映射 quiz → 分阶测试题"""
    assert orch._get_resource_type_name("quiz") == "分阶测试题"
