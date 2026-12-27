"""生成 108 例跨三领域标准评测集 backend/data/eval_cases_v2_96.json（9 主题 × 3 画像 × 4 资源类型）"""
from __future__ import annotations

import json
from pathlib import Path

PROFILES = {
    "P1": {
        "summary": "本科 CS 学生，理论强、代码经验中等、目标就业",
        "dimensions": {"education": "本科 CS", "experience": "中等", "goal": "就业", "learning_style": "理论+实操结合"},
        "expected_difficulty": "中级",
    },
    "P2": {
        "summary": "非 CS 工科零基础学习者，对数学公式易畏难，偏好通俗类比与分步示例",
        "dimensions": {"education": "非 CS 工科", "experience": "零基础", "goal": "入门认知", "learning_style": "类比+图解"},
        "expected_difficulty": "入门",
    },
    "P3": {
        "summary": "在职硕士转岗工程方向，关注选型对比、上线排错与生产可靠性",
        "dimensions": {"education": "在职硕士", "experience": "工程经验丰富", "goal": "转岗落地", "learning_style": "案例+清单"},
        "expected_difficulty": "进阶",
    },
}

TOPICS = [
    {"domain_id": "ai_intro", "chapter": "chapter_2", "topic": "搜索算法与启发式搜索", "core_points": ["启发式搜索"]},
    {"domain_id": "ai_intro", "chapter": "chapter_4", "topic": "机器学习过拟合与模型评估", "core_points": ["过拟合 / 灾难性遗忘", "评估指标"]},
    {"domain_id": "ai_intro", "chapter": "chapter_8", "topic": "深度强化学习与马尔可夫决策", "core_points": ["马尔可夫决策过程"]},
    {"domain_id": "ai_engineering", "chapter": "chapter_1", "topic": "Prompt 工程结构化模板", "core_points": ["system prompt", "few-shot", "温度"]},
    {"domain_id": "ai_engineering", "chapter": "chapter_2", "topic": "RAG 检索增强与混合召回", "core_points": ["检索增强生成", "分块", "重排序"]},
    {"domain_id": "ai_engineering", "chapter": "chapter_3", "topic": "LoRA/QLoRA 模型微调流程", "core_points": ["LoRA", "QLoRA", "指令微调"]},
    {"domain_id": "industrial_iot", "chapter": "chapter_1", "topic": "工业协议 Modbus/OPC UA 与断网续传", "core_points": ["Modbus TCP", "OPC UA", "断网续传"]},
    {"domain_id": "industrial_iot", "chapter": "chapter_2", "topic": "振动信号 FFT 与轴承包络解调", "core_points": ["峭度", "包络解调", "防数据泄露"]},
    {"domain_id": "industrial_iot", "chapter": "chapter_3", "topic": "预测性维护 RUL 与告警分级闭环", "core_points": ["RUL 预测", "告警分级"]},
]

RESOURCE_TYPES = [
    ("document", "学习文档"),
    ("lab_guide", "实操指南"),
    ("code_case", "代码案例"),
    ("quiz", "分阶测试题"),
]


def build_cases() -> list[dict]:
    cases = []
    for t in TOPICS:
        for pid, pinfo in PROFILES.items():
            for rtype, rlabel in RESOURCE_TYPES:
                cid = f"{pid}_{t['domain_id']}_{t['chapter']}_{rtype}"
                cases.append({
                    "id": cid,
                    "domain_id": t["domain_id"],
                    "profile_id": pid,
                    "profile": {
                        "summary": pinfo["summary"],
                        "dimensions": pinfo["dimensions"],
                    },
                    "topic": t["topic"],
                    "message": f"帮我生成一份「{t['topic']}」的{rlabel}，严格依据对应领域知识库内容并标注参考来源。",
                    "resource_type": rtype,
                    "chapter": t["chapter"],
                    "core_points": t["core_points"],
                    "expected_difficulty": pinfo["expected_difficulty"],
                })
    return cases


if __name__ == "__main__":
    out_path = Path(__file__).resolve().parent.parent / "data" / "eval_cases_v2_96.json"
    cases = build_cases()
    out_path.write_text(json.dumps(cases, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] Generated {len(cases)} cases -> {out_path}")
