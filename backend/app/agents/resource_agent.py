"""资源生成智能体"""
import json
import re
from app.agents.base import BaseAgent
from app.services.xinghuo import ConfigError, XinghuoService
from app.services.adaptive import quiz_level_for_mastery


def parse_interactive_questions(content: str, default_topic: str = "") -> list[dict]:
    """从 quiz / exercises 文本中稳健提取标准化互动题目数组。

    兼容三种 LLM 输出形态：
    1. 嵌入的 ```json [...] ``` 或 ```json {"questions": [...]} ``` 结构化块；
    2. Markdown 分阶测试题格式（**题型：**、**题目：**、A./B./C./D.、**答案：**、**解析：**）；
    3. 练习题 Markdown 格式（**1. 问题**、A. 选项、**答案：B**、**解析：**）。
    """
    if not content:
        return []

    def _norm_tier(raw: str) -> str:
        s = (raw or "").strip().lower()
        if any(k in s for k in ("初级", "入门", "easy", "beginner")):
            return "easy"
        if any(k in s for k in ("高级", "进阶", "困难", "hard", "advanced")):
            return "hard"
        return "medium"

    def _norm_answer(ans, qtype: str, options: list[str]):
        if qtype == "truefalse":
            if isinstance(ans, bool):
                return ans
            s = str(ans or "").strip().lower()
            if any(k in s for k in ("true", "对", "正确", "√", "是")):
                return True
            if any(k in s for k in ("false", "错", "错误", "×", "否")):
                return False
            return None
        # choice
        if isinstance(ans, int) and 0 <= ans < max(1, len(options)):
            return ans
        s = str(ans or "").strip().upper()
        m = re.search(r"\b([A-D])\b", s)
        if m:
            idx = ord(m.group(1)) - ord("A")
            if idx < max(1, len(options)):
                return idx
        # 处理无空格如 "B." 或 "B、xxx"
        m2 = re.match(r"([A-D])[\.、:：\s\)]?", s)
        if m2:
            idx = ord(m2.group(1)) - ord("A")
            if idx < max(1, len(options)):
                return idx
        return None

    # 1) 优先尝试解析 JSON 代码块
    for json_match in re.finditer(r"```json\s*\n([\s\S]*?)```", content, re.IGNORECASE):
        raw_json = json_match.group(1).strip()
        try:
            parsed = json.loads(raw_json)
            arr = parsed.get("questions") if isinstance(parsed, dict) else parsed
            if not isinstance(arr, list):
                continue
            normalized = []
            for idx, item in enumerate(arr, start=1):
                if not isinstance(item, dict):
                    continue
                q_text = str(item.get("question") or "").strip()
                if not q_text:
                    continue
                options = [str(o).strip() for o in (item.get("options") or []) if str(o).strip()]
                raw_type = str(item.get("type") or ("choice" if len(options) >= 2 else "truefalse")).lower()
                qtype = "truefalse" if ("true" in raw_type or "判断" in raw_type) else "choice"
                if qtype == "truefalse" and not options:
                    options = ["正确", "错误"]
                ans = _norm_answer(item.get("answer"), qtype, options)
                if ans is None or (qtype == "choice" and len(options) < 2):
                    continue
                normalized.append({
                    "id": str(item.get("id") or f"q-{idx}"),
                    "type": qtype,
                    "question": q_text,
                    "options": options,
                    "answer": ans,
                    "explanation": str(item.get("explanation") or "").strip(),
                    "difficulty_tier": _norm_tier(str(item.get("difficulty_tier") or item.get("difficulty") or "")),
                    "topic": str(item.get("topic") or default_topic).strip(),
                })
            if normalized:
                return normalized
        except Exception:
            continue

    # 2) Markdown 规则解析（按难度章节记录当前 tier）
    results: list[dict] = []
    current_tier = "medium"
    clean_text = content.replace("\r\n", "\n")

    # 逐块按标题/题号切分（若含 **题型：** 且不紧跟 **数字.** 题干，则也支持切分）
    blocks = re.split(
        r"(?=^#{2,3}\s+|^\*\*\d+[\.、]|\n(?:\d+[\.、]\s+\S)|(?<!\n)\n\*\*题型[：:]\*\*)",
        clean_text,
        flags=re.MULTILINE,
    )
    merged_blocks: list[str] = []
    for raw_b in blocks:
        s = raw_b.strip()
        if not s:
            continue
        # 若上一段是只有题干没有答案的 "**2. xxx**" 行，将紧跟的 "**题型：**..." 并回同一题块
        if (
            merged_blocks
            and s.startswith("**题型")
            and "答案" not in merged_blocks[-1]
            and re.match(r"^(?:\*\*)?\d+[\.、]", merged_blocks[-1])
        ):
            merged_blocks[-1] = merged_blocks[-1] + "\n" + s
        else:
            merged_blocks.append(s)
    blocks = merged_blocks
    for block in blocks:
        b = block.strip()
        if not b:
            continue
        heading_m = re.match(r"^#{2,3}\s+([^\n]+)", b)
        if heading_m:
            h = heading_m.group(1)
            if any(k in h for k in ("初级", "入门", "基础")):
                current_tier = "easy"
            elif any(k in h for k in ("中级", "进阶中")):
                current_tier = "medium"
            elif any(k in h for k in ("高级", "进阶", "挑战", "困难")):
                current_tier = "hard"
            # 移除标题行后继续检查块内是否紧跟题目
            b = b[heading_m.end():].strip()
            if not b:
                continue

        # 提取题干
        q_text = ""
        qm = re.search(r"\*\*题目[：:]\*\*\s*(.+)", b)
        if qm:
            q_text = qm.group(1).strip()
        else:
            qm2 = re.match(r"^(?:\*\*)?\d+[\.、]\s*(.+?)(?:\*\*)?(?:\n|$)", b)
            if qm2:
                q_text = qm2.group(1).strip().strip("*")
        if not q_text:
            continue

        # 提取选项 A./B./C./D.
        options: list[str] = []
        for om in re.finditer(r"^\s*(?:[-*]\s*)?([A-D])[\.、:：\)]\s*(.+)$", b, re.MULTILINE):
            options.append(om.group(2).strip())

        # 提取答案与解析
        am = re.search(r"\*\*答案[：:]\s*([^\*\n]+)\*\*|\*\*答案[：:]\*\*\s*([^\n]+)|答案[：:]\s*([^\n]+)", b)
        raw_ans = next((g for g in am.groups() if g), "").strip() if am else ""
        if not raw_ans:
            continue
        em = re.search(r"\*\*解析[：:]\*\*\s*([\s\S]+?)(?:\n---|\Z)|解析[：:]\s*([\s\S]+?)(?:\n---|\Z)", b)
        explanation = next((g for g in em.groups() if g), "").strip() if em else ""

        is_tf = (
            bool(re.search(r"题型[：:]\s*(?:\*\*)?\s*判断", b))
            or (not options and any(k in raw_ans for k in ("正确", "错误", "对", "错", "True", "False", "√", "×")))
        )
        qtype = "truefalse" if is_tf else "choice"
        if qtype == "truefalse":
            options = ["正确", "错误"]
        ans = _norm_answer(raw_ans, qtype, options)
        if ans is None or (qtype == "choice" and len(options) < 2):
            continue

        results.append({
            "id": f"q-{len(results) + 1}",
            "type": qtype,
            "question": q_text,
            "options": options[:4],
            "answer": ans,
            "explanation": explanation,
            "difficulty_tier": current_tier,
            "topic": default_topic,
        })

    return results


