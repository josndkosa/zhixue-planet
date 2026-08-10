"""知识库服务 - BM25 检索"""
import json
import math
import os
import re
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Chunk:
    """知识库分段"""
    chapter_id: str
    chapter_title: str
    section_title: str
    content: str
    source: str  # "人工智能导论 第4章 机器学习基础"
    tokens: list[str] = field(default_factory=list, repr=False)


class KnowledgeBase:
    """知识库 - 加载课程内容并提供 BM25 检索"""

    def __init__(self, base_dir: str | None = None):
        if base_dir is None:
            base_dir = os.path.join(os.path.dirname(__file__), "..", "..", "knowledge_base")
        self.base_dir = Path(base_dir)
        self.chunks: list[Chunk] = []
        self._loaded = False
        # P1-2：chapter_id → topics 映射（来自 index.json）
        self.course_topics: dict[str, list[str]] = {}

        # BM25 参数
        self.k1 = 1.5
        self.b = 0.75
        self.avgdl = 0.0
        self.df: dict[str, int] = {}  # term -> 包含该 term 的 chunk 数
        self.N = 0  # chunk 总数

    def load(self):
        """加载所有课程内容并分段"""
        if self._loaded:
            return

        for course_dir in self.base_dir.iterdir():
            if not course_dir.is_dir():
                continue
            index_path = course_dir / "index.json"
            if not index_path.exists():
                continue

            with open(index_path, encoding="utf-8") as f:
                index = json.load(f)

            course_name = index.get("course_name", course_dir.name)

            for chapter_meta in index.get("chapters", []):
                chapter_file = course_dir / chapter_meta["file"]
                if not chapter_file.exists():
                    continue

                content = chapter_file.read_text(encoding="utf-8")
                chapter_title = chapter_meta["title"]
                chapter_id = chapter_meta["id"]
                source = f"{course_name} {chapter_id.replace('_', ' ').title()} {chapter_title}"

                # P1-2：填充 course_topics 映射（覆盖已有）
                if "topics" in chapter_meta:
                    self.course_topics[chapter_id] = list(chapter_meta["topics"])

                sections = self._split_sections(content, chapter_id, chapter_title, source)
                self.chunks.extend(sections)

        # 构建 BM25 索引
        self._build_index()
        self._loaded = True

    def search(self, query: str, top_k: int = 3) -> list[dict]:
        """BM25 检索，返回最相关的 chunk"""
        if not self._loaded:
            self.load()

        if not self.chunks:
            return []

        query_tokens = self._tokenize(query)
        if not query_tokens:
            return []

        scores = []
        for chunk in self.chunks:
            score = self._bm25_score(query_tokens, chunk)
            scores.append((score, chunk))

        scores.sort(key=lambda x: x[0], reverse=True)

        results = []
        for score, chunk in scores[:top_k]:
            if score <= 0:
                break
            results.append({
                "chapter_id": chunk.chapter_id,  # P1-2：search_topics 需用
                "chapter_title": chunk.chapter_title,
                "section_title": chunk.section_title,
                "content": chunk.content,
                "source": chunk.source,
                "score": round(score, 3),
            })

        return results

    def search_topics(
        self,
        message: str,
        top_k_per_topic: int = 2,
        max_total: int = 8,
    ) -> list[dict]:
        """P1-2 按核心点分路检索（spec §3.1）

        1. 用 message 检索 1 次定位目标章节（取第一条 hit 的 chapter_id）
        2. 取该章节的 topics 列表（self.course_topics）
        3. 对每个 topic 调 self.search(topic, top_k=top_k_per_topic)
        4. 合并所有结果，按 score 降序、按 (source, section_title) 去重，截 max_total

        若定位章节失败或无 topics → 退化到 self.search(message, top_k=max_total)。
        """
        if not self._loaded:
            self.load()

        # 1. 定位章节
        first_hit = self.search(message, top_k=1)
        chapter_id = first_hit[0]["chapter_id"] if first_hit else None
        topics = self.course_topics.get(chapter_id, []) if chapter_id else []

        # 退化：无定位 / 无 topics → 单次检索
        if not topics:
            return self.search(message, top_k=max_total)

        # 2. per-topic 检索 + 合并去重
        seen: set[tuple[str, str]] = set()
        merged: dict[tuple[str, str], dict] = {}  # 用 dict 保留 score 最高的版本
        for topic in topics:
            if not topic:
                continue
            for hit in self.search(topic, top_k=top_k_per_topic):
                key = (hit.get("source", ""), hit.get("section_title", ""))
                if key in seen:
                    continue
                seen.add(key)
                # 同 key 的 chunk 保留 score 最高的
                if key not in merged or hit.get("score", 0) > merged[key].get("score", 0):
                    merged[key] = hit

        # 3. 按 score 降序截断
        results = sorted(merged.values(), key=lambda x: x.get("score", 0), reverse=True)
        return results[:max_total]

    def _split_sections(self, content: str, chapter_id: str, chapter_title: str, source: str) -> list[Chunk]:
        """按 ## 标题分段"""
        chunks = []
        current_title = chapter_title
        current_lines: list[str] = []

        for line in content.split("\n"):
            if line.startswith("## "):
                # 保存上一个 section
                if current_lines:
                    text = "\n".join(current_lines).strip()
                    if text:
                        chunk = Chunk(
                            chapter_id=chapter_id,
                            chapter_title=chapter_title,
                            section_title=current_title,
                            content=text,
                            source=source,
                        )
                        chunk.tokens = self._tokenize(text)
                        chunks.append(chunk)
                current_title = line.lstrip("# ").strip()
                current_lines = []
            else:
                current_lines.append(line)

        # 最后一个 section
        if current_lines:
            text = "\n".join(current_lines).strip()
            if text:
                chunk = Chunk(
                    chapter_id=chapter_id,
                    chapter_title=chapter_title,
                    section_title=current_title,
                    content=text,
                    source=source,
                )
                chunk.tokens = self._tokenize(text)
                chunks.append(chunk)

        return chunks

    def _tokenize(self, text: str) -> list[str]:
        """中文分词：按标点/空格分割 + 2-gram 字符级"""
        # 移除 markdown 标记
        text = re.sub(r'[#*`\[\](){}|>_~=]', ' ', text)
        text = text.lower()

        tokens = []

        # 按空格和标点分割
        segments = re.split(r'[\s,.;!?，。；！？：:、\n\r]+', text)
        for seg in segments:
            if not seg:
                continue
            # 英文单词直接作为 token
            if re.match(r'^[a-z][a-z0-9_\-]+$', seg):
                tokens.append(seg)
            else:
                # 中文：2-gram
                for i in range(len(seg) - 1):
                    tokens.append(seg[i:i+2])
                # 单字也保留（用于短词匹配）
                if len(seg) <= 4:
                    for ch in seg:
                        tokens.append(ch)

        return tokens

    def _build_index(self):
        """构建 BM25 索引"""
        self.N = len(self.chunks)
        if self.N == 0:
            return

        total_len = 0
        for chunk in self.chunks:
            total_len += len(chunk.tokens)
            seen = set(chunk.tokens)
            for token in seen:
                self.df[token] = self.df.get(token, 0) + 1

        self.avgdl = total_len / self.N

    def _bm25_score(self, query_tokens: list[str], chunk: Chunk) -> float:
        """计算 BM25 分数"""
        if not chunk.tokens:
            return 0.0

        dl = len(chunk.tokens)
        score = 0.0

        # term frequency in chunk
        tf_map: dict[str, int] = {}
        for t in chunk.tokens:
            tf_map[t] = tf_map.get(t, 0) + 1

        seen = set()
        for qt in query_tokens:
            if qt in seen:
                continue
            seen.add(qt)

            tf = tf_map.get(qt, 0)
            df = self.df.get(qt, 0)

            if df == 0 or tf == 0:
                continue

            idf = math.log((self.N - df + 0.5) / (df + 0.5) + 1)
            tf_norm = (tf * (self.k1 + 1)) / (tf + self.k1 * (1 - self.b + self.b * dl / self.avgdl))
            score += idf * tf_norm

        return score


# 全局单例
kb = KnowledgeBase()
