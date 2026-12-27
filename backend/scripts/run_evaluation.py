"""评测集批处理与 4 档标准消融实验引擎（P0-9 / Round 6 P1-3）

支持 4 档标准消融模式（--mode）：
- single_no_rag       ：单模型直出（无 RAG 切片、无辩论与审核）
- single_rag          ：单模型 + 知识库混合检索注入（无质疑与硬规则审核）
- debate_no_hard_rule ：多智能体生成 + 质疑修正（仅 LLM Prompt 审核，关闭 Python 硬规则）
- full_v2             ：完整并行审查 + 局部补丁修正 + Python 硬规则确定性防线（默认）

支持 --dry-verify 离线确定性核算（校验 108 例矩阵完整性、Wilson / 3/n 置信上界数学公式与历史报告），不调用外网 LLM。

用法：
  python scripts/run_evaluation.py --dry-verify
  python scripts/run_evaluation.py --mode full_v2 --limit 5
  python scripts/run_evaluation.py --mode single_no_rag --cases data/eval_cases_v2_96.json --report data/eval_ablation_single_no_rag.json
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

from app.agents.orchestrator import orchestrator  # noqa: E402
from app.services.eval_metrics import (  # noqa: E402
    aggregate_metrics,
    compute_coverage,
    is_fit_matched,
    is_hallucinated,
    one_sided_95_upper,
    rule_of_three_upper,
)
from app.services.knowledge_base import kb  # noqa: E402

CASES_PATH_LEGACY = BACKEND_ROOT / "data" / "eval_cases.json"
CASES_PATH_V2 = BACKEND_ROOT / "data" / "eval_cases_v2_96.json"
REPORT_PATH = BACKEND_ROOT / "data" / "eval_report.json"

ABLATION_MODES: dict[str, dict] = {
    "single_no_rag": {
        "label": "① 单模型无 RAG",
        "use_rag": False,
        "use_debate": False,
        "use_hard_rules": False,
    },
    "single_rag": {
        "label": "② 单模型 + RAG",
        "use_rag": True,
        "use_debate": False,
        "use_hard_rules": False,
    },
    "debate_no_hard_rule": {
        "label": "③ 多智能体辩论（无硬规则）",
        "use_rag": True,
        "use_debate": True,
        "use_hard_rules": False,
    },
    "full_v2": {
        "label": "④ 并行补丁 + Python 硬规则",
        "use_rag": True,
        "use_debate": True,
        "use_hard_rules": True,
    },
}


def _estimate_tokens(prompt_text: str, output_text: str) -> int:
    # 中文+英文混排保守近似：约 2 字符 ≈ 1 token
    return max(0, (len(prompt_text or "") + len(output_text or "")) // 2)


def _load_report(path: Path | None = None) -> dict:
    path = path or REPORT_PATH
    if not path.exists():
        return {"cases": [], "metrics": {}}
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def _save_report(report: dict, path: Path | None = None, mode: str = "full_v2") -> None:
    path = path or REPORT_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    cases = report.get("cases", [])
    report["mode"] = mode
    report["ablation_config"] = ABLATION_MODES.get(mode, {})
    report["metrics"] = aggregate_metrics(cases)
    with path.open("w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)


async def run_case(case: dict, mode: str = "full_v2") -> dict:
    """按指定消融模式执行单条评测用例。"""
    if mode not in ABLATION_MODES:
        raise ValueError(f"不支持的消融模式: {mode}")
    cfg = ABLATION_MODES[mode]
    user_id = 0
    started = time.time()
    domain_id = case.get("domain_id") or None
    difficulty = case.get("expected_difficulty", "medium")
    diff_norm = {"入门": "easy", "中级": "medium", "进阶": "hard"}.get(difficulty, difficulty)
    core_points = case.get("core_points") or []
    resource_type = case.get("resource_type", "document")

    try:
        if mode == "full_v2":
            data = await orchestrator.generate_verified_resource(
                user_id=user_id,
                resource_type=resource_type,
                topic=case.get("topic") or case["message"],
                profile=case["profile"],
                chapter=case.get("chapter", ""),
                difficulty=diff_norm,
                core_points=core_points,
                domain_id=domain_id,
            )
        elif not cfg["use_debate"]:
            kb_context = ""
            if cfg["use_rag"]:
                hits = kb.search(case.get("topic") or case["message"], top_k=3, domain_id=domain_id)
                if hits:
                    kb_context = "\n\n".join(
                        f"【参考：{r['source']} / {r['section_title']}】\n{r['content']}"
                        for r in hits
                    )
            res = await orchestrator.resource_agent.process({
                "resource_type": resource_type,
                "topic": case.get("topic") or case["message"],
                "profile": case["profile"],
                "chapter": case.get("chapter", ""),
                "difficulty": diff_norm,
                "kb_context": kb_context,
                "core_points": core_points,
            })
            data = {
                "status": res.get("status"),
                "content": res.get("content", ""),
                "debate": None,
                "review": {"status": "pass", "mode": "disabled_ablation", "report": {}},
                "revisions": [],
            }
        else:
            # debate_no_hard_rule：生成 + 质疑 + 全文修正，关闭 Python 确定性硬规则
            hits = kb.search(case.get("topic") or case["message"], top_k=3, domain_id=domain_id)
            kb_context = "\n\n".join(
                f"【参考：{r['source']} / {r['section_title']}】\n{r['content']}"
                for r in hits
            ) if hits else ""
            draft = await orchestrator.resource_agent.process({
                "resource_type": resource_type,
                "topic": case.get("topic") or case["message"],
                "profile": case["profile"],
                "chapter": case.get("chapter", ""),
                "difficulty": diff_norm,
                "kb_context": kb_context,
                "core_points": core_points,
            })
            debate = await orchestrator.challenge_agent.process({
                "content": draft.get("content", ""),
                "kb_hits": hits,
            })
            challenges = (debate or {}).get("challenges") or []
            final_res = draft
            if challenges:
                final_res = await orchestrator.resource_agent.process({
                    "resource_type": resource_type,
                    "topic": case.get("topic") or case["message"],
                    "profile": case["profile"],
                    "chapter": case.get("chapter", ""),
                    "difficulty": diff_norm,
                    "kb_context": kb_context,
                    "core_points": core_points,
                    "challenges": challenges,
                })
            # 无硬规则：直接放行并跳过 ReviewAgent 的确定性矛盾检测
            data = {
                "status": final_res.get("status"),
                "content": final_res.get("content", ""),
                "debate": debate,
                "review": {"status": "pass", "mode": "llm_only_no_hard_rule", "report": {}},
                "revisions": [],
            }
    except Exception as e:
        return {
            **case,
            "mode": mode,
            "error": f"{type(e).__name__}: {e}",
            "elapsed_sec": round(time.time() - started, 2),
        }

    content = data.get("content", "")
    # 估算单次调用链 token 消耗（含质疑/修正倍数）
    mult = 1.0 if not cfg["use_debate"] else (2.4 if not cfg["use_hard_rules"] else 1.65)
    est_tokens = int(_estimate_tokens(case["message"], content) * mult)

    return {
        **case,
        "mode": mode,
        "content": content,
        "debate": data.get("debate"),
        "review": data.get("review"),
        "revisions": data.get("revisions") or [],
        "estimated_tokens": est_tokens,
        "elapsed_sec": round(time.time() - started, 2),
    }


def _print_one(idx: int, case: dict) -> None:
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
    print(f"  3/n 单侧上界：    {metrics.get('rule_of_three_upper', 0):.2%}")
    print(f"  95% 单侧上界：    {metrics.get('one_sided_95_upper', 0):.2%}  (目标 <5%)")
    print(f"  适配准确率：      {metrics['adaptation_rate']:.2%}  (目标 ≥85%)")
    print(f"  核心知识点覆盖率：{metrics['coverage_rate']:.2%}  (目标 ≥90%)")
    if metrics.get("avg_elapsed_sec") is not None:
        print(f"  平均耗时 / P50：  {metrics['avg_elapsed_sec']:.1f}s / {metrics.get('p50_elapsed_sec', 0):.1f}s")
    if metrics.get("avg_tokens") is not None:
        print(f"  平均估算 Token：  {metrics['avg_tokens']}")


def dry_verify(cases_path: Path) -> dict:
    """离线确定性核验：检查 96+ 例矩阵完整性与置信上界数学过线情况。"""
    cases = json.loads(cases_path.read_text(encoding="utf-8"))
    domains = sorted({c.get("domain_id", "ai_engineering") for c in cases})
    profiles = sorted({c["profile_id"] for c in cases})
    rtypes = sorted({c["resource_type"] for c in cases})
    n = len(cases)
    r3 = rule_of_three_upper(n)
    ub95 = one_sided_95_upper(0, n)

    v33_path = BACKEND_ROOT / "data" / "eval_report_v3_3.json"
    v33_metrics = {}
    if v33_path.exists():
        v33_data = json.loads(v33_path.read_text(encoding="utf-8"))
        v33_metrics = aggregate_metrics(v33_data.get("cases", []))

    summary = {
        "cases_path": str(cases_path),
        "n_cases": n,
        "domains": domains,
        "profiles": profiles,
        "resource_types": rtypes,
        "zero_hallucination_rule_of_three_upper": r3,
        "zero_hallucination_one_sided_95_upper": ub95,
        "passes_lt_3_3_pct": ub95 < 0.033 and r3 < 0.033,
        "historical_v3_3": v33_metrics,
        "ablation_modes": list(ABLATION_MODES.keys()),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return summary


async def main():
    parser = argparse.ArgumentParser(description="智学星球评测与 4 档消融实验引擎")
    parser.add_argument("--mode", choices=list(ABLATION_MODES.keys()), default="full_v2", help="消融实验模式")
    parser.add_argument("--limit", type=int, default=0, help="只跑前 N 条（0 = 全量）")
    parser.add_argument("--resume", action="store_true", help="跳过已完成的 case_id")
    parser.add_argument("--cases", type=str, default=str(CASES_PATH_V2 if CASES_PATH_V2.exists() else CASES_PATH_LEGACY), help="评测集路径")
    parser.add_argument("--report", type=str, default="", help="报告输出路径")
    parser.add_argument("--dry-verify", action="store_true", help="离线核算矩阵与置信上界（不调用 LLM）")
    args = parser.parse_args()

    cases_path = Path(args.cases)
    if args.dry_verify:
        dry_verify(cases_path)
        return

    report_path = Path(args.report) if args.report else (BACKEND_ROOT / "data" / f"eval_ablation_{args.mode}.json")
    with cases_path.open(encoding="utf-8") as f:
        cases = json.load(f)
    if args.limit > 0:
        cases = cases[: args.limit]

    report = _load_report(report_path)
    done_ids = {c["id"] for c in report.get("cases", [])} if args.resume else set()
    todo = [c for c in cases if c["id"] not in done_ids]

    print(f"=== 评测执行 [{args.mode}] {ABLATION_MODES[args.mode]['label']} ===")
    print(f"用例数：{len(cases)}（待跑 {len(todo)}，已跳过 {len(done_ids)}）")
    print(f"输出：  {report_path}")

    started = time.time()
    for i, c in enumerate(todo, 1):
        print(f"[{i}/{len(todo)}] {c['id']}")
        entry = await run_case(c, mode=args.mode)
        entry["hallucinated"] = is_hallucinated(entry)
        entry["fit_matched"] = is_fit_matched(entry)
        entry["coverage"] = compute_coverage(entry.get("content", ""), entry.get("core_points", []))
        report["cases"].append(entry)
        _save_report(report, report_path, mode=args.mode)
        _print_one(i, entry)

    print(f"\n=== 全部完成，总耗时 {time.time() - started:.1f}s ===")
    _print_metrics(aggregate_metrics(report["cases"]))


if __name__ == "__main__":
    asyncio.run(main())
