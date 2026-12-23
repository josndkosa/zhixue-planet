"""对话界面多智能体协作与辩论展示的 4 处 Bug 回归测试。

覆盖：
1. 终审 reject 重试时保留 debate 字段，且 debate.challenges 与 top-5 截断一致、补齐重试轨迹
2. 意图预检查补全资源词/动作词（不误伤非资源提问）+ LLM 缺 type 防御 + 类型识别顺序
3. 长生成 max_tokens/超时清晰提示 + JSON 后附带花括号文本的健壮提取 + chat 异常非空提示
4. answer 流式分片携带 agent 字段（供前端渲染真实智能体身份）
"""
import asyncio
import inspect
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.agents.base import BaseAgent
from app.services.xinghuo import Message, XinghuoService
from tests.test_sprint_p0 import api_test_client
from app.core.security import create_access_token


def _patch_intent(monkeypatch, orch, intent_type: str):
    m = AsyncMock(return_value={"type": intent_type, "confidence": 0.9, "details": "mock"})
    monkeypatch.setattr(orch, "_analyze_intent", m)
    return m


def _patch_agent_process(monkeypatch, orch, agent_name: str, *return_values):
    m = AsyncMock(side_effect=list(return_values))
    monkeypatch.setattr(getattr(orch, agent_name), "process", m)
    return m


# ---------- Bug 1: 重试保留 debate + top-5 同步 + 重试轨迹 ----------

async def test_review_reject_retry_preserves_debate_and_traces_retry(orch, mock_xinghuo, monkeypatch):
    """高风险资源走完辩论后，终审初审打回重试，最终结果必须保留 debate 且记录重写轨迹。"""
    _, _ = mock_xinghuo
    _patch_intent(monkeypatch, orch, "resource_request")
    _patch_agent_process(
        monkeypatch, orch, "resource_agent",
        {"status": "success", "resource_type": "document", "content": "初版内容", "metadata": {}},
        {"status": "success", "resource_type": "document", "content": "答辩修正内容", "metadata": {}},
        {"status": "success", "resource_type": "document", "content": "终审打回后重写内容", "metadata": {}},
    )
    _patch_agent_process(
        monkeypatch, orch, "challenge_agent",
        {
            "challenges": [{"quote": "某处断言", "issue": "超出知识库", "risk": "high"}],
            "summary": "发现 1 处高风险质疑",
        },
    )
    _patch_agent_process(
        monkeypatch, orch, "review_agent",
        {"status": "reject", "reasons": ["仍需补充知识库依据"], "report": {}, "evidence": []},
        {"status": "pass", "reasons": [], "report": {}, "evidence": ["kb/ch1"]},
    )

    with orch.trace_scope() as trace:
        result = await orch.handle_message(user_id=1, message="帮我生成一份机器学习文档", context={})

    assert result["data"]["content"] == "终审打回后重写内容"
    assert result["data"]["review"]["status"] == "pass"
    # 核心回归断言：重试替换 result 后 debate 不可丢失
    assert result["data"].get("debate") is not None
    assert len(result["data"]["debate"]["challenges"]) == 1
    assert result["data"]["debate"]["challenges"][0]["quote"] == "某处断言"

    actions = [(t["agent"], t["action"], t["status"]) for t in trace]
    assert ("review", "verify", "reject") in actions
    assert ("resource", "retry", "success") in actions
    assert ("review", "verify", "pass") in actions


