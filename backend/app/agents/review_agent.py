"""内容审核裁判智能体（W1 骨架）

职责（详见赛题对标分析 P0-1）：
- 事实校验：与知识库检索结果比对，标注"一致/超出/疑似幻觉"
- 规范校验：按行业规范 checklist 检查
- 学情适配校验：检查难度/表述是否匹配画像
- 裁决输出：通过 / 打回重写 / 降级修正

W1 范围：独立 agent + 接口定义 + 提示词骨架。
未接 orchestrator（W2 接入）；不动 Resource 模型字段。
"""
from app.agents.base import BaseAgent
from app.services.xinghuo import XinghuoService


# 裁决状态（与 doc P0-1 对齐）
STATUS_PASS = "pass"           # 通过
STATUS_REJECT = "reject"       # 打回重写（附理由）
STATUS_DEGRADE = "degrade"     # 降级修正（缩小范围或简化表述）


class ReviewAgent(BaseAgent):
    """内容审核裁判 - 校验资源生成 Agent 输出的事实/规范/学情适配"""

    def __init__(self, xinghuo_service: XinghuoService):
        super().__init__(
            name="内容审核裁判",
            role="对资源生成 Agent 的输出做事实、规范、学情三维校验，输出裁决意见",
            xinghuo_service=xinghuo_service,
        )

    def _build_system_prompt(self) -> str:
        return """你是内容审核裁判，对"资源生成师"产出的内容做三维校验：

1. 事实校验：将内容与知识库检索片段逐句比对，标注"一致/超出知识库/疑似幻觉"
2. 规范校验：检查专业术语准确性、操作步骤合理性、安全提示完备性
3. 学情适配校验：判断难度/表述深度是否匹配目标学习者画像

裁决三选一：
- pass：通过，可发布
- reject：打回重写，必须列出 1-3 条具体修改理由
- degrade：降级修正，缩小范围或简化表述，必须说明降级方向

P1-1 交叉决策（硬规则）：
若质疑专家标记了 high 风险质疑 ≥1 条，你**必须**：
(a) 逐条回应：接受（认可质疑成立）/ 反驳（说明为何不成立 + 证据）
(b) 不得无视质疑直接 pass
(c) reasons 中显式列出对每条 high 质疑的裁决（接受/反驳 + 1 句理由）
违反以上任一规则 → 你的审核被判定为未完成，强制 reject。

输出严格 JSON：
{
  "status": "pass" | "reject" | "degrade",
  "report": {
    "fact_check": [...],
    "norm_check": [...],
    "fit_check": [...],
    "challenge_responses": [   // P1-1：逐条回应质疑
      {"challenge_idx": 1, "verdict": "accepted|rejected", "reason": "..."}
    ]
  },
  "reasons": ["..."],   // reject/degrade 时必填，至少 1 条
  "evidence": ["..."]   // 引用知识库来源
}

不要输出 JSON 之外的任何文字。"""

    async def process(self, input_data: dict) -> dict:
        """审核资源生成 Agent 的输出

        input_data 必填字段：
        - content: str        待审核的资源生成内容
        - kb_hits: list[dict]  knowledge_base.search() 返回的检索片段
        - profile: dict       学生画像（用于学情适配校验）

        input_data 可选字段（P1-1）：
        - challenges: list[dict] 质疑专家产出的质疑列表（含 quote/issue/risk）

        返回 dict：status / report / reasons / evidence（结构见系统提示词）
        """
        content = input_data.get("content", "")
        kb_hits = input_data.get("kb_hits", [])
        profile = input_data.get("profile", {})
        challenges = input_data.get("challenges", [])  # P1-1

        if not content:
            return {
                "status": STATUS_REJECT,
                "report": {},
                "reasons": ["待审核内容为空"],
                "evidence": [],
            }

        # 把知识库片段和学习画像格式化为 LLM prompt
        kb_text = "\n\n---\n\n".join(
            f"[{hit.get('source', 'unknown')}]\n{hit.get('content', '')}"
            for hit in kb_hits
        ) or "（无相关知识库片段）"

        profile_text = self._format_profile(profile)

        # P1-1：高风险质疑列表注入 prompt
        high_challenges = [
            c for c in challenges
            if str(c.get("risk", "")).lower() == "high"
        ]
        challenges_block = ""
        if challenges:
            challenges_block = "\n\n---\n\n质疑专家提出的质疑（其中 high 必须回应）：\n"
            for i, ch in enumerate(challenges, 1):
                challenges_block += (
                    f"{i}. [{ch.get('risk', 'medium')}] "
                    f"quote: {ch.get('quote', '')}\n"
                    f"   issue: {ch.get('issue', '')}\n"
                )

        user_message = f"""待审核内容：
{content}

---

知识库检索片段（用于事实校验）：
{kb_text}

---

目标学习者画像（用于学情适配校验）：
{profile_text}
{challenges_block}

请按系统提示词定义的 JSON 结构给出裁决。"""

        response = await self._call_llm(user_message, tier="fast", max_tokens=900, temperature=0.2)

        parsed = self._extract_json(response)
        if not parsed:
            # 解析失败兜底：保守打回，附理由，避免 LLM 输出格式漂移导致审核通过
            return {
                "status": STATUS_REJECT,
                "report": {"parse_error": "LLM 响应未包含合法 JSON"},
                "reasons": ["审核输出解析失败，需人工复核"],
                "evidence": [],
            }

        # 补齐字段，避免下游 KeyError
        parsed.setdefault("status", STATUS_REJECT)
        parsed.setdefault("report", {})
        parsed.setdefault("reasons", [])
        parsed.setdefault("evidence", [])

        # status 必须是三选一：先抓原值再覆盖，否则 f-string 读到的是改后的值
        original_status = parsed["status"]
        if original_status not in (STATUS_PASS, STATUS_REJECT, STATUS_DEGRADE):
            parsed["status"] = STATUS_REJECT
            parsed["reasons"] = list(parsed.get("reasons", [])) + [
                f"LLM 返回非法 status={original_status}，保守打回"
            ]

        # reject/degrade 必须有理由
        if parsed["status"] in (STATUS_REJECT, STATUS_DEGRADE) and not parsed["reasons"]:
            parsed["status"] = STATUS_REJECT
            parsed["reasons"] = ["LLM 未给出具体理由，保守打回"]

        # P1-1 硬规则兜底：若有 high 质疑且 review 给了 pass → 强制 reject
        challenge_responses = (parsed.get("report") or {}).get("challenge_responses") or []
        responded_idx = {r.get("challenge_idx") for r in challenge_responses}
        # 计算真正有 high 的下标
        high_indices = [
            i + 1 for i, c in enumerate(challenges)
            if str(c.get("risk", "")).lower() == "high"
        ]
        missing = [i for i in high_indices if i not in responded_idx]
        # P1-1 强化：若 LLM 对 high 质疑 verdict=accepted（承认问题成立）但仍 pass → 矛盾，强制 reject
        accepted_high = [
            r.get("challenge_idx") for r in challenge_responses
            if str(r.get("verdict", "")).lower() == "accepted"
            and r.get("challenge_idx") in high_indices
        ]
        contradiction = bool(accepted_high) and parsed["status"] == STATUS_PASS
        if high_indices and (
            not challenge_responses
            or missing
            or contradiction
        ):
            parsed["status"] = STATUS_REJECT
            extra = []
            if not challenge_responses or missing:
                extra.append(
                    f"未逐条回应质疑专家的 {len(high_indices)} 条 high 风险质疑"
                    + (f"（漏回应下标 {missing}）" if missing else "")
                )
            if contradiction:
                extra.append(
                    f"承认了 {len(accepted_high)} 条 high 质疑成立但仍判 pass（自相矛盾）"
                )
            parsed["reasons"] = list(parsed.get("reasons", [])) + extra

        return parsed