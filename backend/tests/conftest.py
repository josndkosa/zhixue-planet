"""pytest fixtures for Review Agent / Orchestrator tests

mock_xinghuo 提供 XinghuoService 实例 + chat_completion 的 AsyncMock
（仅一个接缝：BaseAgent._call_llm → service.chat_completion）。
无 key 也能构造 XinghuoService（读 env，空字符串默认）。
"""
import pytest
from unittest.mock import AsyncMock

from app.services.xinghuo import XinghuoService
from app.agents.review_agent import ReviewAgent


@pytest.fixture
def mock_xinghuo():
    service = XinghuoService()
    mock = AsyncMock()
    service.chat_completion = mock
    return service, mock


@pytest.fixture
def review_agent(mock_xinghuo):
    service, _ = mock_xinghuo
    return ReviewAgent(service)