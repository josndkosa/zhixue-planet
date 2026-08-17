"""lab_guide 资源类型 6 个用例（Batch 1.1）

mock 策略：patch _call_llm 抓 prompt 字符串（同 test_resource_agent_adapt.py 风格），
orchestrator 用例用 conftest 的 orch fixture（纯同步分支，不调 LLM）。
"""
import pytest
from unittest.mock import patch


@pytest.fixture
def resource_agent(mock_xinghuo):
    from app.agents.resource_agent import ResourceAgent
    from app.services.xinghuo import XinghuoService
    _, _ = mock_xinghuo
    return ResourceAgent(XinghuoService())


def test_lab_guide_registered_in_resource_types(resource_agent):
    """resource_types dict 注册了 lab_guide 生成器"""
    assert "lab_guide" in resource_agent.resource_types
    assert callable(resource_agent.resource_types["lab_guide"])


async def test_lab_guide_prompt_contains_five_sections(resource_agent):
    """五段式 prompt：标题 + 5 个段落标题全部命中"""
    captured = {}

    async def fake_call_llm(user_message, system_prompt=None):
        captured["prompt"] = user_message
        return "五段式内容"

    with patch.object(resource_agent, "_call_llm", fake_call_llm):
        await resource_agent._generate_lab_guide("Python 环境搭建", {}, "chapter_1", "medium")

    p = captured["prompt"]
    for section in ["# 实操指南：", "## 目标", "## 环境准备",
                    "## 分步操作", "## 验证检查点", "## 常见报错排错"]:
        assert section in p, f"缺少段落标题: {section}"


async def test_lab_guide_prompt_contains_kb_source_marker(resource_agent):
    """带 kb_context 时，prompt 含"参考来源"指令（防幻觉）"""
    captured = {}

    async def fake_call_llm(user_message, system_prompt=None):
        captured["prompt"] = user_message
        return "内容"

    with patch.object(resource_agent, "_call_llm", fake_call_llm):
        await resource_agent._generate_lab_guide(
            "X", {}, "chapter_1", "medium", kb_context="知识库片段")

    assert "参考来源" in captured["prompt"]


async def test_lab_guide_hard_difficulty_adds_extension(resource_agent):
    """hard 难度 → prompt 含扩展应用指令（难度档适配）"""
    captured = {}

    async def fake_call_llm(user_message, system_prompt=None):
        captured["prompt"] = user_message
        return "内容"

    with patch.object(resource_agent, "_call_llm", fake_call_llm):
        await resource_agent._generate_lab_guide("X", {}, "chapter_1", "hard")

    assert "扩展应用" in captured["prompt"]


def test_orchestrator_detects_lab_guide_keyword(orch):
    """"实操指南"等关键词消息命中 lab_guide"""
    assert orch._detect_resource_type("帮我写一份 Python 环境搭建的实操指南") == "lab_guide"
    assert orch._detect_resource_type("给我一份 step by step 的操作指南") == "lab_guide"


def test_orchestrator_resource_type_name_lab_guide(orch):
    """_get_resource_type_name 映射 lab_guide → 实操指南"""
    assert orch._get_resource_type_name("lab_guide") == "实操指南"
