"""入学测评 5 用例（spec §8.1）

mock 策略：
- 题库 JSON：测试用 monkeypatch.chdir + tmp_path，不动真实 data 目录
- LLM 动态追问：mock xinghuo_service.chat_completion
- DB 写入：跳过（集成层验证）
"""
import json
import pytest
from unittest.mock import AsyncMock

from app.services import entrance_test


@pytest.fixture
def fake_questions_file(tmp_path, monkeypatch):
    """写一个临时题库文件 + 把 CWD 切到 tmp_path"""
    data = {
        "questions": [
            {"id": f"q{i}", "chapter": f"chapter_{(i-1)//2 + 1}", "topic": "t",
             "stem": f"题{i}", "options": ["A", "B", "C", "D"], "answer": "B"}
            for i in range(1, 7)
        ]
    }
    p = tmp_path / "entrance_questions.json"
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    # 把题库路径切到 tmp_path
    monkeypatch.setattr(entrance_test, "QUESTIONS_PATH", p)
    return data


# ---------- 1. 题库加载 ----------

def test_load_questions_returns_six(fake_questions_file):
    """spec §8.1-1：题库加载 6 题，字段齐全"""
    qs = entrance_test.load_questions()
    assert len(qs) == 6
    required = {"id", "chapter", "topic", "stem", "options", "answer"}
    for q in qs:
        assert required <= set(q.keys())
        assert len(q["options"]) == 4


# ---------- 2. 评分正确 ----------

def test_score_answers_full():
    """6/6 = 100%"""
    questions = [
        {"id": "q1", "answer": "B"}, {"id": "q2", "answer": "A"},
        {"id": "q3", "answer": "C"}, {"id": "q4", "answer": "D"},
        {"id": "q5", "answer": "B"}, {"id": "q6", "answer": "A"},
    ]
    answers = {q["id"]: q["answer"] for q in questions}
    correct, total = entrance_test.score_answers(questions, answers)
    assert correct == 6
    assert total == 6


def test_score_answers_partial():
    """spec §8.1-2：4/6 = 67%"""
    questions = [{"id": f"q{i}", "answer": "B"} for i in range(6)]
    answers = {"q1": "B", "q2": "B", "q3": "B", "q4": "B", "q5": "A", "q6": "A"}
    correct, total = entrance_test.score_answers(questions, answers)
    assert correct == 4
    assert total == 6


def test_score_answers_missing():
    """1/6 = 17%（用户缺答算错）"""
    questions = [{"id": f"q{i}", "answer": "B"} for i in range(6)]
    answers = {"q1": "B"}  # 只答 1 题
    correct, total = entrance_test.score_answers(questions, answers)
    assert correct == 1
    assert total == 6


# ---------- 3. 维度映射 ----------

def test_map_score_to_level_boundaries():
    """spec §8.1-3：<50%→入门, 50-79%→中级, ≥80%→高级"""
    assert entrance_test.map_score_to_level(2, 6) == "入门"   # 33%
    assert entrance_test.map_score_to_level(3, 6) == "中级"   # 50%
    assert entrance_test.map_score_to_level(4, 6) == "中级"   # 67%
    assert entrance_test.map_score_to_level(5, 6) == "高级"   # 83%
    assert entrance_test.map_score_to_level(6, 6) == "高级"   # 100%


# ---------- 4. prior_* 维度构建 ----------

def test_build_prior_knowledge_emits_six_keys():
    """spec §8.1-4：输出 6 个 prior_* 键"""
    chapter_scores = {"chapter_1": 1.0, "chapter_2": 0.5, "chapter_3": 0.0}
    pk = entrance_test.build_prior_knowledge(
        score=4, total=6,
        profile={"summary": "本科 CS 学生", "dimensions": {"education": "本科", "experience": "中等"}},
        chapter_scores=chapter_scores,
    )
    assert set(pk.keys()) == {
        "prior_education", "prior_knowledge_level",
        "prior_strength", "prior_weakness",
        "prior_learning_style", "prior_major_alignment",
    }
    assert pk["prior_knowledge_level"] == "中级"  # 4/6 = 67%
    assert pk["prior_strength"] == "chapter_1"     # 满分章
    assert pk["prior_weakness"] == "chapter_3"     # 0 分章


# ---------- 5. 动态追问失败回退 ----------

async def test_dynamic_questions_fallback_on_llm_error(monkeypatch):
    """spec §8.1-5：LLM 抛异常 → 返回空 list，不抛"""
    # 构造一个会抛异常的 xinghuo_service
    bad_service = AsyncMock()
    bad_service.chat_completion.side_effect = RuntimeError("LLM 不可用")
    monkeypatch.setattr(entrance_test, "get_xinghuo_service", lambda: bad_service)

    result = await entrance_test.generate_dynamic_questions(
        prior_questions=[{"id": "q1", "topic": "t", "stem": "s"}],
        answers={"q1": "B"},
        profile={"summary": "本科 CS"},
        n=2,
    )
    assert result == []
