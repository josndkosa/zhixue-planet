"""画像融合（spec §8.2）

合并规则：
- prior_* 类型永远不覆盖（结构化优先）
- 其他类型：新值覆盖旧值
- 不冲突的新维度：全部保留
"""
PRIOR_PREFIX = "prior_"


def merge_profile_dimensions(
    existing: list[dict],
    new_dims: list[dict],
) -> list[dict]:
    """合并已有的 dimensions 与对话抽取的新维度。

    入参字段约定：
    - existing: [{dimension_type, value, confidence, evidence}, ...]
    - new_dims: [{type, value, confidence, evidence}, ...]  (profile_agent 输出)

    返回：合并后的 dimensions 列表（统一 dimension_type 字段名）
    """
    result: dict[str, dict] = {}

    # 先把已有维度入桶
    for d in existing:
        t = d.get("dimension_type")
        if not t:
            continue
        result[t] = {
            "dimension_type": t,
            "value": d.get("value"),
            "confidence": d.get("confidence", 0.5),
            "evidence": d.get("evidence"),
        }

    # 再用新维度覆盖（prior_* 跳过）
    for d in new_dims:
        t = d.get("type") or d.get("dimension_type")
        if not t:
            continue
        if t.startswith(PRIOR_PREFIX):
            # 结构化先验 → 永不覆盖
            continue
        result[t] = {
            "dimension_type": t,
            "value": d.get("value"),
            "confidence": d.get("confidence", 0.5),
            "evidence": d.get("evidence"),
        }

    return list(result.values())