def _locate_unique_span(content: str, quote: str) -> tuple[int, int] | None:
    """在原文中唯一定位待替换片段（支持首尾引号/空白容错），失败或歧义返回 None。"""
    if not content or not quote:
        return None
    candidates = [quote]
    stripped = quote.strip().strip('“”"\'')
    if stripped and stripped != quote:
        candidates.append(stripped)

    for cand in candidates:
        if not cand:
            continue
        first = content.find(cand)
        if first != -1:
            second = content.find(cand, first + len(cand))
            if second == -1:
                return first, first + len(cand)
            return None  # 出现多次，无法唯一定位，安全回退

        # 容错空白差异（换行/多空格）
        parts = [re.escape(p) for p in cand.split()]
        if len(parts) >= 2:
            pattern = re.compile(r"\s+".join(parts))
            matches = list(pattern.finditer(content))
            if len(matches) == 1:
                return matches[0].start(), matches[0].end()
    return None


def locate_and_apply_patches(
    content: str,
    patches: list[dict],
    challenges: list[dict],
) -> tuple[str, list[dict], list[dict]]:
    """在初稿文本上执行确定性补丁定位与替换，返回 (定稿, 已应用 revisions, 失败项)。"""
    updated = content
    applied: list[dict] = []
    failed: list[dict] = []

    for p in patches:
        if not isinstance(p, dict):
            continue
        raw_idx = p.get("challenge_idx")
        try:
            idx = int(raw_idx) if raw_idx is not None else len(applied) + len(failed) + 1
        except (TypeError, ValueError):
            idx = len(applied) + len(failed) + 1

        ch = challenges[idx - 1] if 1 <= idx <= len(challenges) else {}
        original_quote = str(p.get("original_quote") or ch.get("quote") or "").strip()
        revised_span = str(p.get("revised_span") or "")
        kb_evidence = str(p.get("kb_evidence") or ch.get("kb_source") or "").strip()
        fix_summary = str(p.get("fix_summary") or "").strip()
        risk = str(ch.get("risk") or p.get("risk") or "medium").lower()
        issue = str(ch.get("issue") or p.get("issue") or "").strip()

        if not original_quote or not revised_span:
            failed.append({"challenge_idx": idx, "reason": "missing_quote_or_revision", "original_quote": original_quote})
            continue

        span = _locate_unique_span(updated, original_quote)
        if span is None:
            failed.append({"challenge_idx": idx, "reason": "quote_not_uniquely_located", "original_quote": original_quote})
            continue

        start, end = span
        updated = updated[:start] + revised_span + updated[end:]
        applied.append({
            "challenge_idx": idx,
            "risk": risk,
            "original_quote": original_quote,
            "issue": issue,
            "kb_evidence": kb_evidence,
            "revised_span": revised_span,
            "fix_summary": fix_summary,
        })

    return updated, applied, failed


