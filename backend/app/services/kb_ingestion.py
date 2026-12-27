"""自助知识库构建与质检发布流水线（Draft -> 切片质检预览 -> Published）"""
from __future__ import annotations

import io
import json
import logging
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from app.services.knowledge_base import KnowledgeBase, kb as default_kb
from app.services.xinghuo import Message, xinghuo_service

logger = logging.getLogger(__name__)

DOMAIN_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{1,48}$")
SUPPORTED_EXTENSIONS = {".md", ".markdown", ".txt", ".docx", ".pdf"}

# PDF 章节标题正则
_PDF_CHAPTER_RE = re.compile(r"^(第[一二三四五六七八九十百0-9]+[章篇单元][：:\s]*.*|Chapter\s+\d+[:.\s]*.*)$", re.IGNORECASE)
_PDF_SECTION_RE = re.compile(r"^(\d+\.\d+(\.\d+)?\s+.{2,50}|[一二三四五六七八九十]+、\s*.{2,40})$")


def validate_domain_id(domain_id: str) -> str:
    clean = (domain_id or "").strip().lower()
    if not DOMAIN_ID_PATTERN.match(clean):
        raise ValueError("domain_id 仅允许小写字母、数字、下划线和连字符（长度 2~49，且不能以 _ 或 . 开头）")
    return clean


def _decode_text(raw_bytes: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return raw_bytes.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw_bytes.decode("utf-8", errors="replace")


def assess_chunk_quality(chapter_title: str, section_title: str, content: str) -> dict:
    """确定性切片质量评估：长度、乱码率、标题完整性与公式括号断裂检测。"""
    text = (content or "").strip()
    char_count = len(text)
    issues: list[str] = []
    score = 100

    # 1. 字符长度合理性
    if char_count < 60:
        issues.append(f"切片过短（{char_count} 字），疑似残片或标题页噪音")
        score -= 50
    elif char_count < 200:
        issues.append(f"切片偏短（{char_count} 字），建议与相邻小节合并")
        score -= 20
    elif char_count > 1200:
        issues.append(f"切片偏长（{char_count} 字），可能影响检索精度")
        score -= 15

    # 2. 乱码 / 控制字符 / 私有区字符占比
    bad_chars = 0
    for ch in text:
        code = ord(ch)
        if (
            ch == "\ufffd"
            or (code < 32 and ch not in ("\n", "\r", "\t"))
            or (0xE000 <= code <= 0xF8FF)  # Private Use Area 常见 PDF 字体错码
        ):
            bad_chars += 1
    # 常见 UTF-8 误解码连续问号/符号
    mojibake_hits = len(re.findall(r"(?:\?{3,}|Ã.|â€.|ï»¿|□{2,})", text))
    effective_bad = bad_chars + mojibake_hits * 2
    garbled_ratio = (effective_bad / char_count) if char_count else 1.0

    if garbled_ratio > 0.08:
        issues.append(f"疑似乱码/异常字符占比过高（{garbled_ratio * 100:.1f}%）")
        score -= 55
    elif garbled_ratio > 0.02:
        issues.append(f"存在少量异常/疑似乱码字符（{garbled_ratio * 100:.1f}%）")
        score -= 20

    # 3. 公式/代码块未闭合检测
    fence_count = text.count("```")
    if fence_count % 2 == 1:
        issues.append("代码块围栏 ``` 未成对闭合")
        score -= 15
    inline_dollar = len(re.findall(r"(?<!\\)\$", text.replace("$$", "")))
    if inline_dollar % 2 == 1:
        issues.append("行内公式符号 $ 未成对闭合")
        score -= 10

    # 4. 标题完整性
    has_title = bool((section_title or "").strip() or (chapter_title or "").strip())
    if not (section_title or "").strip():
        issues.append("缺失小节标题")
        score -= 15

    score = max(0, min(100, score))
    if garbled_ratio > 0.08 or char_count < 60:
        quality_status = "bad"
    elif issues:
        quality_status = "warn"
    else:
        quality_status = "good"

    return {
        "char_count": char_count,
        "garbled_ratio": round(garbled_ratio, 4),
        "has_title": has_title,
        "quality_score": score,
        "quality_status": quality_status,
        "issues": issues,
    }


def _split_long_text(text: str, min_chars: int = 400, max_chars: int = 900) -> list[str]:
    """按自然段与中文句号边界切分长文本，尽量保持每段在 400~900 字。"""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]
    if not paragraphs:
        return []

    pieces: list[str] = []
    for para in paragraphs:
        if len(para) <= max_chars:
            pieces.append(para)
            continue
        # 长段按句子边界切分
        sentences = re.split(r"(?<=[。！？；.!?\n])", para)
        cur = ""
        for sent in sentences:
            if not sent:
                continue
            if len(cur) + len(sent) <= max_chars:
                cur += sent
            else:
                if cur.strip():
                    pieces.append(cur.strip())
                if len(sent) > max_chars:
                    # 极端无标点长串硬切
                    for i in range(0, len(sent), max_chars):
                        seg = sent[i:i + max_chars].strip()
                        if seg:
                            pieces.append(seg)
                    cur = ""
                else:
                    cur = sent
        if cur.strip():
            pieces.append(cur.strip())

    # 合并过短相邻块（不超出 max_chars）
    merged: list[str] = []
    for p in pieces:
        if merged and len(merged[-1]) < min_chars and len(merged[-1]) + len(p) + 2 <= max_chars:
            merged[-1] = f"{merged[-1]}\n\n{p}"
        else:
            merged.append(p)
    return merged


