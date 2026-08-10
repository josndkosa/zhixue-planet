"""入学测评业务逻辑（P0-4 spec §4-7）

纯函数（评分/映射/构建） + LLM 动态追问（失败回退）。
"""
import json
import re
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[2]
QUESTIONS_PATH = BACKEND_ROOT / "data" / "entrance_questions.json"

# <0.5 入门, 0.5-0.79 中级, ≥0.8 高级
LEVEL_THRESHOLDS = (0.5, 0.8)

EXPERIENCE_TO_STYLE = {
    "零": "循序渐进+具体例子",
    "中等": "理论+实操结合",
    "丰富": "案例驱动",
}

LEVEL_TO_ALIGNMENT = {
    "入门": "弱",
    "中级": "中",
    "高级": "强",
}


def get_xinghuo_service():
    """LLM 服务获取（测试可 monkeypatch）"""
    from app.services.xinghuo import xinghuo_service
    return xinghuo_service


def load_questions() -> list[dict]:
    """加载 6 题静态题库"""
    if not QUESTIONS_PATH.exists():
        raise FileNotFoundError(f"题库不存在: {QUESTIONS_PATH}")
    with QUESTIONS_PATH.open(encoding="utf-8") as f:
        data = json.load(f)
    return data["questions"]


def score_answers(questions: list[dict], answers: dict) -> tuple[int, int]:
    """评分：返回 (答对数, 总数)。未答算错。"""
    correct = sum(1 for q in questions if answers.get(q["id"]) == q["answer"])
    return correct, len(questions)


def map_score_to_level(score: int, total: int) -> str:
    """正确率 → 入门 / 中级 / 高级"""
    if total <= 0:
        return "入门"
    pct = score / total
    if pct < LEVEL_THRESHOLDS[0]:
        return "入门"
    if pct < LEVEL_THRESHOLDS[1]:
        return "中级"
    return "高级"


def build_prior_knowledge(
    score: int,
    total: int,
    profile: dict,
    chapter_scores: dict,
) -> dict:
    """根据 score + profile + 各章得分构建 6 个 prior_* 维度"""
    dims = profile.get("dimensions", {}) or {}
    # 优先取已有的 prior_education（注册表单写入），再 fallback 到 education/summary
    education = (
        dims.get("prior_education")
        or dims.get("education")
        or profile.get("summary", "未知")
    )
    sorted_chapters = sorted(chapter_scores.items(), key=lambda x: x[1], reverse=True)
    strength = sorted_chapters[0][0] if sorted_chapters else "未识别"
    weakness = sorted_chapters[-1][0] if sorted_chapters else "未识别"
    exp = str(dims.get("experience", ""))
    style = EXPERIENCE_TO_STYLE.get(exp, "理论+实操结合")
    level = map_score_to_level(score, total)
    alignment = LEVEL_TO_ALIGNMENT[level]
    return {
        "prior_education": str(education),
        "prior_knowledge_level": level,
        "prior_strength": strength,
        "prior_weakness": weakness,
        "prior_learning_style": style,
        "prior_major_alignment": alignment,
    }


def _chapter_scores(questions: list[dict], answers: dict) -> dict:
    """计算每章正确率"""
    by_chap: dict[str, list[int]] = {}
    for q in questions:
        by_chap.setdefault(q["chapter"], []).append(
            1 if answers.get(q["id"]) == q["answer"] else 0
        )
    return {ch: (sum(v) / len(v) if v else 0.0) for ch, v in by_chap.items()}


async def generate_dynamic_questions(
    prior_questions: list,
    answers: dict,
    profile: dict,
    n: int = 2,
) -> list:
    """LLM 基于前 6 题答对率自适应追问 n 题。失败回退：返回空 list。"""
    service = get_xinghuo_service()
    total = len(prior_questions)
    correct = sum(1 for q in prior_questions if answers.get(q["id"]) == q.get("answer"))
    pct = (correct / total) if total else 0

    prompt = (
        f"你是入学测评出题官。学生已答完 {total} 题，正确率 {pct:.0%}。\n"
        f"学生画像：{profile.get('summary', '')}\n\n"
        f"请根据答题表现生成 {n} 道自适应追问题：\n"
        f"- 正确率 ≥80%：1 道拔高题 + 1 道综合应用题\n"
        f"- 正确率 50-79%：1 道巩固题 + 1 道拔高题\n"
        f"- 正确率 <50%：1 道降维解释题 + 1 道巩固题\n\n"
        f"严格按 JSON 数组返回：[{{\"id\":\"d1\",\"stem\":\"...\","
        f"\"options\":[\"A\",\"B\",\"C\",\"D\"],\"answer\":\"A\"}}]"
    )
    try:
        response = await service.chat_completion(prompt)
        m = re.search(r"\[.*\]", response, re.DOTALL)
        if m:
            return json.loads(m.group(0))[:n]
        return []
    except Exception:
        return []


def grade_full(
    questions: list[dict],
    answers: dict,
    profile: dict,
) -> tuple[int, int, dict]:
    """端到端：评分 → 维度映射 → 6 个 prior_*。返回 (score, total, prior_knowledge)。"""
    score, total = score_answers(questions, answers)
    chapter_scores = _chapter_scores(questions, answers)
    pk = build_prior_knowledge(score, total, profile, chapter_scores)
    return score, total, pk
