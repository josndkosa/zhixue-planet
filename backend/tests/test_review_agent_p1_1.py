"""P1-1 交叉决策测试（review_agent 消费 challenge + 硬规则兜底）

新增 4 用例：
1. high 质疑 + LLM pass → 强制 reject（核心修复）
2. high 质疑 + LLM 已逐条回应 → 保留原裁决
3. low/medium 质疑 + LLM pass → 保留 pass（不强制 reject）
4. challenges 为空（兼容旧调用）→ 行为不变
"""
import json
import pytest


def _ok(status, **extra):
    body = {"status": status, "report": {}, "reasons": [], "evidence": ["src/x"]}
    body.update(extra)
    return json.dumps(body, ensure_ascii=False)


# ---------- P1-1 核心：high 质疑漏审兜底 ----------

async def test_high_challenge_with_pass_is_force_rejected(review_agent, mock_xinghuo):
    """P1-1 核心：review 给了 pass 但有 high 质疑未回应 → 强制 reject"""
    _, mock = mock_xinghuo
    # LLM 错误地给了 pass，没有 challenge_responses
    mock.return_value = _ok("pass")
    result = await review_agent.process({
        "content": "本文介绍机器学习基础……",
        "kb_hits": [],
        "profile": {},
        "challenges": [
            {"quote": "AI 起源于 1950 年", "issue": "与知识库矛盾",
             "risk": "high"},
        ],
    })
    assert result["status"] == "reject", f"应强制 reject，实际 {result['status']}"
    joined = " ".join(result["reasons"])
    assert "high" in joined or "质疑" in joined, f"应说明兜底理由，实际 {result['reasons']}"


async def test_high_challenge_with_proper_response_keeps_pass(review_agent, mock_xinghuo):
    """P1-1：review 逐条回应了 high 质疑 → 可保留 pass"""
    _, mock = mock_xinghuo
    mock.return_value = _ok("pass", report={
        "fact_check": [],
        "norm_check": [],
        "fit_check": [],
        "challenge_responses": [
            {"challenge_idx": 1, "verdict": "rejected",
             "reason": "该质疑已通过事实校验，1950 年起源说法正确"},
        ],
    })
    result = await review_agent.process({
        "content": "AI 起源于 1950 年……",
        "kb_hits": [],
        "profile": {},
        "challenges": [
            {"quote": "AI 起源于 1950 年", "issue": "与知识库矛盾",
             "risk": "high"},
        ],
    })
    assert result["status"] == "pass", f"已回应 high 应保留 pass，实际 {result['status']}"


async def test_only_low_medium_challenges_do_not_force_reject(review_agent, mock_xinghuo):
    """P1-1：仅有 low/medium 质疑 → pass 仍合法（仅 high 触发硬规则）"""
    _, mock = mock_xinghuo
    mock.return_value = _ok("pass")
    result = await review_agent.process({
        "content": "x",
        "kb_hits": [],
        "profile": {},
        "challenges": [
            {"quote": "术语不太规范", "issue": "建议统一", "risk": "low"},
            {"quote": "步骤可优化", "issue": "补充案例", "risk": "medium"},
        ],
    })
    assert result["status"] == "pass"


async def test_no_challenges_is_backward_compatible(review_agent, mock_xinghuo):
    """P1-1：不传 challenges → 行为与改造前一致"""
    _, mock = mock_xinghuo
    mock.return_value = _ok("pass", evidence=["kb/y"])
    result = await review_agent.process({
        "content": "x",
        "kb_hits": [{"source": "x", "content": "x"}],
        "profile": {},
        # 不传 challenges
    })
    assert result["status"] == "pass"
    assert "未逐条回应" not in " ".join(result["reasons"])


async def test_multiple_high_with_partial_response_is_force_rejected(review_agent, mock_xinghuo):
    """P1-1：3 条 high，LLM 只回应 1 条 → 仍强制 reject"""
    _, mock = mock_xinghuo
    mock.return_value = _ok("pass", report={
        "challenge_responses": [
            {"challenge_idx": 1, "verdict": "rejected", "reason": "ok"},
            # 漏掉 idx 2 和 3
        ],
    })
    result = await review_agent.process({
        "content": "x",
        "kb_hits": [],
        "profile": {},
        "challenges": [
            {"quote": "q1", "issue": "i1", "risk": "high"},
            {"quote": "q2", "issue": "i2", "risk": "high"},
            {"quote": "q3", "issue": "i3", "risk": "high"},
        ],
    })
    assert result["status"] == "reject"
    joined = " ".join(result["reasons"])
    assert "3" in joined or "high" in joined  # 提示有 3 条 high


async def test_accepted_high_with_pass_is_contradiction_force_rejected(review_agent, mock_xinghuo):
    """P1-1 强化：LLM 对 high 说 'accepted'（承认问题）但仍给 pass → 自相矛盾 → 强制 reject"""
    _, mock = mock_xinghuo
    mock.return_value = _ok("pass", report={
        "challenge_responses": [
            {"challenge_idx": 1, "verdict": "accepted", "reason": "该质疑成立"},
        ],
    })
    result = await review_agent.process({
        "content": "x",
        "kb_hits": [],
        "profile": {},
        "challenges": [
            {"quote": "事实错误", "issue": "与 KB 矛盾", "risk": "high"},
        ],
    })
    assert result["status"] == "reject"
    joined = " ".join(result["reasons"])
    assert "矛盾" in joined or "accepted" in joined or "承认" in joined


async def test_rejected_high_with_pass_is_not_contradiction(review_agent, mock_xinghuo):
    """P1-1 强化：LLM 对 high 说 'rejected'（反驳成立）且给 pass → 不矛盾，合法"""
    _, mock = mock_xinghuo
    mock.return_value = _ok("pass", report={
        "challenge_responses": [
            {"challenge_idx": 1, "verdict": "rejected", "reason": "该质疑与 KB 不符，是误报"},
        ],
    })
    result = await review_agent.process({
        "content": "x",
        "kb_hits": [],
        "profile": {},
        "challenges": [
            {"quote": "质疑", "issue": "声称矛盾", "risk": "high"},
        ],
    })
    assert result["status"] == "pass"
