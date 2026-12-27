"""知识库服务 - 多领域隔离 + BM25 / Embedding 向量 RRF 混合检索"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import re
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

import httpx
import numpy as np

from app import config as app_config

logger = logging.getLogger(__name__)


def rrf_fuse(
    bm25_ranked_indices: list[int],
    vec_ranked_indices: list[int],
    k: int = 60,
) -> list[tuple[int, float, Optional[int], Optional[int]]]:
    """倒数秩融合（Reciprocal Rank Fusion）。

    公式：score(d) = 1/(k + rank_bm25) + 1/(k + rank_vec)，rank 为 1-based。
    返回：[(doc_idx, rrf_score, bm25_rank_or_None, vec_rank_or_None), ...] 按分数降序排列。
    """
    scores: dict[int, float] = {}
    bm25_rank_map: dict[int, int] = {}
    vec_rank_map: dict[int, int] = {}

    for rank, idx in enumerate(bm25_ranked_indices, start=1):
        bm25_rank_map[idx] = rank
        scores[idx] = scores.get(idx, 0.0) + 1.0 / (k + rank)

    for rank, idx in enumerate(vec_ranked_indices, start=1):
        vec_rank_map[idx] = rank
        scores[idx] = scores.get(idx, 0.0) + 1.0 / (k + rank)

    merged = [
        (idx, sc, bm25_rank_map.get(idx), vec_rank_map.get(idx))
        for idx, sc in scores.items()
    ]
    merged.sort(key=lambda x: (-x[1], x[2] or 10**9, x[3] or 10**9, x[0]))
    return merged


def _normalize_embeddings_url(base_url: str) -> str:
    url = (base_url or "").strip().rstrip("/")
    if not url:
        return ""
    if url.endswith("/embeddings"):
        return url
    return f"{url}/embeddings"


@dataclass
class Chunk:
    """知识库分段"""
    chapter_id: str
    chapter_title: str
    section_title: str
    content: str
    source: str  # "人工智能导论 Chapter 4 机器学习基础"
    domain_id: str = "ai_intro"
    course_name: str = ""
    chunk_id: str = ""
    tokens: list[str] = field(default_factory=list, repr=False)


class _DomainIndex:
    """单领域独立 BM25 与向量索引容器"""

    def __init__(self, domain_id: str, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75):
        self.domain_id = domain_id
        self.chunks = chunks
        self.k1 = k1
        self.b = b
        self.N = len(chunks)
        self.df: dict[str, int] = {}
        self.avgdl = 0.0
        self.vectors: Optional[np.ndarray] = None  # shape: (N, D), L2-normalized float32
        self.vector_model: str = ""
        self._build_bm25()

    def _build_bm25(self) -> None:
        if self.N == 0:
            return
        total_len = 0
        for chunk in self.chunks:
            total_len += len(chunk.tokens)
            for token in set(chunk.tokens):
                self.df[token] = self.df.get(token, 0) + 1
        self.avgdl = total_len / self.N if self.N else 0.0

    def bm25_score(self, query_tokens: list[str], chunk: Chunk) -> float:
        if not chunk.tokens or self.avgdl <= 0:
            return 0.0
        dl = len(chunk.tokens)
        tf_map: dict[str, int] = {}
        for t in chunk.tokens:
            tf_map[t] = tf_map.get(t, 0) + 1

        score = 0.0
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


class KnowledgeBase:
    """多领域知识库 - 支持严格领域隔离、草稿屏蔽与 BM25/Embedding RRF 混合检索"""

    def __init__(self, base_dir: str | Path | None = None):
        if base_dir is None:
            base_dir = os.path.join(os.path.dirname(__file__), "..", "..", "knowledge_base")
        self.base_dir = Path(base_dir)
        self.chunks: list[Chunk] = []
        self.domains: dict[str, dict] = {}
        self._domain_indexes: dict[str, _DomainIndex] = {}
        self._loaded = False

        # 全局 BM25 参数（供跨领域检索使用）
        self.k1 = 1.5
        self.b = 0.75
        self.avgdl = 0.0
        self.df: dict[str, int] = {}
        self.N = 0

        # 小型查询向量 LRU 缓存（避免重复请求 Embedding 接口）
        self._query_vec_cache: OrderedDict[str, np.ndarray] = OrderedDict()
        self._query_vec_cache_max = 128

    def reload(self) -> None:
        """强制重新扫描知识库目录并重建索引（发布/下线/重建向量后调用）。"""
        self._loaded = False
        self.load(force=True)

    def load(self, force: bool = False) -> None:
        """加载所有知识库元数据；仅将 status == 'published' 的领域加载至可检索索引。"""
        if self._loaded and not force:
            return

        self.chunks = []
        self.domains = {}
        self._domain_indexes = {}
        self.df = {}
        self.avgdl = 0.0
        self.N = 0

        if not self.base_dir.exists():
            self._loaded = True
            return

        for course_dir in sorted(self.base_dir.iterdir(), key=lambda p: p.name):
            if not course_dir.is_dir():
                continue
            # 严禁加载 _ 或 . 前缀目录（例如 _disabled）
            if course_dir.name.startswith("_") or course_dir.name.startswith("."):
                continue

            index_path = course_dir / "index.json"
            if not index_path.exists():
                continue

            try:
                with open(index_path, encoding="utf-8") as f:
                    index = json.load(f)
            except Exception as e:
                logger.warning("读取知识库索引失败 %s: %s", index_path, e)
                continue

            domain_id = str(index.get("domain_id") or course_dir.name).strip()
            course_name = str(index.get("course_name") or domain_id).strip()
            description = str(index.get("description") or "").strip()
            status = str(index.get("status") or "published").strip().lower()
            chapters_meta = list(index.get("chapters") or [])
            updated_at = str(index.get("updated_at") or "")

            has_draft_staging = (course_dir / "draft_chunks.json").exists()
            has_vectors = False
            vector_model = ""

            domain_chunks: list[Chunk] = []
            if status == "published":
                for chapter_meta in chapters_meta:
                    rel_file = chapter_meta.get("file", "")
                    if not rel_file:
                        continue
                    chapter_file = course_dir / rel_file
                    if not chapter_file.exists():
                        continue
                    content = chapter_file.read_text(encoding="utf-8")
                    chapter_title = str(chapter_meta.get("title") or chapter_meta.get("id") or "")
                    chapter_id = str(chapter_meta.get("id") or chapter_file.stem)
                    source = f"{course_name} {chapter_id.replace('_', ' ').title()} {chapter_title}"
                    sections = self._split_sections(
                        content,
                        chapter_id=chapter_id,
                        chapter_title=chapter_title,
                        source=source,
                        domain_id=domain_id,
                        course_name=course_name,
                    )
                    domain_chunks.extend(sections)

                d_idx = _DomainIndex(domain_id, domain_chunks, k1=self.k1, b=self.b)
                vec_arr, vec_model = self._load_domain_vectors(course_dir, domain_chunks)
                if vec_arr is not None:
                    d_idx.vectors = vec_arr
                    d_idx.vector_model = vec_model
                    has_vectors = True
                    vector_model = vec_model

                self._domain_indexes[domain_id] = d_idx
                self.chunks.extend(domain_chunks)

            self.domains[domain_id] = {
                "domain_id": domain_id,
                "dir_name": course_dir.name,
                "course_name": course_name,
                "description": description,
                "status": status,
                "total_chapters": len(chapters_meta),
                "chunk_count": len(domain_chunks),
                "has_vectors": has_vectors,
                "vector_model": vector_model,
                "has_draft_staging": has_draft_staging,
                "updated_at": updated_at,
                "chapters": chapters_meta,
            }

        self._build_global_index()
        self._loaded = True

    def list_domains(self, include_draft: bool = False) -> list[dict]:
        """列出知识库领域；学生端默认只返回 published 领域。"""
        if not self._loaded:
            self.load()
        items = []
        for meta in self.domains.values():
            if not include_draft and meta.get("status") != "published":
                continue
            items.append({
                "domain_id": meta["domain_id"],
                "course_name": meta["course_name"],
                "description": meta["description"],
                "status": meta["status"],
                "total_chapters": meta["total_chapters"],
                "chunk_count": meta["chunk_count"],
                "has_vectors": meta["has_vectors"],
                "vector_model": meta["vector_model"],
                "has_draft_staging": meta["has_draft_staging"],
                "updated_at": meta["updated_at"],
            })
        return items

    def get_domain_info(self, domain_id: str) -> dict | None:
        if not self._loaded:
            self.load()
        meta = self.domains.get(domain_id)
        return dict(meta) if meta else None

    def get_domain_chunks_objects(self, domain_id: str) -> list[Chunk]:
        if not self._loaded:
            self.load()
        d_idx = self._domain_indexes.get(domain_id)
        return list(d_idx.chunks) if d_idx else []

    @staticmethod
    def compute_chunks_hash(chunks: list[Chunk]) -> str:
        h = hashlib.sha256()
        for c in chunks:
            h.update(f"{c.chapter_id}|{c.section_title}|{c.content}\n".encode("utf-8"))
        return h.hexdigest()[:16]

    def _load_domain_vectors(self, course_dir: Path, chunks: list[Chunk]) -> tuple[Optional[np.ndarray], str]:
        vec_path = course_dir / "vectors.npz"
        meta_path = course_dir / "vectors_meta.json"
        if not vec_path.exists() or not meta_path.exists() or not chunks:
            return None, ""
        try:
            with open(meta_path, encoding="utf-8") as f:
                meta = json.load(f)
            expected_hash = self.compute_chunks_hash(chunks)
            if meta.get("chunk_count") != len(chunks) or meta.get("chunks_hash") != expected_hash:
                logger.info("领域 %s 向量缓存已过期（切片变更），待重建后生效", course_dir.name)
                return None, ""
            data = np.load(vec_path)
            arr = data["vectors"].astype(np.float32)
            if arr.ndim != 2 or arr.shape[0] != len(chunks):
                return None, ""
            # 归一化保证点积即余弦相似度
            norms = np.linalg.norm(arr, axis=1, keepdims=True)
            norms = np.where(norms == 0, 1.0, norms)
            arr = arr / norms
            return arr, str(meta.get("model") or "")
        except Exception as e:
            logger.warning("加载向量缓存失败 %s: %s", vec_path, e)
            return None, ""

    def save_domain_vectors(
        self,
        domain_id: str,
        vectors: np.ndarray,
        model: str,
    ) -> None:
        """将领域切片向量持久化至 <domain_dir>/vectors.npz 与 vectors_meta.json。"""
        if not self._loaded:
            self.load()
        meta = self.domains.get(domain_id)
        if not meta:
            raise ValueError(f"未找到领域: {domain_id}")
        d_idx = self._domain_indexes.get(domain_id)
        if not d_idx or not d_idx.chunks:
            raise ValueError(f"领域 {domain_id} 尚未发布或无有效切片")
        arr = np.asarray(vectors, dtype=np.float32)
        if arr.ndim != 2 or arr.shape[0] != len(d_idx.chunks):
            raise ValueError(
                f"向量矩阵形状不匹配: 期望 ({len(d_idx.chunks)}, D), 实际 {arr.shape}"
            )
        norms = np.linalg.norm(arr, axis=1, keepdims=True)
        norms = np.where(norms == 0, 1.0, norms)
        arr = arr / norms

        course_dir = self.base_dir / meta["dir_name"]
        np.savez_compressed(course_dir / "vectors.npz", vectors=arr)
        meta_payload = {
            "domain_id": domain_id,
            "model": model,
            "dim": int(arr.shape[1]),
            "chunk_count": len(d_idx.chunks),
            "chunks_hash": self.compute_chunks_hash(d_idx.chunks),
        }
        (course_dir / "vectors_meta.json").write_text(
            json.dumps(meta_payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        d_idx.vectors = arr
        d_idx.vector_model = model
        meta["has_vectors"] = True
        meta["vector_model"] = model

    def _embedding_configured(self) -> bool:
        return bool(
            (app_config.EMBEDDING_API_KEY or "").strip()
            and (app_config.EMBEDDING_BASE_URL or "").strip()
            and (app_config.EMBEDDING_MODEL or "").strip()
        )

    def _fetch_query_embedding_sync(self, query: str) -> Optional[np.ndarray]:
        if not self._embedding_configured():
            return None
        cache_key = f"{app_config.EMBEDDING_MODEL}::{query.strip()}"
        if cache_key in self._query_vec_cache:
            self._query_vec_cache.move_to_end(cache_key)
            return self._query_vec_cache[cache_key]

        endpoint = _normalize_embeddings_url(app_config.EMBEDDING_BASE_URL)
        try:
            with httpx.Client(timeout=4.0) as client:
                resp = client.post(
                    endpoint,
                    headers={"Authorization": f"Bearer {app_config.EMBEDDING_API_KEY}"},
                    json={"model": app_config.EMBEDDING_MODEL, "input": [query]},
                )
                resp.raise_for_status()
                payload = resp.json()
                emb = payload["data"][0]["embedding"]
                vec = np.asarray(emb, dtype=np.float32)
                norm = float(np.linalg.norm(vec))
                if norm > 0:
                    vec = vec / norm
                self._query_vec_cache[cache_key] = vec
                if len(self._query_vec_cache) > self._query_vec_cache_max:
                    self._query_vec_cache.popitem(last=False)
                return vec
        except Exception as e:
            logger.debug("Embedding 查询向量获取失败，自动降级纯 BM25: %s", e)
            return None

    async def embed_texts(self, texts: list[str], batch_size: int = 16) -> Optional[np.ndarray]:
        """异步调用 OpenAI 兼容 Embedding 接口批量向量化。未配置或失败返回 None。"""
        if not texts or not self._embedding_configured():
            return None
        endpoint = _normalize_embeddings_url(app_config.EMBEDDING_BASE_URL)
        all_vecs: list[list[float]] = []
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                for i in range(0, len(texts), batch_size):
                    batch = [t[:2000] for t in texts[i:i + batch_size]]
                    resp = await client.post(
                        endpoint,
                        headers={"Authorization": f"Bearer {app_config.EMBEDDING_API_KEY}"},
                        json={"model": app_config.EMBEDDING_MODEL, "input": batch},
                    )
                    resp.raise_for_status()
                    data = sorted(resp.json()["data"], key=lambda item: item.get("index", 0))
                    all_vecs.extend(item["embedding"] for item in data)
            return np.asarray(all_vecs, dtype=np.float32)
        except Exception as e:
            logger.warning("批量 Embedding 失败，回退 BM25: %s", e)
            return None

    async def build_domain_embeddings(
        self,
        domain_id: str,
        embed_fn: Optional[Callable[[list[str]], np.ndarray]] = None,
    ) -> dict:
        """构建指定已发布领域的向量缓存。无 Embedding 配置时诚实返回 bm25_fallback。"""
        if not self._loaded:
            self.load()
        d_idx = self._domain_indexes.get(domain_id)
        if not d_idx:
            return {"ok": False, "mode": "error", "reason": f"领域 {domain_id} 未发布或不存在"}
        if not d_idx.chunks:
            return {"ok": False, "mode": "error", "reason": "领域无有效切片"}

        texts = [f"{c.chapter_title} {c.section_title}\n{c.content}" for c in d_idx.chunks]
        if embed_fn is not None:
            vecs = embed_fn(texts)
            model_name = "custom-embed"
        else:
            if not self._embedding_configured():
                return {
                    "ok": True,
                    "mode": "bm25_fallback",
                    "reason": "未配置 EMBEDDING_API_KEY / EMBEDDING_BASE_URL / EMBEDDING_MODEL，继续使用 2-gram BM25 检索",
                    "chunk_count": len(d_idx.chunks),
                }
            vecs = await self.embed_texts(texts)
            model_name = app_config.EMBEDDING_MODEL

        if vecs is None:
            return {
                "ok": False,
                "mode": "bm25_fallback",
                "reason": "Embedding 接口调用失败，已保持纯 2-gram BM25 检索可用",
                "chunk_count": len(d_idx.chunks),
            }

        self.save_domain_vectors(domain_id, vecs, model_name)
        return {
            "ok": True,
            "mode": "hybrid_rrf",
            "model": model_name,
            "chunk_count": len(d_idx.chunks),
            "dim": int(vecs.shape[1]),
        }

    def search(
        self,
        query: str,
        top_k: int = 3,
        domain_id: str | None = None,
        query_vector: Optional[np.ndarray] = None,
        use_embedding: bool = True,
    ) -> list[dict]:
        """多领域隔离 + BM25 / Embedding RRF 混合检索。

        - `domain_id` 指定时：严格仅检索该已发布领域（若为 draft 或不存在返回 []）。
        - `domain_id` 为 None 时：检索所有已发布领域。
        - 若未配置 Embedding 或无有效向量缓存或网络不可达，无感退化为纯 BM25。
        """
        if not self._loaded:
            self.load()

        if top_k <= 0:
            return []

        if domain_id:
            d_idx = self._domain_indexes.get(domain_id)
            if not d_idx or not d_idx.chunks:
                return []
            target_chunks = d_idx.chunks
            bm25_fn = d_idx.bm25_score
            vec_matrix = d_idx.vectors
        else:
            if not self.chunks:
                return []
            target_chunks = self.chunks
            bm25_fn = self._bm25_score
            vec_matrix = self._collect_aligned_vectors(target_chunks)

        # 路 A：BM25 召回
        query_tokens = self._tokenize(query)
        bm25_scores: dict[int, float] = {}
        bm25_ranked: list[int] = []
        if query_tokens:
            scored = []
            for idx, chunk in enumerate(target_chunks):
                sc = bm25_fn(query_tokens, chunk)
                if sc > 0:
                    scored.append((sc, idx))
                    bm25_scores[idx] = sc
            scored.sort(key=lambda x: x[0], reverse=True)
            candidate_cap = max(top_k * 4, 20)
            bm25_ranked = [idx for _, idx in scored[:candidate_cap]]

        # 路 B：Embedding 向量召回（仅在有向量缓存时尝试）
        vec_scores: dict[int, float] = {}
        vec_ranked: list[int] = []
        if use_embedding and vec_matrix is not None:
            qvec = None
            if query_vector is not None:
                qvec = np.asarray(query_vector, dtype=np.float32)
                n = float(np.linalg.norm(qvec))
                if n > 0:
                    qvec = qvec / n
            else:
                qvec = self._fetch_query_embedding_sync(query)

            if qvec is not None and qvec.ndim == 1 and vec_matrix.shape[1] == qvec.shape[0]:
                sims = vec_matrix @ qvec
                order = np.argsort(-sims)
                candidate_cap = max(top_k * 4, 20)
                for idx_np in order[:candidate_cap]:
                    idx = int(idx_np)
                    sim_val = float(sims[idx])
                    if sim_val > 0:
                        vec_scores[idx] = sim_val
                        vec_ranked.append(idx)

        # 如果两路都无结果，直接返回空
        if not bm25_ranked and not vec_ranked:
            return []

        # 启用 RRF 融合（向量路有效时）
        if vec_ranked:
            rrf_k = getattr(app_config, "KB_RRF_K", 60) or 60
            fused = rrf_fuse(bm25_ranked, vec_ranked, k=rrf_k)
            results = []
            for idx, rrf_score, b_rank, v_rank in fused[:top_k]:
                chunk = target_chunks[idx]
                hit_by = []
                if b_rank is not None:
                    hit_by.append("bm25")
                if v_rank is not None:
                    hit_by.append("vector")
                results.append({
                    "domain_id": chunk.domain_id,
                    "chapter_id": chunk.chapter_id,
                    "chapter_title": chunk.chapter_title,
                    "section_title": chunk.section_title,
                    "content": chunk.content,
                    "source": chunk.source,
                    "score": round(rrf_score, 5),
                    "bm25_score": round(bm25_scores.get(idx, 0.0), 3),
                    "vec_score": round(vec_scores.get(idx, 0.0), 4),
                    "bm25_rank": b_rank,
                    "vec_rank": v_rank,
                    "hit_by": hit_by,
                    "retrieval_mode": "hybrid_rrf",
                })
            return results

        # 优雅降级：纯 2-gram BM25
        results = []
        for rank, idx in enumerate(bm25_ranked[:top_k], start=1):
            chunk = target_chunks[idx]
            results.append({
                "domain_id": chunk.domain_id,
                "chapter_id": chunk.chapter_id,
                "chapter_title": chunk.chapter_title,
                "section_title": chunk.section_title,
                "content": chunk.content,
                "source": chunk.source,
                "score": round(bm25_scores[idx], 3),
                "bm25_score": round(bm25_scores[idx], 3),
                "vec_score": 0.0,
                "bm25_rank": rank,
                "vec_rank": None,
                "hit_by": ["bm25"],
                "retrieval_mode": "bm25",
            })
        return results

    def _collect_aligned_vectors(self, target_chunks: list[Chunk]) -> Optional[np.ndarray]:
        """仅当所有已发布领域都拥有同维度向量缓存时，拼接为跨领域向量矩阵。"""
        if not self._domain_indexes:
            return None
        mats = []
        dim = None
        for domain_id in sorted(self._domain_indexes.keys()):
            d_idx = self._domain_indexes[domain_id]
            if not d_idx.chunks:
                continue
            if d_idx.vectors is None:
                return None
            if dim is None:
                dim = d_idx.vectors.shape[1]
            elif d_idx.vectors.shape[1] != dim:
                return None
            mats.append(d_idx.vectors)
        if not mats:
            return None
        concat = np.vstack(mats)
        return concat if concat.shape[0] == len(target_chunks) else None

    def _split_sections(
        self,
        content: str,
        chapter_id: str,
        chapter_title: str,
        source: str,
        domain_id: str,
        course_name: str,
    ) -> list[Chunk]:
        """按 ## 标题分段"""
        chunks = []
        current_title = chapter_title
        current_lines: list[str] = []
        sec_idx = 0

        for line in content.split("\n"):
            if line.startswith("## "):
                if current_lines:
                    text = "\n".join(current_lines).strip()
                    # 跳过仅包含 # 章标题 的空壳引导段，避免污染检索与向量切片对齐
                    if text and not (len(text.splitlines()) == 1 and text.startswith("# ")):
                        sec_idx += 1
                        chunk = Chunk(
                            chapter_id=chapter_id,
                            chapter_title=chapter_title,
                            section_title=current_title,
                            content=text,
                            source=source,
                            domain_id=domain_id,
                            course_name=course_name,
                            chunk_id=f"{domain_id}:{chapter_id}:{sec_idx}",
                        )
                        chunk.tokens = self._tokenize(text)
                        chunks.append(chunk)
                current_title = line.lstrip("# ").strip()
                current_lines = []
            else:
                current_lines.append(line)

        if current_lines:
            text = "\n".join(current_lines).strip()
            if text and not (len(text.splitlines()) == 1 and text.startswith("# ")):
                sec_idx += 1
                chunk = Chunk(
                    chapter_id=chapter_id,
                    chapter_title=chapter_title,
                    section_title=current_title,
                    content=text,
                    source=source,
                    domain_id=domain_id,
                    course_name=course_name,
                    chunk_id=f"{domain_id}:{chapter_id}:{sec_idx}",
                )
                chunk.tokens = self._tokenize(text)
                chunks.append(chunk)

        return chunks

    def _tokenize(self, text: str) -> list[str]:
        """中文分词：按标点/空格分割 + 2-gram 字符级"""
        text = re.sub(r'[#*`\[\](){}|>_~=]', ' ', text)
        text = text.lower()
        tokens = []
        segments = re.split(r'[\s,.;!?，。；！？：:、\n\r]+', text)
        for seg in segments:
            if not seg:
                continue
            if re.match(r'^[a-z][a-z0-9_\-]+$', seg):
                tokens.append(seg)
            else:
                for i in range(len(seg) - 1):
                    tokens.append(seg[i:i + 2])
                if len(seg) <= 4:
                    for ch in seg:
                        tokens.append(ch)
        return tokens

    def _build_global_index(self) -> None:
        self.N = len(self.chunks)
        if self.N == 0:
            return
        total_len = 0
        for chunk in self.chunks:
            total_len += len(chunk.tokens)
            for token in set(chunk.tokens):
                self.df[token] = self.df.get(token, 0) + 1
        self.avgdl = total_len / self.N

    def _bm25_score(self, query_tokens: list[str], chunk: Chunk) -> float:
        if not chunk.tokens or self.avgdl <= 0:
            return 0.0
        dl = len(chunk.tokens)
        score = 0.0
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
