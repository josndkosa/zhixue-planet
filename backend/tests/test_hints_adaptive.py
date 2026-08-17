"""Batch 2.2 启发式追问闭环 —— 分层提示 + mastery 自适应用例

mock 策略（沿用 test_resource_agent_adapt.py）：
- mock_xinghuo patch 全局单例 xinghuo_service.chat_completion
- TutorAgent 用该单例构造 → _call_llm 命中 AsyncMock
- /hint endpoint 直接调用路由函数，patch kb.search 与 orchestrator.tutor_agent
"""
import pytest
from types import SimpleNamespace

from app.agents.tutor_agent import TutorAgent

# LLM 返回的标准 3 层 JSON
HINTS_JSON = '{"hint1": "第一层提示", "hint2": "第二层提示", "hint3": "第三层提示"}'


@pytest.fixture
def tutor_agent(mock_xinghuo):
    service, _ = mock_xinghuo
    return TutorAgent(service)


# ---------- 1. generate_hints 按层返回 ----------

async def test_generate_hints_level_1_returns_only_first_hint(tutor_agent, mock_xinghuo):
    """level=1 → 只返回 hint1（长度 1）"""
    _, mock = mock_xinghuo
    mock.return_value = HINTS_JSON
    result = await tutor_agent.generate_hints("什么是梯度下降？", "知识库", level=1)
    assert result["status"] == "success"
    assert result["hints"] == ["第一层提示"]


async def test_generate_hints_level_3_returns_all_three(tutor_agent, mock_xinghuo):
    """level=3 → 返回全部 3 层"""
    _, mock = mock_xinghuo
    mock.return_value = HINTS_JSON
    result = await tutor_agent.generate_hints("什么是梯度下降？", "知识库", level=3)
    assert len(result["hints"]) == 3
    assert result["hints"][2] == "第三层提示"


async def test_generate_hints_no_level_returns_all(tutor_agent, mock_xinghuo):
    """不传 level → 返回全部 3 层（向后兼容老调用）"""
    _, mock = mock_xinghuo
    mock.return_value = HINTS_JSON
    result = await tutor_agent.generate_hints("什么是梯度下降？", "知识库")
    assert len(result["hints"]) == 3


# ---------- 2. generate_hints_adaptive 按掌握度自适应 ----------

async def test_generate_hints_adaptive_high_mastery_one_layer(tutor_agent, mock_xinghuo):
    """mastery=0.9（强学生）→ 只给 1 层，action=advance"""
    _, mock = mock_xinghuo
    mock.return_value = HINTS_JSON
    result = await tutor_agent.generate_hints_adaptive("什么是梯度下降？", "知识库", 0.9)
    assert result["level"] == 1
    assert result["hints"] == ["第一层提示"]
    assert result["action"] == "advance"


async def test_generate_hints_adaptive_medium_mastery_two_layers(tutor_agent, mock_xinghuo):
    """mastery=0.7（中等生）→ 给 2 层，action=consolidate"""
    _, mock = mock_xinghuo
    mock.return_value = HINTS_JSON
    result = await tutor_agent.generate_hints_adaptive("什么是梯度下降？", "知识库", 0.7)
    assert result["level"] == 2
    assert result["hints"] == ["第一层提示", "第二层提示"]
    assert result["action"] == "consolidate"


async def test_generate_hints_adaptive_low_mastery_full_and_degrade(tutor_agent, mock_xinghuo):
    """mastery=0.4（弱学生）→ 给全部 3 层 + action=degrade（自动降维）"""
    _, mock = mock_xinghuo
    mock.return_value = HINTS_JSON
    result = await tutor_agent.generate_hints_adaptive("什么是梯度下降？", "知识库", 0.4)
    assert result["level"] == 3
    assert len(result["hints"]) == 3
    assert result["action"] == "degrade"
    assert "降维" in result.get("rationale", "")


# ---------- 3. /hint endpoint 参数透传 ----------

async def test_hint_endpoint_mastery_param(monkeypatch):
    """提供 mastery → 调 generate_hints_adaptive 且透传 mastery（优先于 level）"""
    from app.api import chat as chat_module
    from app.api.chat import get_hint, HintRequest

    captured = {}

    async def fake_adaptive(question, kb_context, mastery):
        captured.update(question=question, kb_context=kb_context, mastery=mastery)
        return {
            "status": "success",
            "hints": ["第一层提示"],
            "level": 1,
            "mastery": mastery,
            "action": "advance",
        }

    monkeypatch.setattr(chat_module.kb, "search", lambda *a, **k: [])
    monkeypatch.setattr(
        chat_module.orchestrator, "tutor_agent",
        SimpleNamespace(generate_hints_adaptive=fake_adaptive),
    )

    req = HintRequest(question="什么是梯度下降？", level=1, mastery=0.9)
    result = await get_hint(req, current_user=SimpleNamespace(id=1))

    assert captured["mastery"] == 0.9
    assert captured["question"] == "什么是梯度下降？"
    assert result["level"] == 1
    assert result["action"] == "advance"


async def test_hint_endpoint_level_param_no_mastery(monkeypatch):
    """无 mastery → 走中性默认 generate_hints_adaptive(0.7) → 2 层 consolidate"""
    from app.api import chat as chat_module
    from app.api.chat import get_hint, HintRequest

    captured = {}

    async def fake_adaptive(question, kb_context, mastery):
        captured.update(question=question, kb_context=kb_context, mastery=mastery)
        return {
            "status": "success",
            "hints": ["h1", "h2"],
            "level": 2,
            "mastery": mastery,
            "action": "consolidate",
            "rationale": "掌握度 70%，建议巩固练习",
        }

    monkeypatch.setattr(chat_module.kb, "search", lambda *a, **k: [])
    monkeypatch.setattr(
        chat_module.orchestrator, "tutor_agent",
        SimpleNamespace(generate_hints_adaptive=fake_adaptive),
    )

    req = HintRequest(question="什么是梯度下降？", level=2)
    result = await get_hint(req, current_user=SimpleNamespace(id=1))

    assert captured["mastery"] == 0.7
    assert result["hints"] == ["h1", "h2"]
    assert result["action"] == "consolidate"
