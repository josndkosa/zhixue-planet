"""W2 真实链路手测脚本

走真实 LLM（不 mock）验证：
- orchestrator 资源生成 → review_agent 审核 → trace 落两条
- result["review"] 存在且 status 合法

用法：
  python scripts/smoke_w2.py [topic]
默认 topic: 帮我生成一份机器学习基础的学习文档
"""
import asyncio
import os
import sys

# scripts/ 在 backend/ 下，import app.* 需要把 backend/ 加进 sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.agents.orchestrator import orchestrator


VALID_STATUSES = {"pass", "reject", "degrade"}

# P0-2 spec §5a：与 orchestrator._detect_resource_type 一致
def topic_matches_debate(topic: str) -> bool:
    """判断 topic 命中的资源类型是否在 DEBATE_TYPES 内"""
    m = topic.lower()
    if any(w in m for w in ["思维导图", "脑图", "关系图"]):
        return False
    if any(w in m for w in ["动画", "演示动画", "教学动画", "可视化", "交互演示"]):
        return False
    if any(w in m for w in ["题目", "练习", "试题", "测试"]):
        return False
    # 默认走 document / code_case / reading_material 之一 → 高风险
    return True


async def run(topic: str):
    print(f"=== W2 smoke test ===")
    print(f"topic: {topic!r}")
    print()

    result = await orchestrator.handle_message(user_id=1, message=topic, context={})
    trace = orchestrator.get_trace()

    print(f"--- result ---")
    print(f"type:   {result.get('type')!r}")
    print(f"agent:  {result.get('agent')!r}")
    print(f"response[:120]: {result.get('response', '')[:120]!r}")
    print()

    review = result.get("data", {}).get("review")
    print(f"--- review (data.review) ---")
    if review is None:
        print("  ⚠️ MISSING — data.review is None")
    else:
        print(f"  status:   {review.get('status')!r}")
        print(f"  reasons:  {review.get('reasons')!r}")
        print(f"  evidence: {review.get('evidence')!r}")
        print(f"  report keys: {list((review.get('report') or {}).keys())}")
    print()

    print(f"--- trace ({len(trace)} entries) ---")
    for i, t in enumerate(trace):
        print(f"  [{i}] {t['agent']}.{t['action']} status={t['status']} "
              f"ts={t['ts']} summary={t.get('summary','')[:60]!r}")
    print()

    # 验收
    print("--- checks ---")
    checks = []
    checks.append(("result.type == 'resource_generated'",
                   result.get("type") == "resource_generated"))
    checks.append(("trace has ≥2 entries", len(trace) >= 2))
    actions = [(t["agent"], t["action"]) for t in trace]
    checks.append(("trace contains ('resource','generate')",
                  ("resource", "generate") in actions))
    checks.append(("trace contains ('review','verify')",
                  ("review", "verify") in actions))
    if review is not None:
        checks.append(("review.status is one of pass/reject/degrade",
                      review.get("status") in VALID_STATUSES))
    else:
        checks.append(("review exists", False))
    # P0-2 辩论（spec §8 验收）：高风险类型应含 challenge.critique
    debate = result.get("data", {}).get("debate")
    if topic_matches_debate(topic):
        checks.append(("high-risk topic: debate in result.data",
                      debate is not None))
        checks.append(("high-risk topic: trace contains ('challenge','critique')",
                      ("challenge", "critique") in actions))
    else:
        checks.append(("low-risk topic: debate is None",
                      debate is None))
        checks.append(("low-risk topic: no ('challenge','critique') in trace",
                      ("challenge", "critique") not in actions))

    passed = 0
    for name, ok in checks:
        mark = "OK " if ok else "FAIL"
        print(f"  [{mark}] {name}")
        if ok:
            passed += 1
    print()
    print(f"PASS {passed}/{len(checks)}")

    if review and review.get("status") not in VALID_STATUSES:
        print(f"⚠️  unexpected review.status: {review.get('status')!r}")
    if not trace or len(trace) < 2:
        print("⚠️  trace too short — investigate orchestrator._handle_resource_request")

    return passed == len(checks)


if __name__ == "__main__":
    topic = sys.argv[1] if len(sys.argv) > 1 else "帮我生成一份机器学习基础的学习文档"
    ok = asyncio.run(run(topic))
    sys.exit(0 if ok else 1)