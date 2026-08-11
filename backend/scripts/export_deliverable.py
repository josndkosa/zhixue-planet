"""导出赛题测试数据交付物（P0-10 spec §3）

输入：eval_cases.json（含 profile/content/debate/review 的完整 case）
输出：data/deliverable/ 目录
  - README.md（交付索引 + P0-11 合规声明）
  - profiles.json（3 组画像特征）
  - kb_slice/README.md（指向知识库切片）
  - samples/sample_P1_本科CS.json + 2 more（完整输入输出示例）

不重跑 LLM——eval_cases 的 case 已含所有需要字段。
"""
import argparse
import json
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CASES = BACKEND_ROOT / "data" / "eval_report.json"
DEFAULT_OUT = BACKEND_ROOT / "data" / "deliverable"
KB_SLICE = BACKEND_ROOT / "knowledge_base" / "ai_engineering"

PROFILE_NAMES = {
    "P1": "本科CS",
    "P2": "非CS工科",
    "P3": "在职转岗",
}


def _select_samples(cases: list) -> dict:
    """spec §3.1：每个画像选一个 document case（pass + coverage 最高）"""
    samples = {}
    for case in cases:
        if case.get("resource_type") != "document":
            continue
        if case.get("review", {}).get("status") != "pass":
            continue
        pid = case.get("profile_id")
        if pid not in PROFILE_NAMES:
            continue
        prev = samples.get(pid)
        if prev is None or case.get("coverage", 0) > prev.get("coverage", 0):
            samples[pid] = case
    return samples


def _write_kb_slice(out_dir: Path) -> None:
    """spec §3.2：kb_slice/README.md 指向真实知识库目录"""
    kb_readme = out_dir / "kb_slice" / "README.md"
    kb_readme.parent.mkdir(parents=True, exist_ok=True)
    chapters = []
    index_path = KB_SLICE / "index.json"
    if index_path.exists():
        with index_path.open(encoding="utf-8") as f:
            data = json.load(f)
        chapters = [f"  - `{c['id']}` {c['title']}（{c['file']}）" for c in data.get("chapters", [])]
    kb_readme.write_text(
        "# 知识库切片\n\n"
        f"切片路径：`{KB_SLICE.relative_to(BACKEND_ROOT.parent)}`\n\n"
        "## 章节清单\n\n" + ("\n".join(chapters) if chapters else "（未找到 index.json）") + "\n\n"
        "## 切片范围\n\n"
        "本切片为赛题展示用 1 个垂直领域（AI 工程应用技能），覆盖 Prompt 工程、RAG 搭建、模型微调 3 章。\n\n"
        "## 数据合规\n\n"
        "切片内容为已校对的技术文档摘要，无真实用户数据。\n",
        encoding="utf-8",
    )


