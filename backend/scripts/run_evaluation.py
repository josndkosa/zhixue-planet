"""评测集批处理执行（P0-9 spec §4）

走真实 LLM（不 mock）跑评测用例，产出三项指标。
- 复用 orchestrator.handle_message，与产品链路完全一致
- 每组 ~4 次 LLM 调用（生成→质疑→修正→终审）；低风险类型（exercises/mind_map）只走 2 次
- 断点续跑：每次跑完一条 case 立即写盘；中断后 --resume 跳过已完成的 case_id
- 输出：data/eval_report.json（每条 case 含完整输入/中间结果/指标）

用法：
  python scripts/run_evaluation.py                  # 全量 54 组
  python scripts/run_evaluation.py --limit 3        # 小批量试跑
  python scripts/run_evaluation.py --limit 10 --resume  # 续跑
"""
import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

# scripts/ 在 backend/ 下，import app.* 需要把 backend/ 加进 sys.path
BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

from app.agents.orchestrator import orchestrator  # noqa: E402
from app.services.eval_metrics import (  # noqa: E402
    aggregate_metrics,
    compute_coverage,
    is_fit_matched,
    is_hallucinated,
)

CASES_PATH = BACKEND_ROOT / "data" / "eval_cases.json"
REPORT_PATH = BACKEND_ROOT / "data" / "eval_report.json"


def _load_report(path: Path = None) -> dict:
    """已完成的 case 索引（id → entry），用于断点续跑"""
    path = path or REPORT_PATH
    if not path.exists():
        return {"cases": [], "metrics": {}}
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def _save_report(report: dict, path: Path = None) -> None:
    path = path or REPORT_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    # 重算汇总指标
    cases = report.get("cases", [])
    report["metrics"] = aggregate_metrics(cases)
    with path.open("w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)


async def run_case(case: dict) -> dict:
    """跑单条 case：调 orchestrator → 填入 result 字段"""
    user_id = 0  # 评测不落真实用户数据
    ctx = {
        "profile": case["profile"],
        "chapter": case["chapter"],
        "difficulty": case.get("expected_difficulty", "medium"),
        # 覆盖率修复：把 case 的核心知识点传给生成链，否则生成器不知道该覆盖什么
        "core_points": case.get("core_points") or [],
    }
    started = time.time()
    try:
        result = await orchestrator.handle_message(user_id, case["message"], ctx)
    except Exception as e:
        return {
            **case,
            "error": f"{type(e).__name__}: {e}",
            "elapsed_sec": round(time.time() - started, 2),
        }
    data = result.get("data") or {}
    return {
        **case,
        "content": data.get("content", ""),
        "debate": data.get("debate"),
        "review": data.get("review"),
        "elapsed_sec": round(time.time() - started, 2),
    }


def _print_one(idx: int, case: dict) -> None:
    """单条 case 跑完的简报"""
    if "error" in case:
        print(f"  [{idx}] ERROR {case['id']}: {case['error']}")
        return
    rev = case.get("review") or {}
    deb = case.get("debate") or {}
    n_chal = len(deb.get("challenges", []) or [])
    n_high = sum(1 for c in (deb.get("challenges") or []) if str(c.get("risk", "")).lower() == "high")
    cov = compute_coverage(case.get("content", ""), case.get("core_points", []))
    hallu = is_hallucinated(case)
    fit = is_fit_matched(case)
    print(
        f"  [{idx}] {case['id']}: "
        f"status={rev.get('status')} | challenges={n_chal}(high={n_high}) | "
        f"coverage={cov:.2f} | hallucinated={hallu} | fit={fit} | "
        f"{case.get('elapsed_sec', 0):.1f}s"
    )


def _print_metrics(metrics: dict) -> None:
    print()
    print("=== 汇总指标 ===")
    print(f"  总用例数：        {metrics['n_total']}")
    print(f"  幻觉率：          {metrics['hallucination_rate']:.2%}  (目标 <5%)")
    print(f"  适配准确率：      {metrics['adaptation_rate']:.2%}  (目标 ≥85%)")
    print(f"  核心知识点覆盖率：{metrics['coverage_rate']:.2%}  (目标 ≥90%)")
    targets = {
        "hallucination_rate": ("≤ 5%", 0.05, True),       # 越低越好
        "adaptation_rate": ("≥ 85%", 0.85, False),
        "coverage_rate": ("≥ 90%", 0.90, False),
    }
    print("--- vs 目标 ---")
    for key, (label, target, lower_is_better) in targets.items():
        v = metrics[key]
        if lower_is_better:
            ok = v <= target
        else:
            ok = v >= target
        mark = "OK" if ok else "FAIL"
        print(f"  [{mark}] {key}={v:.2%}  目标 {label}")


async def main():
    parser = argparse.ArgumentParser(description="P0-9 评测集批处理")
    parser.add_argument("--limit", type=int, default=0, help="只跑前 N 条（0 = 全量）")
    parser.add_argument("--resume", action="store_true", help="跳过已完成的 case_id（基于 --report 指定的报告）")
    parser.add_argument("--cases", type=str, default=str(CASES_PATH), help="评测集路径")
    parser.add_argument("--report", type=str, default=str(REPORT_PATH), help="报告输出路径")
    args = parser.parse_args()

    cases_path = Path(args.cases)
    report_path = Path(args.report)
    with cases_path.open(encoding="utf-8") as f:
        cases = json.load(f)
    if args.limit > 0:
        cases = cases[: args.limit]

    report = _load_report(report_path)
    done_ids = {c["id"] for c in report.get("cases", [])} if args.resume else set()
    todo = [c for c in cases if c["id"] not in done_ids]

    print(f"=== P0-9 评测执行 ===")
    print(f"用例数：{len(cases)}（待跑 {len(todo)}，已跳过 {len(done_ids)}）")
    print(f"输出：  {report_path}")
    print()

    started = time.time()
    for i, c in enumerate(todo, 1):
        print(f"[{i}/{len(todo)}] {c['id']}")
        entry = await run_case(c)
        # 计算并写入指标
        entry["hallucinated"] = is_hallucinated(entry)
        entry["fit_matched"] = is_fit_matched(entry)
        entry["coverage"] = compute_coverage(entry.get("content", ""), entry.get("core_points", []))
        report["cases"].append(entry)
        _save_report(report, report_path)
        _print_one(i, entry)

    total_sec = time.time() - started
    print()
    print(f"=== 全部完成，总耗时 {total_sec:.1f}s ===")
    metrics = aggregate_metrics(report["cases"])
    _print_metrics(metrics)


if __name__ == "__main__":
    asyncio.run(main())
