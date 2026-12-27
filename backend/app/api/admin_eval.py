"""管理后台：评测历史演进、108 例矩阵统计与 4 档消融实证报告 API"""
from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Depends

from app.core.security import get_current_admin
from app.models.user import User
from app.services.eval_metrics import (
    aggregate_metrics,
    one_sided_95_upper,
    rule_of_three_upper,
)

router = APIRouter()

DATA_DIR = Path(__file__).resolve().parents[2] / "data"

HISTORICAL_FILES = [
    ("v1 基线", "eval_report_v1_baseline.json"),
    ("v2 扩容", "eval_report_v2.json"),
    ("v3.1", "eval_report_v3_1.json"),
    ("v3.2", "eval_report_v3_2.json"),
    ("v3.3", "eval_report_v3_3.json"),
]

ABLATION_DEFS = [
    ("single_no_rag", "① 单模型无 RAG", "eval_ablation_single_no_rag.json"),
    ("single_rag", "② 单模型 + RAG", "eval_ablation_single_rag.json"),
    ("debate_no_hard_rule", "③ 辩论（无硬规则）", "eval_ablation_debate_no_hard_rule.json"),
    ("full_v2", "④ 并行补丁 + 硬规则", "eval_ablation_full_v2.json"),
]


def _extract_caught_samples(limit: int = 8) -> list[dict]:
    """从真实历史评测 JSON 提取被硬规则/质疑拦截的典型案例。"""
    samples: list[dict] = []
    for fname in ("eval_report_v3_3.json", "eval_report_v3_2.json"):
        p = DATA_DIR / fname
        if not p.exists():
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        for c in data.get("cases", []):
            rev = c.get("review") or {}
            deb = c.get("debate") or {}
            challenges = deb.get("challenges") or []
            status = rev.get("status", "")
            if status not in ("reject", "degrade") and not any(str(ch.get("risk", "")).lower() == "high" for ch in challenges):
                continue
            top_ch = next((ch for ch in challenges if str(ch.get("risk", "")).lower() == "high"), challenges[0] if challenges else {})
            samples.append({
                "source_report": fname,
                "case_id": c.get("id", ""),
                "topic": c.get("topic", ""),
                "profile_id": c.get("profile_id", ""),
                "review_status": status,
                "reasons": (rev.get("reasons") or [])[:3],
                "challenge_risk": top_ch.get("risk", ""),
                "challenge_quote": str(top_ch.get("quote", ""))[:180],
                "challenge_issue": str(top_ch.get("issue", ""))[:220],
                "challenge_count": len(challenges),
            })
            if len(samples) >= limit:
                return samples
    return samples


@router.get("/evaluation-report")
async def get_evaluation_report(
    _admin: User = Depends(get_current_admin),
):
    """汇总真实历史评测报告、108 例跨领域矩阵统计与 4 档消融实测状态（严禁伪造未运行数据）。"""
    history = []
    latest_metrics = None
    latest_label = ""
    for label, fname in HISTORICAL_FILES:
        p = DATA_DIR / fname
        if not p.exists():
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            m = aggregate_metrics(data.get("cases", []))
            history.append({"label": label, "file": fname, **m})
            latest_metrics = m
            latest_label = label
        except Exception:
            continue

    # 108 例新版评测矩阵元数据
    matrix_path = DATA_DIR / "eval_cases_v2_96.json"
    matrix_info = None
    if matrix_path.exists():
        cases_v2 = json.loads(matrix_path.read_text(encoding="utf-8"))
        n_v2 = len(cases_v2)
        by_domain: dict[str, int] = {}
        by_type: dict[str, int] = {}
        for c in cases_v2:
            d = c.get("domain_id", "unknown")
            by_domain[d] = by_domain.get(d, 0) + 1
            rt = c.get("resource_type", "unknown")
            by_type[rt] = by_type.get(rt, 0) + 1
        matrix_info = {
            "file": "eval_cases_v2_96.json",
            "n_cases": n_v2,
            "by_domain": by_domain,
            "by_type": by_type,
            "zero_error_rule_of_three_upper": rule_of_three_upper(n_v2),
            "zero_error_one_sided_95_upper": one_sided_95_upper(0, n_v2),
        }

    # 4 档消融（仅读取真实已落盘报告，未执行档位诚实标记为 pending_live_run）
    ablation = []
    for mode, label, fname in ABLATION_DEFS:
        p = DATA_DIR / fname
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                m = aggregate_metrics(data.get("cases", []))
                ablation.append({"mode": mode, "label": label, "status": "measured", "file": fname, "metrics": m})
                continue
            except Exception:
                pass
        ablation.append({
            "mode": mode,
            "label": label,
            "status": "pending_live_run",
            "file": fname,
            "metrics": None,
            "cli_hint": f"python scripts/run_evaluation.py --mode {mode}",
        })

    return {
        "latest_label": latest_label,
        "latest_metrics": latest_metrics,
        "history": history,
        "matrix_v2": matrix_info,
        "ablation": ablation,
        "caught_samples": _extract_caught_samples(limit=8),
    }