def _write_profiles(samples: dict, out_dir: Path) -> None:
    """spec §3.2：profiles.json 输出 3 组画像"""
    profiles = []
    for pid, case in samples.items():
        profiles.append({
            "profile_id": pid,
            "label": PROFILE_NAMES.get(pid, pid),
            "summary": case.get("profile", {}).get("summary", ""),
            "dimensions": case.get("profile", {}).get("dimensions", {}),
            "difficulty": case.get("expected_difficulty", ""),
        })
    (out_dir / "profiles.json").write_text(
        json.dumps(profiles, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _write_samples(samples: dict, out_dir: Path) -> None:
    """spec §3.3：单 sample 含输入画像 + 中间决策 + 最终资源"""
    samples_dir = out_dir / "samples"
    samples_dir.mkdir(parents=True, exist_ok=True)
    for pid, case in samples.items():
        label = PROFILE_NAMES.get(pid, pid)
        sample = {
            "case_id": case.get("id", ""),
            "input_profile": {
                "profile_id": pid,
                "label": label,
                "summary": case.get("profile", {}).get("summary", ""),
                "dimensions": case.get("profile", {}).get("dimensions", {}),
                "difficulty": case.get("expected_difficulty", ""),
            },
            "input_request": {
                "message": case.get("message", ""),
                "resource_type": case.get("resource_type", ""),
                "topic": case.get("topic", ""),
                "chapter": case.get("chapter", ""),
            },
            "multi_agent_trace": {
                "debate": case.get("debate", {}),
                "review": case.get("review", {}),
                "trace_summary": (
                    f"generate({case.get('resource_type')}) -> "
                    f"challenge({len(case.get('debate', {}).get('challenges', []))}) -> "
                    f"rebut({'yes' if case.get('debate', {}).get('challenges') else 'no'}) -> "
                    f"review({case.get('review', {}).get('status', 'unknown')})"
                ),
            },
            "generated_resource": {
                "resource_type": case.get("resource_type", ""),
                "content": case.get("content", ""),
                "coverage": case.get("coverage", 0),
                "hallucinated": case.get("hallucinated", False),
                "fit_matched": case.get("fit_matched", True),
            },
        }
        out_path = samples_dir / f"sample_{pid}_{label}.json"
        out_path.write_text(
            json.dumps(sample, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )


def _write_readme(samples: dict, out_dir: Path) -> None:
    """spec §4 + P0-11：交付索引 + 合规声明"""
    sample_lines = "\n".join(
        f"- `samples/sample_{pid}_{PROFILE_NAMES.get(pid, pid)}.json`（{PROFILE_NAMES.get(pid, pid)}）"
        for pid in samples
    )
    readme = (
        "# 测试数据交付物（P0-10 / 赛题形式 ③）\n\n"
        "## 交付结构\n\n"
        "```\n"
        "deliverable/\n"
        "├── README.md                 # 本文件（交付索引 + 数据合规声明）\n"
        "├── kb_slice/                 # 知识库切片\n"
        "│   └── README.md             #   → 指向 backend/knowledge_base/ai_engineering/\n"
        "├── profiles.json             # 3 组差异化画像（输入特征）\n"
        "└── samples/                  # 完整输入输出示例（每画像 1 个）\n"
        f"    {sample_lines}\n"
        "```\n\n"
        "## 对照赛题要求\n\n"
        "赛题形式 ③ 要求：\n"
        "- ✅ **1 个垂直领域专业知识库切片**（`kb_slice/`，指向 AI 工程技能 3 章）\n"
        "- ✅ **≥2 组差异化学习者画像**（3 组：本科 CS /非CS 工科 /在职转岗，差异化明显）\n"
        "- ✅ **完整输入输出示例**（每个 sample 含输入画像 + 多智能体协同决策中间数据 + 最终资源）\n\n"
        "## 数据合规声明（P0-11）\n\n"
        "1. **画像数据为合成数据**，由 `scripts/build_eval_dataset.py` 的 `PROFILES` 列表生成，\n"
        "   非任何真实用户信息，不涉及个人身份、隐私字段。\n"
        "2. **生成内容为评测产出**，来源 `data/eval_report.json`，仅用于赛题作品展示与演示。\n"
        "3. **不导出任何 `.env`/API key/真实用户身份字段**——导出脚本只读取评估指标与内容字段。\n"
        "4. **如需使用真实用户数据**，须先做去标识化 + 用户授权流程；本交付物不含真实数据。\n\n"
        "## 方法学\n\n"
        "多智能体协同链路：`resource.generate → challenge.critique → resource.rebut → review.verify`\n"
        "（资源生成师 → 质疑专家 → 答辩修正 → 内容审核裁判）。每个 sample 的\n"
        "`多智能体协同决策中间数据` 字段包含完整的质疑/答辩/裁决 trace，\n"
        "可用于演示视频的协同过程可视化。\n\n"
        "## 重新生成\n\n"
        "```bash\n"
        "cd backend && python scripts/export_deliverable.py\n"
        "```\n"
        "（无需重跑 LLM；读取 `data/eval_report.json` 已有数据。）\n"
    )
    (out_dir / "README.md").write_text(readme, encoding="utf-8")


def export(cases_path: Path, out_dir: Path) -> dict:
    """主入口：cases_path（支持 list 或 {cases: [...]}） + out_dir"""
    with cases_path.open(encoding="utf-8") as f:
        data = json.load(f)
    # 支持 eval_cases.json（list）或 eval_report.json（{cases: [...]})
    cases = data["cases"] if isinstance(data, dict) and "cases" in data else data
    samples = _select_samples(cases)
    out_dir.mkdir(parents=True, exist_ok=True)
    _write_kb_slice(out_dir)
    _write_profiles(samples, out_dir)
    _write_samples(samples, out_dir)
    _write_readme(samples, out_dir)
    return {
        "samples": {pid: case["id"] for pid, case in samples.items()},
        "out_dir": str(out_dir),
    }


def main():
    parser = argparse.ArgumentParser(description="P0-10 测试数据导出")
    parser.add_argument("--cases", type=str, default=str(DEFAULT_CASES), help="eval_report.json 路径（含 content/debate/review）")
    parser.add_argument("--out", type=str, default=str(DEFAULT_OUT), help="输出目录")
    args = parser.parse_args()

    cases_path = Path(args.cases)
    out_dir = Path(args.out)
    if not cases_path.exists():
        raise FileNotFoundError(f"未找到 {cases_path}")

    result = export(cases_path, out_dir)
    print(f"=== P0-10 导出完成 ===")
    print(f"输出目录：{result['out_dir']}")
    print(f"3 个画像样例：")
    for pid, case_id in result["samples"].items():
        print(f"  {pid}: {case_id}")


if __name__ == "__main__":
    main()