def _parse_markdown_or_txt(text: str, default_chapter: str) -> list[dict]:
    """按 # / ## 标题层级解析 Markdown 或纯文本为结构化 section 列表。"""
    chapter_title = default_chapter or "未命名章节"
    section_title = ""
    lines_buf: list[str] = []
    sections: list[dict] = []

    def flush():
        body = "\n".join(lines_buf).strip()
        if body:
            sections.append({
                "chapter_title": chapter_title,
                "section_title": section_title or chapter_title,
                "content": body,
            })

    for line in text.replace("\r\n", "\n").split("\n"):
        if line.startswith("# ") and not line.startswith("## "):
            flush()
            lines_buf = []
            chapter_title = line[2:].strip() or chapter_title
            section_title = ""
        elif line.startswith("## "):
            flush()
            lines_buf = []
            section_title = line[3:].strip()
        elif line.startswith("### ") and not section_title:
            flush()
            lines_buf = []
            section_title = line[4:].strip()
        else:
            lines_buf.append(line)
    flush()

    if not sections and text.strip():
        sections.append({
            "chapter_title": chapter_title,
            "section_title": chapter_title,
            "content": text.strip(),
        })
    return sections


def _parse_docx(raw_bytes: bytes, default_chapter: str) -> list[dict]:
    """使用 python-docx 读取 Word Heading 样式与正文/表格。"""
    from docx import Document

    doc = Document(io.BytesIO(raw_bytes))
    chapter_title = default_chapter or "导入文档"
    section_title = ""
    lines_buf: list[str] = []
    sections: list[dict] = []

    def flush():
        body = "\n\n".join(x for x in lines_buf if x.strip()).strip()
        if body:
            sections.append({
                "chapter_title": chapter_title,
                "section_title": section_title or chapter_title,
                "content": body,
            })

    for para in doc.paragraphs:
        txt = (para.text or "").strip()
        if not txt:
            continue
        style_name = (para.style.name or "").lower() if para.style else ""
        if "heading 1" in style_name or style_name == "title":
            flush()
            lines_buf = []
            chapter_title = txt
            section_title = ""
        elif "heading 2" in style_name or "heading 3" in style_name:
            flush()
            lines_buf = []
            section_title = txt
        else:
            lines_buf.append(txt)

    # 追加表格内容（转为 Markdown pipe 表格，避免丢失重要参数表）
    for table in doc.tables:
        rows = []
        for row in table.rows:
            cells = [c.text.replace("\n", " ").strip() for c in row.cells]
            if any(cells):
                rows.append("| " + " | ".join(cells) + " |")
        if len(rows) >= 2:
            header_sep = "| " + " | ".join(["---"] * (rows[0].count("|") - 1)) + " |"
            lines_buf.append("\n".join([rows[0], header_sep] + rows[1:]))

    flush()
    if not sections:
        raise ValueError("DOCX 文档中未解析出有效正文内容，请检查文档是否为空。")
    return sections


