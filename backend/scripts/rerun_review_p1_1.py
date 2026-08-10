"""P1-1 重审脚本：复用 54 组已有 case，重新调 review_agent（消费 challenges）

不重跑生成/质疑环节——只测 P1-1 review fix 的边际效果。
输入：data/eval_report.json（含 challenges + content + kb_hits）
输出：data/eval_report_p1_1.json（新 review + 重算 metrics）

用法：
  cd backend && python scripts/rerun_review_p1_1.py
"""
import asyncio
import json
import os
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

from app.agents.review_agent import ReviewAgent
from app.services.eval_metrics import aggregate_metrics
from app.services.xinghuo import xinghuo_service

REPORT_IN = BACKEND_ROOT / "data" / "eval_report.json"
REPORT_OUT = BACKEND_ROOT / "data" / "eval_report_p1_1.json"


async def main():
    with REPORT_IN.open(encoding="utf-8") as f:
        report = json.load(f)
    cases = report["cases"]
    print(f"=== P1-1 重审：{len(cases)} 组 ===")

    agent = ReviewAgent(xinghuo_service)

    new_cases = []
    for i, c in enumerate(cases, 1):
        # 从原 result.data 拉 kb_hits/profile（report 里有但需拼回）
        # 这里用 stored content + challenges 重审
        try:
            new_review = await agent.process({
                "content": c.get("content", ""),
                "kb_hits": [],  # 原 result.data 里有但 eval_report 没存 → 退化
                "profile": c.get("profile", {}),
                "challenges": (c.get("debate") or {}).get("challenges", []) or [],
            })
        except Exception as e:
            print(f"[{i}] {c['id']} ERROR: {e}")
            new_cases.append(c)
            continue
        # 用新 review 覆盖（保留原 debate / content / 其他指标）
        c2 = {**c, "review": new_review}
        c2["hallucinated"] = (
            any(str(x.get("risk", "")).lower() == "high"
                for x in (c.get("debate") or {}).get("challenges", []))
            or new_review.get("status") == "reject"
        )
        new_cases.append(c2)
        if i % 10 == 0:
            print(f"[{i}/{len(cases)}]")

    metrics = aggregate_metrics(new_cases)
    out = {"cases": new_cases, "metrics": metrics}
    with REPORT_OUT.open("w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    print()
    print(f"=== 写入 {REPORT_OUT} ===")
    print(f"幻觉率: {metrics['hallucination_rate']:.2%}")
    print(f"适配率: {metrics['adaptation_rate']:.2%}")
    print(f"覆盖率: {metrics['coverage_rate']:.2%}")


if __name__ == "__main__":
    asyncio.run(main())
