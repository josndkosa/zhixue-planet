"""resource_agent adapt_mode 2 用例（spec §7.2）

mock 策略：patch generator + 抓 prompt 字符串
"""
import pytest
from unittest.mock import AsyncMock, patch


@pytest.fixture
def resource_agent(mock_xinghuo):
    from app.agents.resource_agent import ResourceAgent
    from app.services.xinghuo import XinghuoService
    _, _ = mock_xinghuo
    return ResourceAgent(XinghuoService())


async def test_adapt_mode_degrade_forces_easy_and_adds_directive(resource_agent):
    """adapt_mode=degrade → difficulty=easy + prompt 含"更简单直白" """
    captured = {}

    async def fake_gen(topic, profile, chapter, difficulty, kb_context, *args):
        captured["difficulty"] = difficulty
        captured["kb_context"] = kb_context
        return "降维版内容"

    with patch.object(resource_agent, "resource_types", {"document": fake_gen}):
        await resource_agent.process({
            "resource_type": "document",
            "topic": "X",
            "profile": {},
            "chapter": "chapter_1",
            "kb_context": "原始kb",
            "adapt_mode": "degrade",
        })
    assert captured["difficulty"] == "easy"
    assert "更简单直白" in captured["kb_context"]


async def test_adapt_mode_advance_forces_hard_and_adds_directive(resource_agent):
    """adapt_mode=advance → difficulty=hard + prompt 含"进阶挑战" """
    captured = {}

    async def fake_gen(topic, profile, chapter, difficulty, kb_context, *args):
        captured["difficulty"] = difficulty
        captured["kb_context"] = kb_context
        return "进阶版内容"

    with patch.object(resource_agent, "resource_types", {"document": fake_gen}):
        await resource_agent.process({
            "resource_type": "document",
            "topic": "X",
            "profile": {},
            "chapter": "chapter_1",
            "kb_context": "原始kb",
            "adapt_mode": "advance",
        })
    assert captured["difficulty"] == "hard"
    assert "进阶挑战" in captured["kb_context"]


async def test_no_adapt_mode_leaves_difficulty_unchanged(resource_agent):
    """无 adapt_mode → 不覆盖 difficulty（向后兼容）"""
    captured = {}

    async def fake_gen(topic, profile, chapter, difficulty, kb_context, *args):
        captured["difficulty"] = difficulty
        captured["kb_context"] = kb_context
        return "内容"

    with patch.object(resource_agent, "resource_types", {"document": fake_gen}):
        await resource_agent.process({
            "resource_type": "document",
            "topic": "X",
            "profile": {},
            "chapter": "chapter_1",
            "difficulty": "medium",
            "kb_context": "原始kb",
        })
    assert captured["difficulty"] == "medium"
    assert "动态迭代指令" not in captured["kb_context"]