def _parse_pdf(raw_bytes: bytes, default_chapter: str) -> list[dict]:
    """使用 PyMuPDF 提取原生文本型 PDF；拒绝纯图片扫描件。"""
    import fitz  # pymupdf

    try:
        doc = fitz.open(stream=raw_bytes, filetype="pdf")
    except Exception as e:
        raise ValueError(f"PDF 文件损坏或无法解析：{e}") from e

    page_count = max(1, len(doc))
    page_texts: list[str] = []
    total_non_ws = 0
    for page in doc:
        txt = page.get_text("text") or ""
        page_texts.append(txt)
        total_non_ws += len(re.sub(r"\s+", "", txt))
    doc.close()

    avg_per_page = total_non_ws / page_count
    if total_non_ws < 40 or avg_per_page < 15:
        raise ValueError(
            "检测到该 PDF 为纯图片扫描件或缺少有效文本层，无法安全切片。"
            "为防止脏切片污染事实核查基准，请上传原生文本型 PDF、DOCX 或 Markdown 文档。"
        )

    chapter_title = default_chapter or "导入讲义"
    section_title = ""
    lines_buf: list[str] = []
    sections: list[dict] = []

    def flush():
        body = "\n".join(lines_buf).strip()
        if body:
            sections.append({
                "chapter_title": chapter_title,
                "section_title": section_title or chapter_title,
                "content": body,
            })

    for page_txt in page_texts:
        for raw_line in page_txt.replace("\r\n", "\n").split("\n"):
            line = raw_line.strip()
            if not line:
                if lines_buf and lines_buf[-1] != "":
                    lines_buf.append("")
                continue
            if len(line) <= 60 and _PDF_CHAPTER_RE.match(line):
                flush()
                lines_buf = []
                chapter_title = line
                section_title = ""
            elif len(line) <= 60 and _PDF_SECTION_RE.match(line):
                flush()
                lines_buf = []
                section_title = line
            else:
                lines_buf.append(line)
    flush()
    return sections


def parse_and_chunk_document(
    filename: str,
    raw_bytes: bytes,
    domain_id: str,
    course_name: str,
    chapter_title_override: Optional[str] = None,
    min_chars: int = 400,
    max_chars: int = 900,
) -> list[dict]:
    """统一解析 MD/TXT/DOCX/PDF 并切分为带质量评分的结构化草稿切片。"""
    ext = Path(filename or "").suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"不支持的文件格式: {ext or '未知'}（支持 .md / .txt / .docx / .pdf）")
    if not raw_bytes:
        raise ValueError("上传文件内容为空")

    stem = Path(filename).stem
    default_chapter = (chapter_title_override or stem or "未命名章节").strip()

    if ext in (".md", ".markdown", ".txt"):
        raw_sections = _parse_markdown_or_txt(_decode_text(raw_bytes), default_chapter)
    elif ext == ".docx":
        raw_sections = _parse_docx(raw_bytes, default_chapter)
    else:
        raw_sections = _parse_pdf(raw_bytes, default_chapter)

    # 汇总成结构化 chunks（400~900 字）
    chunks: list[dict] = []
    chapter_order: dict[str, int] = {}
    for sec in raw_sections:
        ch_title = (chapter_title_override or sec["chapter_title"]).strip()
        if ch_title not in chapter_order:
            chapter_order[ch_title] = len(chapter_order) + 1
        ch_idx = chapter_order[ch_title]
        ch_id = f"chapter_{ch_idx}"

        sec_title = (sec["section_title"] or ch_title).strip()
        parts = _split_long_text(sec["content"], min_chars=min_chars, max_chars=max_chars)
        if not parts and sec["content"].strip():
            parts = [sec["content"].strip()]

        for pi, part in enumerate(parts, start=1):
            display_sec = sec_title if len(parts) == 1 else f"{sec_title}（片段{pi}）"
            quality = assess_chunk_quality(ch_title, display_sec, part)
            chunks.append({
                "chunk_id": f"{domain_id}-{uuid.uuid4().hex[:8]}",
                "chapter_id": ch_id,
                "chapter_title": ch_title,
                "section_title": display_sec,
                "content": part,
                "source_file": filename,
                "source": f"{course_name} {ch_id.replace('_', ' ').title()} {ch_title}",
                "core_points": [],
                **quality,
            })

    if not chunks:
        raise ValueError("未能从文档中切分出有效文本切片")
    return chunks


