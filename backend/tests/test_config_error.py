"""config_error 链路测试（Batch 3.2 演示安全底线）

覆盖 3 条核心链路：
1. xinghuo 缺 key → chat_completion 抛 ConfigError（不再静默返回假模板）
2. resource_agent.process 捕获 ConfigError / 识别降级模板 → status="config_error"
3. orchestrator 资源路径 → 透传 config_error 给前端（而非"生成成功"伪成功）
"""
import pytest
from unittest.mock import AsyncMock

import app.services.xinghuo as xh
from app.services.xinghuo import ConfigError, Message, XinghuoService


async def test_xinghuo_missing_key_raises_config_error(monkeypatch):
    """monkeypatch DEEPSEEK_API_KEY="" → chat_completion 抛 ConfigError"""
    monkeypatch.setattr(xh, "DEEPSEEK_API_KEY", "")
    svc = XinghuoService()
    with pytest.raises(ConfigError):
        await svc.chat_completion([Message(role="user", content="你好")])


async def test_xinghuo_whitespace_key_raises_config_error(monkeypatch):
    """仅含空白字符的 key 同样视为未配置 → 抛 ConfigError"""
    svc = XinghuoService()
    svc.api_key = "   "
    with pytest.raises(ConfigError):
        await svc.chat_completion([Message(role="user", content="你好")])


async def test_xinghuo_is_fallback_response_detects_template():
    """is_fallback_response 能识别含"AI服务暂未配置"的降级模板"""
    template = "好的！……\n\n---\n*提示：AI服务暂未配置，请在 .env 中设置 DEEPSEEK_API_KEY。*"
    assert XinghuoService.is_fallback_response(template) is True
    assert XinghuoService.is_fallback_response("这是一段正常的 LLM 输出") is False


async def test_resource_agent_returns_config_error_when_no_key(monkeypatch):
    """xinghuo 抛 ConfigError → resource_agent.process 返回 status="config_error" """
    from app.agents.resource_agent import ResourceAgent

    svc = XinghuoService()
    agent = ResourceAgent(svc)
    monkeypatch.setattr(
        svc, "chat_completion",
        AsyncMock(side_effect=ConfigError("LLM API key not configured")),
    )

    result = await agent.process({
        "resource_type": "document",
        "topic": "机器学习",
        "profile": {},
    })

    assert result["status"] == "config_error"
    assert "未配置" in result["message"]
    assert "content" not in result


async def test_resource_agent_returns_config_error_when_fallback_content(monkeypatch):
    """401/403 降级模板（含"AI服务暂未配置"标志）→ 同样判为 config_error，防假成功"""
    from app.agents.resource_agent import ResourceAgent

    svc = XinghuoService()
    agent = ResourceAgent(svc)
    fake_template = (
        "好的！关于「机器学习」的学习，我为你整理了一个学习框架：\n\n"
        "## 学习建议\n\n1. **基础知识** — 先了解核心概念和基本原理\n\n"
        "---\n*提示：AI服务暂未配置，请在 .env 中设置 DEEPSEEK_API_KEY。*"
    )
    monkeypatch.setattr(svc, "chat_completion", AsyncMock(return_value=fake_template))

    result = await agent.process({
        "resource_type": "document",
        "topic": "机器学习",
        "profile": {},
    })

    assert result["status"] == "config_error"
    assert "未配置" in result["message"]


async def test_orchestrator_propagates_config_error(orch, monkeypatch):
    """资源路径：chat_completion 抛 ConfigError → handle_message 返回 config_error"""
    from app.services.xinghuo import xinghuo_service

    monkeypatch.setattr(
        xinghuo_service, "chat_completion",
        AsyncMock(side_effect=ConfigError("LLM API key not configured")),
    )

    result = await orch.handle_message(
        user_id=1,
        message="帮我生成一份关于机器学习的文档",
        context={},
    )

    assert result["type"] == "config_error"
    assert result["agent"] == "resource"
    assert "未配置" in result["response"]
    assert result["data"]["status"] == "config_error"
