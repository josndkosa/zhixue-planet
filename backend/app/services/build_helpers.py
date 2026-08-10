"""build_eval_dataset.py 的 helpers（P0-9 / P1-2 共用）"""
import re


_BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
_NOTE_RE = re.compile(r"[（(][^）)]*[）)]")


def _extract_concepts(chapter_md: str) -> list[str]:
    """spec §2：从 ## X.3 核心概念 段落抽取加粗术语作为核心知识点

    - 定位含"核心概念"的 ## 小节
    - 提取 - **...** 加粗行的术语部分
    - 清理：去 **、去 "（...）" 中文注
    - 过滤：去掉 "步骤" 开头项（来自实操步骤段，混进来要排除）
    - 去重（保留首次出现）
    """
    sections = re.split(r"^## ", chapter_md, flags=re.MULTILINE)
    target_section = None
    for s in sections:
        first_line = s.split("\n", 1)[0]
        if "核心概念" in first_line:
            target_section = s
            break
    if not target_section:
        return []

    concepts: list[str] = []
    seen: set[str] = set()
    for bold_text in _BOLD_RE.findall(target_section):
        clean = _NOTE_RE.sub("", bold_text).strip()
        if clean.startswith("步骤"):
            continue
        if not clean:
            continue
        if clean in seen:
            continue
        seen.add(clean)
        concepts.append(clean)
    return concepts