class ResourceAgent(BaseAgent):
    """资源生成智能体 - 负责生成各类学习资源"""

    def __init__(self, xinghuo_service: XinghuoService):
        super().__init__(
            name="资源生成师",
            role="学习资源生成专家，负责根据学生需求生成个性化学习资源",
            xinghuo_service=xinghuo_service
        )
        self.resource_types = {
            "document": self._generate_document,
            "mind_map": self._generate_mind_map,
            "exercises": self._generate_exercises,
            "reading_material": self._generate_reading_material,
            "video_script": self._generate_video_script,
            "code_case": self._generate_code_case,
            "html_animation": self._generate_html_animation,
            "lab_guide": self._generate_lab_guide,
            "quiz": self._generate_quiz
        }

    def _build_system_prompt(self) -> str:
        return """你是资源生成师，专门负责生成高质量的学习资源。

你可以生成以下类型的资源：
1. document - 专业课程讲解文档（Markdown格式）
2. mind_map - 知识点思维导图（Mermaid格式）
3. exercises - 练习题目（选择题/填空题/编程题，含答案解析）
4. reading_material - 拓展阅读材料
5. video_script - 多模态教学视频脚本
6. code_case - 代码类实操案例（Python）
7. html_animation - HTML5 教学动画（Canvas/SVG 交互演示）
8. lab_guide - 五段式实操手册（目标/环境准备/分步操作/验证检查点/常见报错排错）
9. quiz - 分阶测试题（按画像难度输出初/中/高三档试题，每档 ≥ 2 题，含答案与解析）

生成要求：
- 内容准确、专业
- 符合学生的学习水平
- 结构清晰、易于理解
- 包含必要的示例和解释

重要规则（防幻觉）：
1. 如果提供了知识库参考内容，优先使用这些内容，不要编造知识库中没有的概念
2. 如果知识库内容不足以完整回答，可以适当扩展，但不要与知识库内容矛盾
3. 在生成内容末尾标注参考来源"""

    async def process(self, input_data: dict) -> dict:
        """生成学习资源

        input_data 可选字段 review_feedback: list[str] —— 审核 Agent 打回理由，
        重试时拼到 kb_context 末尾让 generator 据此修正。
        input_data 可选字段 challenges: list[dict] —— 质疑 Agent 挑错（spec §3），
        修正时按"审核意见 / 质疑意见"两类拼到 prompt 末尾。
        """
        resource_type = input_data.get("resource_type", "document")
        topic = input_data.get("topic", "")
        profile = input_data.get("profile", {})
        chapter = input_data.get("chapter", "")
        difficulty = input_data.get("difficulty", "medium")
        kb_context = input_data.get("kb_context", "")
        review_feedback = input_data.get("review_feedback") or []
        challenges = input_data.get("challenges") or []
        # 核心知识点覆盖要求：资源必须逐一讲到，否则覆盖率指标不达标
        core_points = input_data.get("core_points") or []
        # P0-5：动态迭代模式——覆盖 difficulty + 追加 directive
        adapt_mode = input_data.get("adapt_mode")
        if adapt_mode == "degrade":
            difficulty = "easy"
            adapt_directive = "用更简单直白的语言重新解释，增加具体例子和类比，避免抽象术语。"
        elif adapt_mode == "advance":
            difficulty = "hard"
            adapt_directive = "生成进阶挑战任务，包含有深度的问题、扩展应用和开放式思考题。"
        else:
            adapt_directive = ""

        if resource_type not in self.resource_types:
            return {"status": "error", "message": f"不支持的资源类型: {resource_type}"}

        # 把审核反馈 + 质疑意见 + 动态迭代 directive 合并成"修正意见"块
        feedback_items = [
            *[f"审核意见：{r}" for r in review_feedback],
            *[f"质疑意见：[{c.get('risk', '')}] {c.get('quote', '')} —— {c.get('issue', '')}"
              for c in challenges],
        ]
        if adapt_directive:
            feedback_items.append(f"动态迭代指令：{adapt_directive}")
        if feedback_items:
            feedback_block = (
                "\n\n---\n以下为需要修正的意见，请逐条回应并输出修正后的完整内容：\n"
                + "\n".join(f"{i+1}. {item}" for i, item in enumerate(feedback_items))
            )
            kb_context = (kb_context + feedback_block) if kb_context else feedback_block

        # 覆盖要求独立成块（不混入"知识库参考内容"框架），
        # 由 _inject_kb 拼到 base_prompt 之前，让 LLM 先看到"必须覆盖什么"
        coverage_block = ""
        if core_points:
            coverage_block = (
                "【必须覆盖的核心知识点】请逐一讲解以下知识点，一个都不能少，"
                "每个知识点都要有明确的定义/说明段落：\n"
                + "\n".join(f"- {p}" for p in core_points)
            )

        generator = self.resource_types[resource_type]
        try:
            content = await generator(topic, profile, chapter, difficulty, kb_context, coverage_block)
        except ConfigError:
            # 缺 key：明确返回 config_error，绝不把模板文案当"生成成功"
            return {
                "status": "config_error",
                "agent": self.name,
                "resource_type": resource_type,
                "message": "LLM 服务未配置，请联系管理员",
            }

        # 401/403 降级模板（含"AI服务暂未配置"标志）同样视为配置错误，防"假成功"
        if XinghuoService.is_fallback_response(content):
            return {
                "status": "config_error",
                "agent": self.name,
                "resource_type": resource_type,
                "message": "LLM 服务未配置，请联系管理员",
            }

        metadata = {
            "topic": topic,
            "chapter": chapter,
            "difficulty": difficulty,
        }
        if resource_type in ("quiz", "exercises"):
            interactive_qs = parse_interactive_questions(content, default_topic=topic)
            if interactive_qs:
                metadata["interactive_questions"] = interactive_qs

        return {
            "status": "success",
            "agent": self.name,
            "resource_type": resource_type,
            "content": content,
            "metadata": metadata,
        }

    async def apply_surgical_patches(
        self,
        content: str,
        challenges: list[dict],
        kb_context: str = "",
        profile: dict | None = None,
        adapt_mode: str | None = None,
    ) -> dict:
        """局部补丁修正（Surgical Patch）：仅输出需替换的句子级 JSON 补丁，由 Python 确定性替换。"""
        if not content or not challenges:
            return {"ok": False, "content": content, "revisions": [], "failed": [], "reason": "empty_input"}

        # 防御性检查：若高危 quote 无法唯一定位，或所有质疑均无法在原文中找到，直接快速回退全文重写，省去无效 LLM 调用
        any_locatable = False
        for i, ch in enumerate(challenges, 1):
            q = str(ch.get("quote", "")).strip()
            located = bool(q) and _locate_unique_span(content, q) is not None
            if located:
                any_locatable = True
            elif str(ch.get("risk", "")).lower() == "high":
                return {
                    "ok": False,
                    "content": content,
                    "revisions": [],
                    "failed": [{"challenge_idx": i, "reason": "high_quote_not_located", "original_quote": q}],
                    "reason": "high_risk_quote_not_uniquely_located",
                }
        if not any_locatable:
            return {
                "ok": False,
                "content": content,
                "revisions": [],
                "failed": [],
                "reason": "no_quote_uniquely_located",
            }

        challenges_text = "\n".join(
            f"{i}. [{c.get('risk', 'medium')}] 原文：\"{c.get('quote', '')}\"\n"
            f"   质疑：{c.get('issue', '')}\n"
            f"   来源提示：{c.get('kb_source', '')}"
            for i, c in enumerate(challenges, 1)
        )
        adapt_hint = ""
        if adapt_mode == "degrade":
            adapt_hint = "\n修正表述需更通俗直白，适合零基础学习者。"
        elif adapt_mode == "advance":
            adapt_hint = "\n修正表述应保持专业深度与严谨边界条件。"

        prompt = f"""请针对以下质疑逐条给出**局部替换补丁**（不要重写全文！），输出严格 JSON 数组。

原文内容：
{content}

---

需要修正的问题列表：
{challenges_text}

---

参考知识库片段：
{kb_context or '（无额外切片）'}
{adapt_hint}

输出格式（严格 JSON 数组，不要输出任何额外文字）：
[
  {{
    "challenge_idx": 1,
    "original_quote": "必须逐字复制自原文的待替换片段",
    "kb_evidence": "对应的知识库来源章节与依据要点",
    "revised_span": "修正后的准确表述（直接替换 original_quote）",
    "fix_summary": "一句话说明修改要点"
  }}
]"""

        try:
            raw = await self._call_llm(prompt, tier="fast", max_tokens=900, temperature=0.2)
        except ConfigError:
            return {"ok": False, "content": content, "revisions": [], "failed": [], "reason": "config_error"}
        except Exception as e:
            return {"ok": False, "content": content, "revisions": [], "failed": [], "reason": f"patch_llm_error:{type(e).__name__}"}

        patches = self._extract_json_array(raw)
        if not patches:
            return {"ok": False, "content": content, "revisions": [], "failed": [], "reason": "patch_parse_failed"}

        updated, applied, failed = locate_and_apply_patches(content, patches, challenges)
        covered_indices = {r["challenge_idx"] for r in applied}
        high_indices = [
            i for i, c in enumerate(challenges, 1)
            if str(c.get("risk", "")).lower() == "high"
        ]
        missing_high = [i for i in high_indices if i not in covered_indices]

        ok = bool(applied) and not missing_high
        return {
            "ok": ok,
            "content": updated if ok else content,
            "revisions": applied,
            "failed": failed,
            "missing_high": missing_high,
            "reason": "ok" if ok else ("missing_high_patches" if missing_high else "no_patches_applied"),
        }

    @staticmethod
    def _inject_kb(base_prompt: str, kb_context: str, coverage_block: str = "") -> str:
        """拼接 prompt：覆盖要求（如有）+ 知识库片段（如有）+ 基础要求"""
        requirement = f"{coverage_block}\n\n" if coverage_block else ""
        if not kb_context:
            return requirement + base_prompt
        return f"""{requirement}以下是课程知识库中的相关内容，请基于这些内容生成资源：

{kb_context}

---

{base_prompt}

请在文档末尾标注参考来源。"""

    async def _generate_document(self, topic: str, profile: dict, chapter: str, difficulty: str, kb_context: str = "", coverage_block: str = "") -> str:
        prompt = self._inject_kb(f"""请生成一份关于"{topic}"的学习文档。

要求：
- 难度等级：{difficulty}
- 所属章节：{chapter}
- 使用Markdown格式
- 包含：概述、核心概念、详细讲解、示例、总结
- 内容要详细、专业，适合大学生学习

学生背景：{self._format_profile(profile)}""", kb_context, coverage_block)
        return await self._call_llm(prompt)

    async def _generate_mind_map(self, topic: str, profile: dict, chapter: str, difficulty: str, kb_context: str = "", coverage_block: str = "") -> str:
        prompt = self._inject_kb(f"""请生成一个关于"{topic}"的思维导图，使用Mermaid格式。

要求：
- 使用mindmap语法
- 包含主题、3-5个主要分支、每个分支2-4个子节点
- 层级清晰，逻辑合理

示例格式：
```mermaid
mindmap
  root((主题))
    分支1
      子节点1
      子节点2
    分支2
      子节点1
```

请直接返回Mermaid代码，不要包含其他说明。""", kb_context, coverage_block)
        return await self._call_llm(prompt)

    async def _generate_exercises(self, topic: str, profile: dict, chapter: str, difficulty: str, kb_context: str = "", coverage_block: str = "") -> str:
        prompt = self._inject_kb(f"""请生成关于"{topic}"的练习题目。

要求：
- 难度等级：{difficulty}
- 包含：5道选择题、3道填空题、2道简答题
- 每道题都要有答案和详细解析
- 题目要覆盖核心知识点
- 使用Markdown格式

格式示例：
## 选择题

**1. 问题内容**
A. 选项A
B. 选项B
C. 选项C
D. 选项D

**答案：B**
**解析：** 解析内容

---

学生背景：{self._format_profile(profile)}""", kb_context, coverage_block)
        return await self._call_llm(prompt)

    async def _generate_reading_material(self, topic: str, profile: dict, chapter: str, difficulty: str, kb_context: str = "", coverage_block: str = "") -> str:
        prompt = self._inject_kb(f"""请生成关于"{topic}"的拓展阅读材料。

要求：
- 包含延伸知识点
- 推荐相关参考文献
- 提供进一步学习的建议
- 使用Markdown格式
- 内容要有深度，适合学有余力的学生

学生背景：{self._format_profile(profile)}""", kb_context, coverage_block)
        return await self._call_llm(prompt)

    async def _generate_video_script(self, topic: str, profile: dict, chapter: str, difficulty: str, kb_context: str = "", coverage_block: str = "") -> str:
        prompt = self._inject_kb(f"""请生成关于"{topic}"的教学视频脚本。

要求：
- 时长约10-15分钟
- 包含分镜说明
- 讲解内容要通俗易懂
- 包含图示说明建议
- 使用Markdown格式

格式：
## 视频脚本：{topic}

### 开场（0:00-0:30）
**画面：** 画面描述
**旁白：** 讲解内容

### 第一部分（0:30-3:00）
**画面：** 画面描述
**旁白：** 讲解内容
**图示：** 建议的图示内容

...

学生背景：{self._format_profile(profile)}""", kb_context, coverage_block)
        return await self._call_llm(prompt)

    async def _generate_code_case(self, topic: str, profile: dict, chapter: str, difficulty: str, kb_context: str = "", coverage_block: str = "") -> str:
        prompt = self._inject_kb(f"""请生成关于"{topic}"的Python代码实操案例。

要求：
- 难度等级：{difficulty}
- 包含完整的Python代码
- 代码要有详细注释
- 包含运行说明和预期输出
- 包含练习题（让学生自己动手修改）
- 使用Markdown格式

格式：
## 实操案例：{topic}

### 案例说明
说明内容

### 完整代码
```python
# 代码内容
```

### 运行说明
1. 步骤1
2. 步骤2

### 预期输出
```
输出内容
```

### 扩展练习
1. 练习1
2. 练习2

学生背景：{self._format_profile(profile)}""", kb_context, coverage_block)
        return await self._call_llm(prompt)

    async def _generate_html_animation(self, topic: str, profile: dict, chapter: str, difficulty: str, kb_context: str = "", coverage_block: str = "") -> str:
        prompt = self._inject_kb(f"""请生成一个关于"{topic}"的教学动画，必须是完整的单文件 HTML。

要求：
- 内联 CSS 和 JavaScript，不引用任何外部资源（CDN、图片等）
- 用 Canvas 或 SVG 实现动画演示（如算法收敛过程、数据流变化、概念可视化等）
- 动画应直观展示核心概念，具有教学意义
- 包含简单的播放/暂停/重置控制按钮
- 配色专业、布局清晰
- 直接返回完整 HTML 代码，从 <!DOCTYPE html> 开始

难度：{difficulty}
学生背景：{self._format_profile(profile)}

请确保动画内容与知识库内容一致，不要编造概念。""", kb_context, coverage_block)
        return await self._call_llm(prompt)

    async def _generate_lab_guide(self, topic: str, profile: dict, chapter: str, difficulty: str, kb_context: str = "", coverage_block: str = "") -> str:
        # 难度档适配：easy 步骤更少，hard 增加扩展应用
        if difficulty == "easy":
            step_hint = "分步操作控制在 3-5 步，每步说明简短直接，避免复杂术语。"
        elif difficulty == "hard":
            step_hint = "分步操作控制在 6-10 步，并在末尾增加扩展应用（如真实场景变体、进阶优化建议、开放式思考题）。"
        else:
            step_hint = "分步操作控制在 5-8 步，每步说明完整。"

        prompt = self._inject_kb(f"""请生成一份关于"{topic}"的实操指南，采用五段式结构。

要求：
- 难度等级：{difficulty}
- 所属章节：{chapter}
- 使用Markdown格式
- 标题格式：# 实操指南：{topic}

五段式结构（严格按此顺序输出）：
## 目标
说明本指南要解决什么问题、完成后能达到什么效果
## 环境准备
列出需要的工具、依赖、前置条件
## 分步操作
有序步骤，每步都要写清楚"做什么 + 为什么这样做"
## 验证检查点
针对分步操作的每一步给出可观察的判断标准（如"看到 XX 即表示正确"）
## 常见报错排错
3-5 条典型错误，每条给出排查思路和解决办法

- {step_hint}
- 内容末尾用"## 参考来源"列出知识库引用的来源（含来源名称），没有引用则不编造

学生背景：{self._format_profile(profile)}""", kb_context, coverage_block)
        return await self._call_llm(prompt)

    @staticmethod
    def _quiz_tier_emphasis(profile: dict, difficulty: str) -> str:
        """决定 quiz 的重点难度档（beginner / intermediate / advanced）

        优先级：
        1. 画像里有数值 mastery → quiz_level_for_mastery（与动态迭代阈值一致）
        2. 画像 level / knowledge_level（兼容中文"入门/中级/高级"与英文 beginner/intermediate/advanced）
        3. 都没有 → fallback difficulty 参数（easy/hard 对应初/高，其余均衡）
        """
        mastery = profile.get("mastery") if isinstance(profile, dict) else None
        if isinstance(mastery, (int, float)):
            return quiz_level_for_mastery(float(mastery))

        level = ""
        if isinstance(profile, dict):
            level = str(profile.get("level") or profile.get("knowledge_level") or "")
        if "入门" in level or "beginner" in level.lower():
            return "beginner"
        if "高级" in level or "advanced" in level.lower():
            return "advanced"

        if difficulty == "easy":
            return "beginner"
        if difficulty == "hard":
            return "advanced"
        return "intermediate"

    async def _generate_quiz(self, topic: str, profile: dict, chapter: str, difficulty: str, kb_context: str = "", coverage_block: str = "") -> str:
        # 分阶自适应：不同画像/难度 → 不同重点档，体现"分阶差异化"
        emphasis = self._quiz_tier_emphasis(profile, difficulty)
        if emphasis == "beginner":
            tier_rule = (
                "本题重点档为「初级」：初级档题量最多（占一半以上），重点巩固基础概念与直接应用；"
                "中级、高级档保留少量进阶题，方便基础薄弱的学生逐级挑战。"
            )
        elif emphasis == "advanced":
            tier_rule = (
                "本题重点档为「高级」：高级档题量最多（占一半以上），突出综合应用、拓展与开放式思考；"
                "初级档只保留少量基础题，避免重复已掌握的内容。"
            )
        else:
            tier_rule = (
                "本题三档均衡：初级、中级、高级题量大致相同，全面检验各层次掌握情况。"
            )

        prompt = self._inject_kb(f"""请生成关于"{topic}"的分阶测试题。

要求：
- 难度等级：{difficulty}
- 所属章节：{chapter}
- 使用Markdown格式
- 标题格式：# 分阶测试题：{topic}

三个难度档（严格按此顺序输出，每档 ≥ 2 题）：
## 初级
考查基础概念与直接应用，每档 ≥ 2 题
## 中级
考查知识综合与中等难度推理，每档 ≥ 2 题
## 高级
考查综合应用、拓展与开放式思考，每档 ≥ 2 题

每题格式（题型 + 题目 + 答案 + 解析）：
**题型：** 选择 / 判断 / 简答
**题目：** 题目内容
**答案：** 正确答案（选择题给出选项与正确项）
**解析：** 解题思路与涉及的知识点说明

{tier_rule}

- 内容末尾用"## 参考来源"列出知识库引用的来源（含来源名称），没有引用则不编造
- 在文档末尾额外附一段 ```json 代码块，包含可交互客观题（仅单选/判断，供页面内直接作答判分），格式如下：
```json
[
  {{"type": "choice", "question": "题干", "options": ["选项A", "选项B", "选项C", "选项D"], "answer": 0, "explanation": "解析", "difficulty_tier": "easy", "topic": "{topic}"}}
]
```

学生背景：{self._format_profile(profile)}""", kb_context, coverage_block)
        return await self._call_llm(prompt)