async def test_debate_challenges_truncated_to_top5_in_result(orch, mock_xinghuo, monkeypatch):
    """质疑超过 5 条时，返回给前端的 debate.challenges 也应同步截断为按风险排序的 top 5。"""
    _, _ = mock_xinghuo
    _patch_intent(monkeypatch, orch, "resource_request")
    _patch_agent_process(
        monkeypatch, orch, "resource_agent",
        {"status": "success", "resource_type": "document", "content": "初版", "metadata": {}},
        {"status": "success", "resource_type": "document", "content": "修正版", "metadata": {}},
    )
    raw_challenges = [
        {"quote": f"low-{i}", "issue": "小问题", "risk": "low"} for i in range(4)
    ] + [
        {"quote": f"high-{i}", "issue": "大问题", "risk": "high"} for i in range(3)
    ]
    _patch_agent_process(
        monkeypatch, orch, "challenge_agent",
        {"challenges": raw_challenges, "summary": "共 7 条"},
    )
    _patch_agent_process(
        monkeypatch, orch, "review_agent",
        {"status": "pass", "reasons": [], "report": {}, "evidence": []},
    )

    result = await orch.handle_message(user_id=1, message="帮我生成一份机器学习文档", context={})
    returned = result["data"]["debate"]["challenges"]
    assert len(returned) == 5
    assert [c["risk"] for c in returned[:3]] == ["high", "high", "high"]


# ---------- Bug 2: 意图预检查 + LLM 缺 type 防御 + 类型检测 ----------

@pytest.mark.parametrize("message", [
    "给我出一套《RAG 系统搭建》的分阶测试题",
    "来一套《推荐系统》的分阶测试题",
    "帮我生成一份《分块策略》的实操指南",
    "帮我做一个梯度下降的教学动画",
    "给我出点 Quiz 题目",
    "来几道机器学习练习题",
    "画一个神经网络思维导图",
])
async def test_intent_precheck_matches_extended_resource_phrases(orch, mock_xinghuo, message):
    """常见资源生成口语（实操指南/分阶测试题/教学动画/Quiz/来一套等）应直接命中预检，不调 LLM。"""
    _, llm_mock = mock_xinghuo
    intent = await orch._analyze_intent(message, {})
    assert intent["type"] == "resource_request"
    llm_mock.assert_not_called()


@pytest.mark.parametrize("message", [
    "帮我分析一下测试成绩",
    "帮我规划学习路径",
    "帮我生成学习画像",
    "帮我讲解一下什么是过拟合",
])
async def test_intent_precheck_does_not_misclassify_non_resource_queries(orch, mock_xinghuo, message):
    """非资源生成请求不应被关键词预检误判为 resource_request。"""
    _, llm_mock = mock_xinghuo
    llm_mock.return_value = json.dumps({"type": "learning_question", "confidence": 0.9, "details": "ok"})
    intent = await orch._analyze_intent(message, {})
    assert intent["type"] == "learning_question"
    llm_mock.assert_called_once()


async def test_intent_llm_missing_type_falls_back_to_general(orch, mock_xinghuo):
    """LLM 返回缺少 type 字段的 JSON 时，不应抛 KeyError，应安全兜底为 general。"""
    _, llm_mock = mock_xinghuo
    llm_mock.return_value = "{}"
    intent = await orch._analyze_intent("随便聊聊今天天气", {})
    assert intent["type"] == "general"


def test_detect_resource_type_lab_guide_and_script(orch):
    """教程不再被 document 抢走，脚本单独出现能识别为 video_script。"""
    assert orch._detect_resource_type("帮我写一份 PyTorch 上手教程") == "lab_guide"
    assert orch._detect_resource_type("帮我写一份机器学习脚本") == "video_script"


# ---------- Bug 3: JSON 健壮解析 + 长生成配置 + 超时/空异常清晰文案 ----------

def test_extract_json_handles_trailing_braces_in_prose():
    """JSON 后面附带含花括号的说明文字时，仍应正确解析出首个完整 JSON 对象。"""
    raw = (
        '```json\n'
        '{"challenges": [{"quote": "A", "issue": "B", "risk": "high"}], "summary": "有 1 处问题"}\n'
        '```\n'
        '注：格式遵循 {quote, issue, risk} 规范。'
    )
    parsed = BaseAgent._extract_json(raw)
    assert parsed is not None
    assert len(parsed["challenges"]) == 1
    assert parsed["challenges"][0]["quote"] == "A"


def test_xinghuo_default_max_tokens_supports_long_resources():
    """默认 max_tokens 应足够容纳完整分阶测试题/长文档，避免 2048 频繁截断。"""
    sig = inspect.signature(XinghuoService.chat_completion)
    assert sig.parameters["max_tokens"].default >= 4096


