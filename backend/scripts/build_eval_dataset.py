"""评测数据集构建（P0-9 spec §2.5）

读取 knowledge_base/ai_engineering/index.json，按 §2.1-2.4 规则生成评测用例。
- 3 画像 × 3 章 × 4 知识点 × 1 类型（document） = 36
- 3 画像 × 3 章 × 1 知识点（code_case） = 9
- 3 画像 × 3 章 × 1 知识点（exercises） = 9
- 共 54 组

可重复：--seed 固定，输出确定。
输出：data/eval_cases.json
"""
import argparse
import json
import os
import random
import sys
from pathlib import Path

# scripts/ 在 backend/ 下
BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

from app.services.build_helpers import _extract_concepts

# 默认优先使用 ai_engineering（已沉淀的评测口径）；若已移至 _disabled/ 则回退到 ai_intro
_DEFAULT_KB_CANDIDATES = ["ai_engineering", "ai_intro"]
KB_INDEX: Path | None = None
for _name in _DEFAULT_KB_CANDIDATES:
    _candidate = BACKEND_ROOT / "knowledge_base" / _name / "index.json"
    if _candidate.exists():
        KB_INDEX = _candidate
        break
if KB_INDEX is None:
    KB_INDEX = BACKEND_ROOT / "knowledge_base" / "ai_engineering" / "index.json"
OUT_PATH = BACKEND_ROOT / "data" / "eval_cases.json"

# spec §2.1：3 组差异化画像
PROFILES = [
    {
        "profile_id": "P1",
        "summary": "本科 CS 学生，理论强、代码经验中等、目标就业",
        "background": "本科 / 计算机",
        "level": "中级",
        "traits": ["理论扎实", "代码经验中等", "目标就业导向"],
        "dimensions": {
            "education": "本科 CS",
            "experience": "中等",
            "goal": "就业",
            "learning_style": "理论+实操结合",
        },
    },
    {
        "profile_id": "P2",
        "summary": "非 CS 工科生，零基础、需要逐步引导、怕抽象",
        "background": "本科 / 机械",
        "level": "入门",
        "traits": ["零基础", "需逐步引导", "怕抽象概念"],
        "dimensions": {
            "education": "本科 工科（非CS）",
            "experience": "零",
            "goal": "理解概念",
            "learning_style": "循序渐进+具体例子",
        },
    },
    {
        "profile_id": "P3",
        "summary": "在职转岗硕士，有业务经验、缺系统理论、要实操",
        "background": "硕士 / 管理",
        "level": "中高级",
        "traits": ["业务经验丰富", "缺系统理论", "看重实操落地"],
        "dimensions": {
            "education": "硕士 管理",
            "experience": "丰富",
            "goal": "转岗 AI 工程",
            "learning_style": "案例驱动",
        },
    },
]


def _topic_message(topic: str, resource_type: str) -> str:
    """生成给 orchestrator 的用户消息（与 smoke 一致的口吻）

    P0-9 修复 v2：末尾加显式 directive 堵 LLM 注水冲动（之前跑 adaptation 80% 掉原因：生成器强制覆盖全章 4 概念 → 跑偏用户问题）
    """
    type_to_phrase = {
        "document": "学习文档",
        "code_case": "代码实操案例",
        "exercises": "练习题目",
        "mind_map": "思维导图",
    }
    phrase = type_to_phrase.get(resource_type, "学习资源")
    return f"帮我生成一份「{topic}」的{phrase}。请只讲解用户指定的主题本身，不要扩展或提及无关概念。"


