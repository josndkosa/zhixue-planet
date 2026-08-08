"""debate 集成 4 个用例（spec §7.2）

高层 mock 各 agent.process，不动 side_effect 按 message 分支。

用例：
1. 高风险（document） + 有质疑 → resource.process 被调 2 次（生成 + 修正）
   trace 含 challenge.critique + resource.rebut + review.verify
2. 高风险 + 无质疑 → resource.process 被调 1 次（无 rebut）
3. 低风险（mind_map）→ challenge_agent.process 不被调用
4. 质疑解析失败（返回 {"challenges":[]}）→ 走"无质疑"路径，无 rebut
"""
import pytest
from unittest.mock import AsyncMock


def _patch_intent(monkeypatch, orch, intent_type: str):
    m = AsyncMock(return_value={"type": intent_type, "confidence": 0.9, "details": "mock"})
    monkeypatch.setattr(orch, '_analyze_intent', m)
    return m


def _patch_agent_process(monkeypatch, orch, agent_name: str, *return_values):
    m = AsyncMock(side_effect=list(return_values))
    monkeypatch.setattr(getattr(orch, agent_name), 'process', m)
    return m


async def test_debate_high_risk_with_challenges(orch, mock_xinghuo, monkeypatch):
    """用例 1：document + 有质疑 → resource.process 调 2 次（生成 + 修正）"""
    _, _ = mock_xinghuo
    _patch_intent(monkeypatch, orch, 'resource_request')
    # 关键词预检走 document（"帮我生成一份" + "文档"）
    resource_mock = _patch_agent_process(monkeypatch, orch, 'resource_agent',
        {"status": "success", "content": "初次内容", "metadata": {}},
        {"status": "success", "content": "修正后内容", "metadata": {}})
    _patch_agent_process(monkeypatch, orch, 'challenge_agent',
        {"challenges": [{"quote": "事实偏差处", "issue": "与知识库矛盾", "risk": "high"}],
         "summary": "发现 1 处事实偏差"})
    _patch_agent_process(monkeypatch, orch, 'review_agent',
        {"status": "pass", "reasons": [], "report": {}, "evidence": []})

    result = await orch.handle_message(
        user_id=1, message="帮我生成一份文档", context={}
    )
    assert result["data"]["debate"] is not None
    assert len(result["data"]["debate"]["challenges"]) == 1
    assert result["data"]["review"]["status"] == "pass"

    # resource.process 调 2 次（生成 + 修正）
    assert resource_mock.call_count == 2

    # trace 顺序：resource.generate → challenge.critique → resource.rebut → review.verify
    trace = orch.get_trace()
    actions = [(t["agent"], t["action"]) for t in trace]
    assert ("resource", "generate") in actions
    assert ("challenge", "critique") in actions
    assert ("resource", "rebut") in actions
    assert ("review", "verify") in actions


async def test_debate_high_risk_no_challenges(orch, mock_xinghuo, monkeypatch):
    """用例 2：document + 无质疑 → resource.process 调 1 次（无 rebut）"""
    _, _ = mock_xinghuo
    _patch_intent(monkeypatch, orch, 'resource_request')
    resource_mock = _patch_agent_process(monkeypatch, orch, 'resource_agent',
        {"status": "success", "content": "内容", "metadata": {}})
    _patch_agent_process(monkeypatch, orch, 'challenge_agent',
        {"challenges": [], "summary": "未发现明显问题"})
    _patch_agent_process(monkeypatch, orch, 'review_agent',
        {"status": "pass", "reasons": [], "report": {}, "evidence": []})

    await orch.handle_message(user_id=1, message="帮我生成一份文档", context={})

    assert resource_mock.call_count == 1  # 仅初次生成

    trace = orch.get_trace()
    actions = [(t["agent"], t["action"]) for t in trace]
    assert ("resource", "generate") in actions
    assert ("challenge", "critique") in actions
    assert ("resource", "rebut") not in actions  # 无质疑 → 无 rebut
    assert ("review", "verify") in actions


async def test_debate_low_risk_skips_challenge(orch, mock_xinghuo, monkeypatch):
    """用例 3：低风险（mind_map）→ challenge_agent.process 不被调用"""
    _, _ = mock_xinghuo
    _patch_intent(monkeypatch, orch, 'resource_request')
    challenge_mock = _patch_agent_process(monkeypatch, orch, 'challenge_agent',
        {"challenges": [], "summary": "不该被调用"})
    _patch_agent_process(monkeypatch, orch, 'resource_agent',
        {"status": "success", "content": "导图", "metadata": {}})
    _patch_agent_process(monkeypatch, orch, 'review_agent',
        {"status": "pass", "reasons": [], "report": {}, "evidence": []})

    # 关键词 "思维导图" 走 _detect_resource_type → "mind_map"（低风险）
    result = await orch.handle_message(
        user_id=1, message="帮我做一份思维导图", context={}
    )
    # 关键：challenge_agent.process 未被调用
    challenge_mock.assert_not_called()
    # debate 字段为 None（低风险不触发）
    assert result["data"].get("debate") is None
    # review 仍走（W2 行为保留）
    assert result["data"]["review"]["status"] == "pass"


async def test_debate_parse_failure_falls_through(orch, mock_xinghuo, monkeypatch):
    """用例 4：质疑解析失败 → 走"无质疑"路径，无 rebut，不抛异常"""
    _, _ = mock_xinghuo
    _patch_intent(monkeypatch, orch, 'resource_request')
    resource_mock = _patch_agent_process(monkeypatch, orch, 'resource_agent',
        {"status": "success", "content": "内容", "metadata": {}})
    # 解析失败 → challenge_agent.process 返回 {"challenges": []}
    _patch_agent_process(monkeypatch, orch, 'challenge_agent',
        {"challenges": [], "summary": "解析失败"})
    _patch_agent_process(monkeypatch, orch, 'review_agent',
        {"status": "pass", "reasons": [], "report": {}, "evidence": []})

    await orch.handle_message(user_id=1, message="帮我生成一份文档", context={})

    # resource.process 仅 1 次（无质疑→无 rebut）
    assert resource_mock.call_count == 1