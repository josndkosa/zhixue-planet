"""资源生成智能体"""
from app.agents.base import BaseAgent
from app.services.xinghuo import XinghuoService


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
            "html_animation": self._generate_html_animation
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
        content = await generator(topic, profile, chapter, difficulty, kb_context, coverage_block)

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