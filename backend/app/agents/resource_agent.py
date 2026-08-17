"""资源生成智能体"""
from app.agents.base import BaseAgent
from app.services.xinghuo import ConfigError, XinghuoService
from app.services.adaptive import quiz_level_for_mastery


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

        return {
            "status": "success",
            "agent": self.name,
            "resource_type": resource_type,
            "content": content,
            "metadata": {
                "topic": topic,
                "chapter": chapter,
                "difficulty": difficulty,
            },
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

学生背景：{self._format_profile(profile)}""", kb_context, coverage_block)
        return await self._call_llm(prompt)