class KBIngestionService:
    """知识库领域管理与草稿质检发布服务。"""

    def __init__(self, kb_instance: KnowledgeBase | None = None):
        self.kb = kb_instance or default_kb

    @property
    def base_dir(self) -> Path:
        return self.kb.base_dir

    def _domain_dir(self, domain_id: str) -> Path:
        clean = validate_domain_id(domain_id)
        return self.base_dir / clean

    def _read_index(self, domain_id: str) -> dict:
        d_dir = self._domain_dir(domain_id)
        idx_path = d_dir / "index.json"
        if not idx_path.exists():
            raise FileNotFoundError(f"领域知识库不存在: {domain_id}")
        return json.loads(idx_path.read_text(encoding="utf-8"))

    def _write_index(self, domain_id: str, index_data: dict) -> None:
        d_dir = self._domain_dir(domain_id)
        d_dir.mkdir(parents=True, exist_ok=True)
        index_data["updated_at"] = datetime.now(timezone.utc).isoformat()
        (d_dir / "index.json").write_text(
            json.dumps(index_data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def _draft_path(self, domain_id: str) -> Path:
        return self._domain_dir(domain_id) / "draft_chunks.json"

    def _load_staging_chunks(self, domain_id: str) -> list[dict]:
        p = self._draft_path(domain_id)
        if not p.exists():
            return []
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return []

    def _save_staging_chunks(self, domain_id: str, chunks: list[dict]) -> None:
        p = self._draft_path(domain_id)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(chunks, ensure_ascii=False, indent=2), encoding="utf-8")

    def _export_published_to_chunks(self, domain_id: str) -> list[dict]:
        """从已发布章节 Markdown 读取当前切片并附带质量诊断。"""
        idx = self._read_index(domain_id)
        d_dir = self._domain_dir(domain_id)
        course_name = idx.get("course_name", domain_id)
        chunks: list[dict] = []
        for ch_meta in idx.get("chapters") or []:
            fpath = d_dir / ch_meta.get("file", "")
            if not fpath.exists():
                continue
            ch_id = ch_meta.get("id", fpath.stem)
            ch_title = ch_meta.get("title", ch_id)
            raw = fpath.read_text(encoding="utf-8")
            sec_title = ch_title
            buf: list[str] = []
            sec_idx = 0

            def flush():
                nonlocal sec_idx
                body = "\n".join(buf).strip()
                if not body:
                    return
                sec_idx += 1
                q = assess_chunk_quality(ch_title, sec_title, body)
                chunks.append({
                    "chunk_id": f"{domain_id}:{ch_id}:{sec_idx}",
                    "chapter_id": ch_id,
                    "chapter_title": ch_title,
                    "section_title": sec_title,
                    "content": body,
                    "source_file": ch_meta.get("file", ""),
                    "source": f"{course_name} {ch_id.replace('_', ' ').title()} {ch_title}",
                    "core_points": ch_meta.get("topics") or [],
                    **q,
                })

            for line in raw.replace("\r\n", "\n").split("\n"):
                if line.startswith("## "):
                    flush()
                    buf = []
                    sec_title = line[3:].strip()
                elif line.startswith("# ") and not buf:
                    continue
                else:
                    buf.append(line)
            flush()
        return chunks

    @staticmethod
    def summarize_quality(chunks: list[dict]) -> dict:
        good = sum(1 for c in chunks if c.get("quality_status") == "good")
        warn = sum(1 for c in chunks if c.get("quality_status") == "warn")
        bad = sum(1 for c in chunks if c.get("quality_status") == "bad")
        avg_score = round(sum(c.get("quality_score", 0) for c in chunks) / len(chunks), 1) if chunks else 0.0
        return {"total": len(chunks), "good": good, "warn": warn, "bad": bad, "avg_score": avg_score}

    def list_domains_admin(self) -> list[dict]:
        """管理端返回全部领域（published + draft）及质检摘要。"""
        self.kb.reload()
        items = self.kb.list_domains(include_draft=True)
        for item in items:
            did = item["domain_id"]
            staging = self._load_staging_chunks(did)
            if staging:
                item["quality_summary"] = self.summarize_quality(staging)
                item["draft_chunk_count"] = len(staging)
            else:
                chunks = self._export_published_to_chunks(did)
                item["quality_summary"] = self.summarize_quality(chunks)
                item["draft_chunk_count"] = 0
        return items

    def create_domain(self, domain_id: str, course_name: str, description: str = "") -> dict:
        clean_id = validate_domain_id(domain_id)
        d_dir = self._domain_dir(clean_id)
        if (d_dir / "index.json").exists():
            raise ValueError(f"领域 ID 已存在: {clean_id}")
        (d_dir / "chapters").mkdir(parents=True, exist_ok=True)
        index_data = {
            "domain_id": clean_id,
            "course_name": (course_name or clean_id).strip(),
            "description": (description or "").strip(),
            "status": "draft",
            "chapters": [],
            "total_chapters": 0,
        }
        self._write_index(clean_id, index_data)
        self.kb.reload()
        return index_data

    def ingest_upload(
        self,
        domain_id: str,
        filename: str,
        raw_bytes: bytes,
        chapter_title: Optional[str] = None,
        replace_existing: bool = False,
    ) -> dict:
        """上传文档解析为 draft 切片，不直接污染线上已发布检索索引。"""
        clean_id = validate_domain_id(domain_id)
        idx = self._read_index(clean_id)
        course_name = idx.get("course_name", clean_id)

        new_chunks = parse_and_chunk_document(
            filename=filename,
            raw_bytes=raw_bytes,
            domain_id=clean_id,
            course_name=course_name,
            chapter_title_override=chapter_title,
        )

        existing = [] if replace_existing else self._load_staging_chunks(clean_id)
        if not existing and not replace_existing and idx.get("status") == "published":
            existing = self._export_published_to_chunks(clean_id)

        # 为新增章节重新分配不冲突的 chapter_id
        used_ch_ids = {c["chapter_id"]: c["chapter_title"] for c in existing}
        title_to_id = {v: k for k, v in used_ch_ids.items()}
        next_num = len(used_ch_ids) + 1
        for c in new_chunks:
            if c["chapter_title"] in title_to_id:
                c["chapter_id"] = title_to_id[c["chapter_title"]]
            else:
                ch_id = f"chapter_{next_num}"
                next_num += 1
                title_to_id[c["chapter_title"]] = ch_id
                c["chapter_id"] = ch_id
            c["source"] = f"{course_name} {c['chapter_id'].replace('_', ' ').title()} {c['chapter_title']}"

        merged = existing + new_chunks
        self._save_staging_chunks(clean_id, merged)
        self.kb.reload()
        return {
            "domain_id": clean_id,
            "filename": filename,
            "added_chunks": len(new_chunks),
            "total_chunks": len(merged),
            "quality_summary": self.summarize_quality(new_chunks),
            "chunks": new_chunks,
        }

    def get_chunks(self, domain_id: str) -> dict:
        clean_id = validate_domain_id(domain_id)
        idx = self._read_index(clean_id)
        staging = self._load_staging_chunks(clean_id)
        is_staging = bool(staging)
        chunks = staging if is_staging else self._export_published_to_chunks(clean_id)
        return {
            "domain_id": clean_id,
            "course_name": idx.get("course_name", clean_id),
            "status": idx.get("status", "draft"),
            "is_staging": is_staging,
            "quality_summary": self.summarize_quality(chunks),
            "chunks": chunks,
        }

    def _ensure_staging(self, domain_id: str) -> list[dict]:
        staging = self._load_staging_chunks(domain_id)
        if staging:
            return staging
        published = self._export_published_to_chunks(domain_id)
        self._save_staging_chunks(domain_id, published)
        return published

    def update_chunk(
        self,
        domain_id: str,
        chunk_id: str,
        chapter_title: Optional[str] = None,
        section_title: Optional[str] = None,
        content: Optional[str] = None,
    ) -> dict:
        clean_id = validate_domain_id(domain_id)
        idx = self._read_index(clean_id)
        course_name = idx.get("course_name", clean_id)
        chunks = self._ensure_staging(clean_id)
        target = next((c for c in chunks if c["chunk_id"] == chunk_id), None)
        if not target:
            raise FileNotFoundError(f"未找到切片: {chunk_id}")

        if chapter_title is not None:
            target["chapter_title"] = chapter_title.strip()
        if section_title is not None:
            target["section_title"] = section_title.strip()
        if content is not None:
            target["content"] = content.strip()

        target["source"] = f"{course_name} {target['chapter_id'].replace('_', ' ').title()} {target['chapter_title']}"
        q = assess_chunk_quality(target["chapter_title"], target["section_title"], target["content"])
        target.update(q)
        self._save_staging_chunks(clean_id, chunks)
        return {"chunk": target, "quality_summary": self.summarize_quality(chunks)}

    def delete_chunk(self, domain_id: str, chunk_id: str) -> dict:
        clean_id = validate_domain_id(domain_id)
        chunks = self._ensure_staging(clean_id)
        before = len(chunks)
        chunks = [c for c in chunks if c["chunk_id"] != chunk_id]
        if len(chunks) == before:
            raise FileNotFoundError(f"未找到切片: {chunk_id}")
        self._save_staging_chunks(clean_id, chunks)
        return {"deleted": chunk_id, "remaining": len(chunks), "quality_summary": self.summarize_quality(chunks)}

    async def extract_core_points_and_quiz(
        self,
        domain_id: str,
        generate_quiz: bool = False,
        quiz_count: int = 6,
    ) -> dict:
        """为草稿切片调用 LLM_FAST_MODEL 抽取核心考点，并可选生成配套测验题草稿。"""
        clean_id = validate_domain_id(domain_id)
        data = self.get_chunks(clean_id)
        chunks = data["chunks"]
        if not chunks:
            raise ValueError("当前领域无切片可供抽取考点")

        # 按章聚合文本
        chapters: dict[str, dict] = {}
        for c in chunks:
            cid = c["chapter_id"]
            if cid not in chapters:
                chapters[cid] = {"chapter_id": cid, "chapter_title": c["chapter_title"], "text": ""}
            chapters[cid]["text"] += f"\n\n## {c['section_title']}\n{c['content']}"

        sample_text = "\n\n".join(
            f"### {ch['chapter_title']}\n{ch['text'][:1200]}"
            for ch in list(chapters.values())[:5]
        )[:4500]

        quiz_instruction = ""
        if generate_quiz:
            quiz_n = max(5, min(10, int(quiz_count or 6)))
            quiz_instruction = (
                f'，并额外生成 {quiz_n} 道配套单选题放入 "quiz_drafts" 数组，每题格式：'
                '{"question": "...", "options": ["A", "B", "C", "D"], "answer": 0, "difficulty": "easy|medium|hard", "dimension": "考点"}'
            )

        prompt = (
            "你是课程知识工程专家。请从以下教材内容中为每章抽取 3~6 个核心考点"
            f"{quiz_instruction}。仅输出严格 JSON：\n"
            '{"chapters": [{"chapter_title": "...", "core_points": ["...", "..."]}], "quiz_drafts": []}\n\n'
            f"课程名称：{data['course_name']}\n材料：\n{sample_text}"
        )

        mode = "llm_fast"
        chapter_points: list[dict] = []
        quiz_drafts: list[dict] = []
        try:
            raw = await xinghuo_service.chat_completion(
                [
                    Message(role="system", content="你是严谨的课程考点抽取专家，仅输出合法 JSON。"),
                    Message(role="user", content=prompt),
                ],
                temperature=0.2,
                max_tokens=1500,
                tier="fast",
            )
            match = re.search(r"\{[\s\S]*\}", raw)
            parsed = json.loads(match.group(0)) if match else json.loads(raw)
            if isinstance(parsed, dict):
                chapter_points = parsed.get("chapters") or []
                quiz_drafts = parsed.get("quiz_drafts") or []
        except Exception as e:
            logger.info("LLM 考点抽取不可用，降级为确定性规则抽取: %s", e)
            mode = "rule_fallback"
            for ch in chapters.values():
                pts = re.findall(r"\*\*([^*]{2,20})\*\*", ch["text"])
                dedup = list(dict.fromkeys(p.strip() for p in pts))[:6]
                if not dedup:
                    dedup = [c["section_title"][:20] for c in chunks if c["chapter_id"] == ch["chapter_id"]][:5]
                chapter_points.append({"chapter_title": ch["chapter_title"], "core_points": dedup})

        # 回写 core_points 到草稿切片（便于预览）
        cp_map = {
            str(item.get("chapter_title", "")).strip(): list(item.get("core_points") or [])
            for item in chapter_points
            if isinstance(item, dict)
        }
        staging = self._ensure_staging(clean_id)
        for c in staging:
            if c["chapter_title"] in cp_map and cp_map[c["chapter_title"]]:
                c["core_points"] = cp_map[c["chapter_title"]]
        self._save_staging_chunks(clean_id, staging)

        return {
            "domain_id": clean_id,
            "mode": mode,
            "chapters": chapter_points,
            "quiz_drafts": quiz_drafts if generate_quiz else [],
        }

    async def publish_domain(self, domain_id: str, allow_bad: bool = False) -> dict:
        """发布草稿上线：落盘章节 Markdown、置 status=published、重载检索索引并尝试建向量。"""
        clean_id = validate_domain_id(domain_id)
        idx = self._read_index(clean_id)
        d_dir = self._domain_dir(clean_id)
        chapters_dir = d_dir / "chapters"
        chapters_dir.mkdir(parents=True, exist_ok=True)

        staging = self._load_staging_chunks(clean_id)
        if staging:
            bad_chunks = [c for c in staging if c.get("quality_status") == "bad"]
            usable_chunks = [c for c in staging if c.get("quality_status") != "bad"]
            if not allow_bad and bad_chunks and not usable_chunks:
                raise ValueError("所有切片均未通过质量检查（bad），请先编辑或剔除问题切片后再发布。")
            chunks_to_publish = staging if allow_bad else usable_chunks
            if not chunks_to_publish:
                raise ValueError("没有可发布的有效切片")

            # 按章节写 Markdown 文件
            grouped: dict[str, list[dict]] = {}
            for c in chunks_to_publish:
                grouped.setdefault(c["chapter_id"], []).append(c)

            # 清理旧章节文件（保留即将写入的）
            for old_md in chapters_dir.glob("*.md"):
                old_md.unlink(missing_ok=True)

            chapter_metas = []
            for order_idx, (cid, ch_chunks) in enumerate(grouped.items(), start=1):
                safe_cid = re.sub(r"[^a-zA-Z0-9_-]", "_", cid) or f"chapter_{order_idx}"
                ch_title = ch_chunks[0]["chapter_title"]
                md_lines = [f"# {ch_title}", ""]
                topics: list[str] = []
                for sc in ch_chunks:
                    md_lines.append(f"## {sc['section_title']}")
                    md_lines.append("")
                    md_lines.append(sc["content"].strip())
                    md_lines.append("")
                    for pt in sc.get("core_points") or []:
                        if pt not in topics:
                            topics.append(pt)
                rel_file = f"chapters/{safe_cid}.md"
                (d_dir / rel_file).write_text("\n".join(md_lines).strip() + "\n", encoding="utf-8")
                chapter_metas.append({
                    "id": safe_cid,
                    "title": ch_title,
                    "file": rel_file,
                    "topics": topics[:8],
                })

            idx["chapters"] = chapter_metas
            idx["total_chapters"] = len(chapter_metas)
            # 清理 staging 文件
            self._draft_path(clean_id).unlink(missing_ok=True)
        elif not idx.get("chapters"):
            raise ValueError("当前领域无任何切片或章节内容，无法发布。")

        idx["status"] = "published"
        self._write_index(clean_id, idx)
        self.kb.reload()
        vec_result = await self.kb.build_domain_embeddings(clean_id)
        return {
            "domain_id": clean_id,
            "status": "published",
            "total_chapters": idx.get("total_chapters", 0),
            "embedding": vec_result,
        }

    def unpublish_domain(self, domain_id: str) -> dict:
        """下线回退为 draft，学生端检索立即屏蔽该领域。"""
        clean_id = validate_domain_id(domain_id)
        idx = self._read_index(clean_id)
        if not self._draft_path(clean_id).exists():
            self._save_staging_chunks(clean_id, self._export_published_to_chunks(clean_id))
        idx["status"] = "draft"
        self._write_index(clean_id, idx)
        self.kb.reload()
        return {"domain_id": clean_id, "status": "draft"}


kb_ingestion = KBIngestionService()
