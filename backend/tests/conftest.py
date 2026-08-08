"""pytest fixtures for Review Agent / Orchestrator tests

mock_xinghuo patch 的是**全局单例** app.services.xinghuo.xinghuo_service
（orchestrator 和所有 agent 通过这个全局变量共享），不是新建实例。
无 key 也能构造 XinghuoService（读 env，空字符串默认）。
"""
import pytest
from unittest.mock import AsyncMock

from app.services.xinghuo import XinghuoService, xinghuo_service
from app.agents.review_agent import ReviewAgent
from app.agents.challenge_agent import ChallengeAgent


@pytest.fixture
def mock_xinghuo(monkeypatch):
    """patch 全局单例的 chat_completion；返回 (service, mock) 元组

    默认 return_value = "{}" —— 没显式 patch agent.process 的用例
    （path_planning 的 try/except 兜底分支）走真实 agent 时，
    真实 agent 调 _call_llm → chat_completion 拿到 "{}"，
    _extract_json 解析为空 dict，不会把 AsyncMock 对象传到下游。
    """
    mock = AsyncMock(return_value="{}")
    monkeypatch.setattr(xinghuo_service, 'chat_completion', mock)
    return xinghuo_service, mock


@pytest.fixture
def review_agent(mock_xinghuo):
    service, _ = mock_xinghuo
    return ReviewAgent(service)


@pytest.fixture
def challenge_agent(mock_xinghuo):
    service, _ = mock_xinghuo
    return ChallengeAgent(service)


@pytest.fixture
def orch(mock_xinghuo):
    """新建 AgentOrchestrator 实例（不复用模块全局单例，便于每个用例独立 trace）"""
    from app.agents.orchestrator import AgentOrchestrator
    return AgentOrchestrator()