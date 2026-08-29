"""_extract_concepts 抽取函数 4 用例（spec §4）

核心点覆盖率修正：把 core_points 从 chapter topics（4 个抽象标签）
改为"## X.3 核心概念"段落的加粗术语（真实概念术语，更易命中）。
"""
import pytest


def _md(concepts_section: str) -> str:
    """构造带'## X.3 核心概念'段的最小 chapter md"""
    return f"""# 第 1 章

## 1.1 学习目标

略

## 1.3 核心概念

{concepts_section}

## 1.4 实操步骤

步骤 1：先做这个
步骤 2：再做那个
"""


# ---------- 1. 概念术语全部命中 ----------

def test_extracts_bold_terms_from_core_concepts_section():
    """spec §4-1：4 个概念术语都能正确抽取"""
    md = _md(
        "- **system prompt（系统提示）**：设定角色\n"
        "- **few-shot（少样本）**：给 2-3 个示例\n"
        "- **约束生成**：必须/禁止指令\n"
        "- **温度（temperature）**：主流 0-1\n"
    )
    from app.services.build_helpers import _extract_concepts
    concepts = _extract_concepts(md)
    assert len(concepts) >= 4
    joined = " ".join(concepts)
    # 关键术语必须出现（清理后）
    assert "system prompt" in joined.lower() or "system" in joined.lower()
    assert "few-shot" in joined.lower() or "few" in joined.lower()
    assert "约束生成" in joined
    assert "温度" in joined or "temperature" in joined.lower()


# ---------- 2. 清理：去 ** 去 （...） 注 ----------

def test_strips_markdown_bold_and_chinese_notes():
    """spec §4-3：清除 ** 加粗标记和（...）中文注释"""
    md = _md("- **RAG（检索增强生成）**：生成前先检索\n")
    from app.services.build_helpers import _extract_concepts
    concepts = _extract_concepts(md)
    joined = " ".join(concepts)
    assert "**" not in joined, "应去除加粗标记"
    assert "（" not in joined and "）" not in joined, "应去除中文注释括号"
    assert "RAG" in joined


# ---------- 3. 过滤"步骤"开头的项 ----------

def test_filters_step_prefix_items():
    """spec §4-3：'步骤 1：...' 不应被抽取"""
    md = _md(
        "- **RAG**：检索增强\n"
        "- **步骤 1：明确任务类型**：判断任务\n"  # 这是 1.4 段落里的，不该混入
    )
    from app.services.build_helpers import _extract_concepts
    concepts = _extract_concepts(md)
    joined = " ".join(concepts)
    assert "RAG" in joined
    assert "步骤" not in joined, "应过滤 步骤 开头的项"


# ---------- 4. 去重 ----------

def test_dedupes_repeated_concepts():
    """同一概念出现多次只保留 1 份"""
    md = _md(
        "- **RAG**：检索增强\n"
        "- **重排序（rerank）**：重排\n"
        "- **RAG**：重复一遍\n"
    )
    from app.services.build_helpers import _extract_concepts
    concepts = _extract_concepts(md)
    assert concepts.count("RAG") == 1, f"RAG 重复出现，实际：{concepts}"


# ---------- 5. 真实 chapter 1 集成测试 ----------

def test_real_chapter_1_extracts_clean_concepts():
    """实际 chapter_1.md 抽出 ≥3 个干净概念术语"""
    from pathlib import Path
    chapter_path = (
        Path(__file__).resolve().parents[1]
        / "knowledge_base" / "_disabled" / "ai_engineering" / "chapters" / "chapter_1.md"
    )
    if not chapter_path.exists():
        pytest.skip("ai_engineering 章节已移出主知识库，待人工复核")
    md = chapter_path.read_text(encoding="utf-8")
    from app.services.build_helpers import _extract_concepts
    concepts = _extract_concepts(md)
    assert len(concepts) >= 3, f"应至少 3 个概念，实际 {len(concepts)}: {concepts}"
    # 不应含 ** 或 步骤
    joined = " ".join(concepts)
    assert "**" not in joined
    assert "步骤" not in joined