async def test_xinghuo_timeout_error_has_descriptive_message():
    """aiohttp 超时时抛出的异常必须带可读文案，不能 str(e) == ''。"""
    svc = XinghuoService()
    svc.api_key = "sk-test-key"

    mock_session = MagicMock()
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=None)
    mock_session.post.side_effect = asyncio.TimeoutError()

    with patch("app.services.xinghuo.aiohttp.ClientSession", return_value=mock_session):
        with pytest.raises(TimeoutError) as exc_info:
            await svc.chat_completion([Message(role="user", content="hi")])

    assert str(exc_info.value).strip() != ""
    assert "超时" in str(exc_info.value)


async def test_challenge_parse_failure_marks_parse_error_and_traces_error(orch, mock_xinghuo, monkeypatch):
    """质疑 Agent 输出非法 JSON 时返回 parse_error=True，并在协同轨迹中标为 error 而非 none。"""
    _, llm_mock = mock_xinghuo
    _patch_intent(monkeypatch, orch, "resource_request")
    _patch_agent_process(
        monkeypatch, orch, "resource_agent",
        {"status": "success", "resource_type": "document", "content": "内容", "metadata": {}},
    )
    llm_mock.return_value = "这是一段被截断的非 JSON 输出"
    _patch_agent_process(
        monkeypatch, orch, "review_agent",
        {"status": "pass", "reasons": [], "report": {}, "evidence": []},
    )

    with orch.trace_scope() as trace:
        result = await orch.handle_message(user_id=1, message="帮我生成一份文档", context={})

    assert result["data"]["debate"]["challenges"] == []
    assert result["data"]["debate"].get("parse_error") is True
    assert ("challenge", "critique", "error") in [(t["agent"], t["action"], t["status"]) for t in trace]


async def test_chat_send_empty_exception_message_falls_back_to_type_name(monkeypatch):
    """底层抛出 str(e) 为空的异常时，SSE 错误消息应带异常类名而非裸冒号。"""
    from app.api import chat as chat_module

    monkeypatch.setattr(
        chat_module.orchestrator,
        "handle_message",
        AsyncMock(side_effect=asyncio.TimeoutError()),
    )

    async with api_test_client(include_chat=True) as (client, _):
        token = create_access_token({"sub": "1"})
        response = await client.post(
            "/send",
            headers={"Authorization": f"Bearer {token}"},
            json={"message": "帮我生成一份文档"},
        )

    assert response.status_code == 200
    events = [
        json.loads(line[6:])
        for line in response.text.splitlines()
        if line.startswith("data: ") and line[6:] != "[DONE]"
    ]
    msg_events = [e for e in events if e.get("type") == "message"]
    assert len(msg_events) == 1
    assert msg_events[0]["content"] != "处理消息时出现错误："
    assert "TimeoutError" in msg_events[0]["content"]


# ---------- Bug 4: answer 流式 chunk 携带真实 agent ----------

async def test_chat_send_answer_stream_includes_agent_name(monkeypatch):
    """learning_question 返回 answer 流式分片时，chunk 事件应携带后端真实的 agent 名称。"""
    from app.api import chat as chat_module

    monkeypatch.setattr(
        chat_module.orchestrator,
        "handle_message",
        AsyncMock(return_value={
            "type": "answer",
            "agent": "tutor",
            "response": "过拟合是指模型在训练集表现很好但泛化能力差。",
            "data": {},
        }),
    )

    async with api_test_client(include_chat=True) as (client, _):
        token = create_access_token({"sub": "1"})
        response = await client.post(
            "/send",
            headers={"Authorization": f"Bearer {token}"},
            json={"message": "什么是过拟合？"},
        )

    assert response.status_code == 200
    events = [
        json.loads(line[6:])
        for line in response.text.splitlines()
        if line.startswith("data: ") and line[6:] != "[DONE]"
    ]
    chunks = [e for e in events if e.get("type") == "chunk"]
    assert len(chunks) >= 1
    assert all(c.get("agent") == "tutor" for c in chunks)