def build_cases(seed: int = 42) -> list[dict]:
    """按 spec §2.4 规则生成 54 组评测用例"""
    if not KB_INDEX.exists():
        raise FileNotFoundError(f"未找到 {KB_INDEX}")
    with KB_INDEX.open(encoding="utf-8") as f:
        kb = json.load(f)

    chapters = kb["chapters"]
    rng = random.Random(seed)
    cases: list[dict] = []

    # P1-2：每章加载 md 文本 → _extract_concepts 抽出真实概念术语
    chapter_concepts: dict[str, list[str]] = {}
    for chap in chapters:
        chapter_md_path = KB_INDEX.parent / chap["file"]
        if chapter_md_path.exists():
            chapter_concepts[chap["id"]] = _extract_concepts(
                chapter_md_path.read_text(encoding="utf-8")
            )
        else:
            chapter_concepts[chap["id"]] = list(chap["topics"])  # 兜底

    # 覆盖率修复：topic → 相关概念的人工核对映射（避免"整章 4 概念覆盖"逼生成器注水）
    # 12 个 topic 各 1-3 个相关概念；metric 同步按此口径
    # P0-9 映射修正：评测方法 → chapter_1 §1.5 验证方法（评测/评估/指标）；
    #                数据准备 → chapter_3 §3.4 步骤 2（数据质量/清洗/去重）
    topic_to_concepts: dict[str, list[str]] = {
        # chapter_1: [system prompt, few-shot, 约束生成, 温度]
        "提示词结构": ["system prompt", "few-shot"],
        "角色设定": ["system prompt"],
        "约束生成": ["约束生成", "system prompt"],
        "评测方法": ["评测方法", "评估指标"],  # §1.5 验证方法
        # chapter_2: [检索增强生成, 分块, 嵌入, 重排序, 检索评估]
        "检索链路": ["检索增强生成", "分块", "嵌入"],
        "分块策略": ["分块", "检索增强生成"],
        "重排序": ["重排序", "检索增强生成"],
        "评估指标": ["检索评估"],
        # chapter_3: [全量微调, LoRA, QLoRA, 指令微调, 过拟合 / 灾难性遗忘]
        "数据准备": ["数据准备", "数据质量"],  # §3.4 步骤 2
        "LoRA 配置": ["LoRA", "QLoRA"],
        "训练监控": ["过拟合 / 灾难性遗忘"],
        "评测与上线": ["过拟合 / 灾难性遗忘", "全量微调"],
    }

    # 1) document 全覆盖：3 画像 × 3 章 × 4 知识点 = 36
    for prof in PROFILES:
        for chap in chapters:
            for topic in chap["topics"]:
                case_id = f"{prof['profile_id']}_{chap['id']}_{topic}_document"
                cases.append({
                    "id": case_id,
                    "profile_id": prof["profile_id"],
                    "profile": {
                        "summary": prof["summary"],
                        "dimensions": prof["dimensions"],
                    },
                    "topic": topic,
                    "message": _topic_message(topic, "document"),
                    "resource_type": "document",
                    "chapter": chap["id"],
                    "core_points": topic_to_concepts.get(topic, chapter_concepts[chap["id"]]),
                    "expected_difficulty": prof["level"],
                })

    # 2) code_case 抽 9：3 画像 × 3 章，每章抽 1 知识点
    for prof in PROFILES:
        for chap in chapters:
            topic = rng.choice(chap["topics"])
            case_id = f"{prof['profile_id']}_{chap['id']}_{topic}_code_case"
            cases.append({
                "id": case_id,
                "profile_id": prof["profile_id"],
                "profile": {
                    "summary": prof["summary"],
                    "dimensions": prof["dimensions"],
                },
                "topic": topic,
                "message": _topic_message(topic, "code_case"),
                "resource_type": "code_case",
                "chapter": chap["id"],
                "core_points": topic_to_concepts.get(topic, chapter_concepts[chap["id"]]),
                "expected_difficulty": prof["level"],
            })

    # 3) exercises 抽 9：3 画像 × 3 章，每章抽 1 知识点
    for prof in PROFILES:
        for chap in chapters:
            topic = rng.choice(chap["topics"])
            case_id = f"{prof['profile_id']}_{chap['id']}_{topic}_exercises"
            cases.append({
                "id": case_id,
                "profile_id": prof["profile_id"],
                "profile": {
                    "summary": prof["summary"],
                    "dimensions": prof["dimensions"],
                },
                "topic": topic,
                "message": _topic_message(topic, "exercises"),
                "resource_type": "exercises",
                "chapter": chap["id"],
                "core_points": topic_to_concepts.get(topic, chapter_concepts[chap["id"]]),
                "expected_difficulty": prof["level"],
            })

    return cases


def main():
    parser = argparse.ArgumentParser(description="构建评测数据集")
    parser.add_argument("--seed", type=int, default=42, help="随机种子（默认 42，结果可重复）")
    parser.add_argument("--out", type=str, default=str(OUT_PATH), help="输出路径")
    args = parser.parse_args()

    cases = build_cases(seed=args.seed)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(cases, f, ensure_ascii=False, indent=2)

    # 摘要
    by_type: dict[str, int] = {}
    by_profile: dict[str, int] = {}
    for c in cases:
        by_type[c["resource_type"]] = by_type.get(c["resource_type"], 0) + 1
        by_profile[c["profile_id"]] = by_profile.get(c["profile_id"], 0) + 1
    print(f"=== 已生成 {len(cases)} 组评测用例 ===")
    print(f"输出：{out_path}")
    print(f"按类型：{by_type}")
    print(f"按画像：{by_profile}")
    if len(cases) < 50:
        print(f"⚠️  组数 {len(cases)} < 50（spec §2 要求 ≥50）")
    # 三画像断言
    for p in ("P1", "P2", "P3"):
        assert p in by_profile, f"缺失画像 {p}"


if __name__ == "__main__":
    main()
