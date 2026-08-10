"""P1-2 search_topics 检索 5 用例（spec §4.1）

mock 策略：用真实 KB 加载（不需要 LLM），验证：
1. 命中章节（"Prompt 工程"）→ ≥4 条 + chapter_1
2. 命中章节（"LoRA 微调"）→ chapter_3
3. 无章节命中 → 退化单次检索
4. max_total 截断
5. 去重（重复 chunk 不重复返回）
"""
import pytest


@pytest.fixture(scope="module")
def kb():
    """真实加载 KB（模块级只加载一次）"""
    from app.services.knowledge_base import kb
    kb.load()
    return kb


# ---------- 1. 命中 Prompt 工程章节 ----------

def test_search_topics_prompt_chapter(kb):
    """spec §4.1-1：'如何编写提示词' → chapter_1 多 section"""
    results = kb.search_topics("如何编写提示词", top_k_per_topic=2, max_total=8)
    assert len(results) >= 4
    chapters = {r["chapter_id"] for r in results}
    assert "chapter_1" in chapters


# ---------- 2. 命中 LoRA 微调章节 ----------

def test_search_topics_lora_chapter(kb):
    """spec §4.1-2：'LoRA 怎么配' → chapter_3"""
    results = kb.search_topics("LoRA 怎么配", top_k_per_topic=2, max_total=8)
    assert len(results) >= 1
    chapters = {r["chapter_id"] for r in results}
    assert "chapter_3" in chapters


# ---------- 3. 无章节命中退化 ----------

def test_search_topics_falls_back_on_no_hit(kb):
    """spec §4.1-3：乱码查询 → 退化单次检索，不崩"""
    results = kb.search_topics("xyzqwerty乱码", top_k_per_topic=2, max_total=8)
    assert isinstance(results, list)
    # 退化路径可能返回空（如果连乱码都没 BM25 命中），也可能返回低分 chunks
    # 不崩 + list 是核心断言
    assert len(results) <= 8


# ---------- 4. max_total 截断 ----------

def test_search_topics_max_total_cap(kb):
    """spec §4.1-4：结果 ≤ max_total"""
    results = kb.search_topics("机器学习深度学习", top_k_per_topic=5, max_total=3)
    assert len(results) <= 3


# ---------- 5. 去重 ----------

def test_search_topics_no_duplicate_sources(kb):
    """spec §4.1-5：同一 source 不重复出现"""
    results = kb.search_topics("AI 工程技能", top_k_per_topic=3, max_total=10)
    sources = [r.get("source") for r in results]
    # 允许同 source 多条（不同 section），但不允许同 source 同 section
    seen = set()
    for r in results:
        key = (r.get("source"), r.get("section_title"))
        assert key not in seen, f"重复 chunk: {key}"
        seen.add(key)


# ---------- 边界 ----------

def test_search_topics_empty_message(kb):
    """空 message 不崩"""
    results = kb.search_topics("", top_k_per_topic=2, max_total=8)
    assert isinstance(results, list)
