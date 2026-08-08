"""Orchestrator 8 个分发测试用例

6 类意图路由 + 2 个边界分支：
  1. resource_request  —— 走真实关键词预检（不调 LLM）
  2. learning_question  —— patch _analyze_intent → tutor
  3. path_planning      —— patch → path（含 try/except best-effort）
  4. evaluation（有数据）—— patch → evaluate
  5. evaluation（无数据）—— 边界，evaluate_agent.process 不被调用
  6. profile_build (<3)  —— patch generate_initial_questions
  7. profile_build (≥3)  —— patch profile_agent.process
  8. general            —— 兜底 → tutor

mock 策略：高层 patch 各 agent.process + _analyze_intent，
不用 side_effect 按 message 内容分支（path_planning handler
一次调 3 次 LLM，side_effect 太脆弱）。
"""
import pytest
from unittest.mock import AsyncMock


# ---------- helpers ----------

def _patch_intent(monkeypatch, orch, intent_type: str):
    """patch orchestrator._analyze_intent 直接返回固定意图"""
    m = AsyncMock(return_value={"type": intent_type, "confidence": 0.9, "details": "mock"})
    monkeypatch.setattr(orch, '_analyze_intent', m)
    return m


def _patch_agent_process(monkeypatch, orch, agent_name: str, return_value: dict):
    """patch orch.<agent_name>.process 返回固定 dict"""
    m = AsyncMock(return_value=return_value)
    monkeypatch.setattr(getattr(orch, agent_name), 'process', m)
    return m


# ---------- 8 用例 ----------

async def test_resource_request_uses_keyword_precheck(orch, mock_xinghuo, monkeypatch):
    """用例 1：消息含资源关键词 + 动作词，走关键词预检，不调 LLM"""
    _, ltm_mock = mock_xinghuo
    _patch_agent_process(monkeypatch, orch, 'profile_agent',
                         {"status": "success", "profile_data": {}})
    _patch_agent_process(monkeypatch, orch, 'resource_agent',
                         {"status": "success", "agent": "资源生成师",
                          "resource_type": "mind_map", "content": "导图内容"})
    # Part 2 后加了 review 环节，必须 mock 掉，否则 parse-fail 兜底 → reject
    # → 触发 retry path 再调一次 review，chat_completion 被调 2 次
    _patch_agent_process(monkeypatch, orch, 'review_agent',
                         {"status": "pass", "report": {}, "reasons": [], "evidence": []})

    result = await orch.handle_message(
        user_id=1,
        message="帮我生成一份思维导图",
        context={}
    )
    assert result["type"] == "resource_generated"
    assert result["agent"] == "resource"
    # 关键：关键词预检命中，_analyze_intent 没跑 → xinghuo chat_completion 未被调用
    ltm_mock.assert_not_called()


async def test_learning_question_routes_to_tutor(orch, mock_xinghuo, monkeypatch):
    """用例 2：意图 → tutor"""
    _, _ = mock_xinghuo
    _patch_intent(monkeypatch, orch, 'learning_question')
    _patch_agent_process(monkeypatch, orch, 'tutor_agent',
                         {"answer": "梯度下降是优化算法..."})

    result = await orch.handle_message(user_id=1, message="什么是梯度下降", context={})
    assert result["type"] == "answer"
    assert result["agent"] == "tutor"
    assert "梯度下降" in result["response"]


async def test_path_planning_routes_to_path(orch, mock_xinghuo, monkeypatch):
    """用例 3：意图 → path（含 try/except 包裹的 profile_agent / resource_agent）"""
    _, _ = mock_xinghuo
    _patch_intent(monkeypatch, orch, 'path_planning')
    _patch_agent_process(monkeypatch, orch, 'path_agent',
                         {"title": "AI 学习路径",
                          "steps": [{"title": "前置准备", "description": "装 Python",
                                     "estimated_time": "1 天"}]})
    # profile_agent 和 resource_agent 走 try/except 跳过，不强 patch

    result = await orch.handle_message(user_id=1, message="帮我规划学习路径", context={})
    assert result["type"] == "path_generated"
    assert result["agent"] == "path"


async def test_evaluation_with_data_routes_to_evaluate(orch, mock_xinghuo, monkeypatch):
    """用例 4：评估 + 有数据 → evaluate"""
    _, _ = mock_xinghuo
    _patch_intent(monkeypatch, orch, 'evaluation')
    _patch_agent_process(monkeypatch, orch, 'evaluate_agent',
                         {"evaluation": {"overall_score": 80,
                                         "knowledge_mastery": {"机器学习": 0.75}}})

    result = await orch.handle_message(
        user_id=1, message="评估一下我的学习效果",
        context={"records": [{"topic": "ML", "duration": 30}],
                 "quiz_results": [{"score": 85}]}
    )
    assert result["type"] == "evaluation"
    assert result["agent"] == "evaluate"
    assert "综合评分" in result["response"]


async def test_evaluation_without_data_skips_evaluate(orch, mock_xinghuo, monkeypatch):
    """用例 5：评估 + 无数据 → 早退，evaluate_agent.process 不被调用"""
    _, _ = mock_xinghuo
    eval_mock = _patch_agent_process(monkeypatch, orch, 'evaluate_agent',
                                     {"evaluation": {"overall_score": 0}})
    _patch_intent(monkeypatch, orch, 'evaluation')

    result = await orch.handle_message(
        user_id=1, message="评估一下",
        context={"records": [], "quiz_results": []}
    )
    assert result["type"] == "evaluation"
    assert result["agent"] == "evaluate"
    assert "学习记录" in result["response"]
    eval_mock.assert_not_called()


async def test_profile_build_below_3_messages(orch, mock_xinghuo, monkeypatch):
    """用例 6：<3 条 user 消息 → 先问引导问题"""
    _, _ = mock_xinghuo
    _patch_intent(monkeypatch, orch, 'profile_build')
    questions_mock = AsyncMock(return_value=["你的专业？", "学习目标？"])
    monkeypatch.setattr(orch.profile_agent, 'generate_initial_questions', questions_mock)

    result = await orch.handle_message(
        user_id=1, message="开始构建画像",
        context={"conversation": [{"role": "user", "content": "hi"}]}
    )
    assert result["type"] == "profile_questions"
    assert result["agent"] == "profile"
    assert "你的专业" in result["response"]


async def test_profile_build_at_or_above_3_messages(orch, mock_xinghuo, monkeypatch):
    """用例 7：≥3 条 user 消息 → profile_agent.process 出画像"""
    _, _ = mock_xinghuo
    _patch_intent(monkeypatch, orch, 'profile_build')
    _patch_agent_process(monkeypatch, orch, 'profile_agent',
                         {"status": "success",
                          "profile_data": {"background": "本科", "goal": "AI"}})

    result = await orch.handle_message(
        user_id=1, message="补充：我是 CS 专业",
        context={"conversation": [
            {"role": "user", "content": "m1"},
            {"role": "user", "content": "m2"},
            {"role": "user", "content": "m3"},
        ]}
    )
    assert result["type"] == "profile_update"
    assert result["agent"] == "profile"


async def test_general_falls_back_to_tutor(orch, mock_xinghuo, monkeypatch):
    """用例 8：兜底意图 general → tutor"""
    _, _ = mock_xinghuo
    _patch_intent(monkeypatch, orch, 'general')
    _patch_agent_process(monkeypatch, orch, 'tutor_agent',
                         {"answer": "好的，我来帮你..."})

    result = await orch.handle_message(user_id=1, message="hello", context={})
    assert result["type"] == "general"
    assert result["agent"] == "tutor"