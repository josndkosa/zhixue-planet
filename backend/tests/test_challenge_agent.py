"""ChallengeAgent 4 个确定性测试用例（spec §7.1）

mock 策略：复用现有 mock_xinghuo fixture（patch 全局单例 chat_completion）。
- 1. 有质疑：mock 返回带 1 条 challenge 的 JSON
- 2. 无质疑：mock 返回空 challenges 列表
- 3. 解析失败：mock 返回非 JSON → 防御性返回空 challenges
- 4. 空内容：根本不调 LLM，直接返回空
"""
import json
import pytest


def _ok(challenges, summary="S"):
    return json.dumps({"challenges": challenges, "summary": summary}, ensure_ascii=False)


async def test_challenge_found(challenge_agent, mock_xinghuo):
    """用例 1：有质疑"""
    _, mock = mock_xinghuo
    mock.return_value = _ok(
        [{"quote": "Q", "issue": "I", "risk": "high"}],
        summary="发现 1 处事实偏差",
    )
    result = await challenge_agent.process({
        "content": "机器学习是 XX 学科的子领域。",
        "kb_hits": [{"source": "AI导论 第3章", "content": "机器学习是AI的分支"}],
    })
    assert len(result["challenges"]) == 1
    assert result["challenges"][0]["risk"] == "high"
    assert "事实偏差" in result["summary"]


async def test_challenge_none(challenge_agent, mock_xinghuo):
    """用例 2：无质疑"""
    _, mock = mock_xinghuo
    mock.return_value = _ok([], summary="未发现明显问题")
    result = await challenge_agent.process({
        "content": "机器学习是 AI 的分支...",
        "kb_hits": [{"source": "AI导论 第3章", "content": "机器学习是AI分支"}],
    })
    assert result["challenges"] == []
    assert "未发现" in result["summary"]


async def test_challenge_parse_failure_fallback(challenge_agent, mock_xinghuo):
    """用例 3：解析失败兜底（不阻塞主流程）"""
    _, mock = mock_xinghuo
    mock.return_value = "抱歉，我无法回答"
    result = await challenge_agent.process({
        "content": "机器学习是 XX 学科的子领域。",
        "kb_hits": [],
    })
    assert result["challenges"] == []
    assert "解析失败" in result["summary"]


async def test_empty_content_skips_llm(challenge_agent, mock_xinghuo):
    """用例 4：空内容不调 LLM"""
    _, mock = mock_xinghuo
    result = await challenge_agent.process({
        "content": "",
        "kb_hits": [],
    })
    assert result["challenges"] == []
    assert "跳过" in result["summary"] or "空" in result["summary"]
    mock.assert_not_called()