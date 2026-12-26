"""质疑 Agent —— 对资源生成 Agent 的输出做对抗性批判（辩论环节）

P0-2 spec §3：高风险类型（document / code_case / reading_material）
生成后由本 Agent 挑错（事实不符 / 超出知识库 / 术语错误 / 步骤不合理），
生成 Agent 据此答辩修正，最后由 review_agent 终审。
"""
import logging
from app.agents.base import BaseAgent
from app.services.xinghuo import XinghuoService


class ChallengeAgent(BaseAgent):
    """质疑者：对照知识库找出生成内容中的事实偏差/超出知识库的表述/不规范的术语与步骤"""

    def __init__(self, xinghuo_service: XinghuoService):
        super().__init__(
            name="质疑专家",
            role="对生成内容做对抗性批判，对照知识库找出事实偏差、超出知识库的表述、不规范的术语与步骤",
            xinghuo_service=xinghuo_service,
        )

    def _build_system_prompt(self) -> str:
        return """你是质疑专家，负责对"资源生成师"的产出做对抗性批判。

逐句核对以下内容与知识库检索片段的对应关系，找出：
1. 事实偏差：与知识库矛盾或夸大
2. 超出知识库：知识库没有支撑的断言（疑似幻觉）
3. 术语/步骤不规范：专业名词错误、步骤不合理、数值存疑

输出严格 JSON：
{
  "challenges": [
    {"quote": "原文中的问题句子（尽量逐字复制）", "issue": "问题说明", "risk": "high|medium|low", "kb_source": "知识库来源章节"}
  ],
  "summary": "一句话总结"
}

没有问题时返回 {"challenges": [], "summary": "未发现明显问题"}。
不要输出 JSON 之外的任何文字。

最多报告 5 条最关键、高置信的质疑，宁缺毋滥；低置信问题并入 summary 即可，不列入 challenges。"""

    async def process(self, input_data: dict) -> dict:
        content = input_data.get("content", "")
        kb_hits = input_data.get("kb_hits", [])

        if not content:
            return {"challenges": [], "summary": "内容为空，跳过质疑"}

        kb_text = "\n\n---\n\n".join(
            f"[{hit.get('source', 'unknown')} / {hit.get('section_title', '')}]\n{hit.get('content', '')}"
            for hit in kb_hits
        ) or "（无相关知识库片段）"

        response = await self._call_llm(
            f"待批判内容：\n{content}\n\n---\n\n知识库检索片段：\n{kb_text}\n\n请按系统提示词输出 JSON。",
            tier="fast",
            max_tokens=900,
            temperature=0.2,
        )
        parsed = self._extract_json(response)

        # 防御：解析失败按"无质疑"处理，不让辩论阻塞主流程，同时打日志并标 parse_error
        if not parsed or not isinstance(parsed.get("challenges"), list):
            logging.warning("质疑 Agent 输出解析失败，响应片段: %s", (response or "")[:200])
            return {
                "challenges": [],
                "summary": "质疑输出解析失败，跳过辩论",
                "parse_error": True,
            }

        return {
            "challenges": parsed["challenges"],
            "summary": parsed.get("summary", ""),
        }