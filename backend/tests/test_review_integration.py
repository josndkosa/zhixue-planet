"""Review Agent 接入 orchestrator 后的集成测试（3 用例）

覆盖：生成 → 审核 → 通过 / 打回重试 → 通过 / 打回重试仍失败
"""
import pytest
from unittest.mock import AsyncMock


# ---------- helpers ----------

def _patch_intent(monkeypatch, orch, intent_type: str):
    m = AsyncMock(return_value={"type": intent_type, "confidence": 0.9, "details": "mock"})
    monkeypatch.setattr(orch, '_analyze_intent', m)
    return m


def _patch_resource_process(monkeypatch, orch, *return_values):
    """resource_agent.process 按调用顺序返回不同值（首次 vs 重试）"""
    m = AsyncMock(side_effect=list(return_values))
    monkeypatch.setattr(orch.resource_agent, 'process', m)
    return m


def _patch_review_process(monkeypatch, orch, *return_values):
    """review_agent.process 按调用顺序返回不同值"""
    m = AsyncMock(side_effect=list(return_values))
    monkeypatch.setattr(orch.review_agent, 'process', m)
    return m


# ---------- 3 用例 ----------

async def test_review_pass_first_try(orch, mock_xinghuo, monkeypatch):
    """用例 1：审核一次通过 → result 含 review.pass，trace 含 review.verify.pass"""
    _, _ = mock_xinghuo
    _patch_intent(monkeypatch, orch, 'resource_request')
    _patch_resource_process(monkeypatch, orch,
        {"status": "success", "agent": "资源生成师", "resource_type": "document",
         "content": "机器学习导论文档内容...", "metadata": {}})
    _patch_review_process(monkeypatch, orch,
        {"status": "pass", "report": {}, "reasons": [], "evidence": ["kb/ch1"]})

    result = await orch.handle_message(
        user_id=1, message="帮我生成一份文档", context={}
    )
    assert result["type"] == "resource_generated"
    assert result["data"]["review"]["status"] == "pass"

    trace = orch.get_trace()
    actions = [(t["agent"], t["action"], t["status"]) for t in trace]
    assert ("resource", "generate", "success") in actions
    assert ("review", "verify", "pass") in actions


async def test_review_reject_then_retry_passes(orch, mock_xinghuo, monkeypatch):
    """用例 2：审核首次 reject → 重生 → 再次审核 pass；resource_agent.process 被调 2 次"""
    _, _ = mock_xinghuo
    _patch_intent(monkeypatch, orch, 'resource_request')
    resource_mock = _patch_resource_process(monkeypatch, orch,
        {"status": "success", "content": "初次生成（将被打回）"},
        {"status": "success", "content": "重试生成（应通过）"})
    _patch_review_process(monkeypatch, orch,
        {"status": "reject", "reasons": ["内容超出知识库"], "report": {}, "evidence": []},
        {"status": "pass", "reasons": [], "report": {}, "evidence": []})

    result = await orch.handle_message(
        user_id=1, message="帮我生成一份文档", context={}
    )
    assert result["data"]["review"]["status"] == "pass"
    # result 应是重试产物
    assert result["data"]["content"] == "重试生成（应通过）"
    # resource_agent.process 被调 2 次（首次 + 重试）
    assert resource_mock.call_count == 2


async def test_review_reject_retry_still_rejected(orch, mock_xinghuo, monkeypatch):
    """用例 3：审核两次都 reject → result 保留重试内容 + review.status=reject，不抛异常"""
    _, _ = mock_xinghuo
    _patch_intent(monkeypatch, orch, 'resource_request')
    resource_mock = _patch_resource_process(monkeypatch, orch,
        {"status": "success", "content": "初次"},
        {"status": "success", "content": "重试"})
    _patch_review_process(monkeypatch, orch,
        {"status": "reject", "reasons": ["理由 1"], "report": {}, "evidence": []},
        {"status": "reject", "reasons": ["理由 2"], "report": {}, "evidence": []})

    result = await orch.handle_message(
        user_id=1, message="帮我生成一份文档", context={}
    )
    assert result["data"]["review"]["status"] == "reject"
    # result 保留重试的 content（不是初次）
    assert result["data"]["content"] == "重试"
    assert resource_mock.call_count == 2