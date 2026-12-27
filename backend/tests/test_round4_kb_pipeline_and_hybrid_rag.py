"""Round 4 回归测试：自助知识库构建质检流水线 + 多领域隔离 + BM25/Embedding RRF 混合检索"""
from __future__ import annotations

import io
from pathlib import Path
from unittest.mock import patch

import fitz  # pymupdf
import numpy as np
import pytest
from docx import Document

from app import config as app_config
from app.services.kb_ingestion import (
    KBIngestionService,
    assess_chunk_quality,
    parse_and_chunk_document,
)
from app.services.knowledge_base import KnowledgeBase, rrf_fuse


def _make_docx_bytes() -> bytes:
    doc = Document()
    doc.add_heading("第一章 传感器基础", level=1)
    doc.add_heading("1.1 加速度计选型", level=2)
    doc.add_paragraph("压电式加速度传感器常用于工业旋转机械的高频振动采集，具备宽频响与良好线性度。" * 10)
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "参数"
    table.cell(0, 1).text = "推荐值"
    table.cell(1, 0).text = "采样率"
    table.cell(1, 1).text = "10.24kHz"
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _make_text_pdf_bytes(text: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((50, 72), text, fontsize=11)
    data = doc.tobytes()
    doc.close()
    return data


def _make_blank_pdf_bytes() -> bytes:
    doc = fitz.open()
    doc.new_page()
    data = doc.tobytes()
    doc.close()
    return data


def test_quality_diagnostics_good_warn_bad():
    """验证确定性切片质检：正常 good、偏短/缺标题 warn、过短残片与高乱码率 bad。"""
    good_text = "工业物联网边缘网关负责南向协议转换与北向数据上报。" * 20
    g = assess_chunk_quality("第一章", "1.1 网关", good_text)
    assert g["quality_status"] == "good"
    assert g["quality_score"] == 100

    short_warn = "这是一段稍微偏短但尚可读懂的学习小节正文内容。" * 5  # ~120 字
    w = assess_chunk_quality("第一章", "1.2 简介", short_warn)
    assert w["quality_status"] == "warn"
    assert any("偏短" in iss for iss in w["issues"])

    tiny_bad = "目录页"
    b1 = assess_chunk_quality("第一章", "封面", tiny_bad)
    assert b1["quality_status"] == "bad"

    garbled_bad = "正常文字" + "\ufffd" * 30 + "继续" * 20
    b2 = assess_chunk_quality("第一章", "1.3 乱码", garbled_bad)
    assert b2["quality_status"] == "bad"
    assert any("乱码" in iss for iss in b2["issues"])


def test_parse_markdown_docx_pdf_and_reject_scanned_pdf():
    """验证 MD / DOCX / 原生文本 PDF 切片解析，以及纯图片扫描件（无文本层）立即报错拦截。"""
    md_text = (
        "# 第一章 工业安全\n\n"
        "## 1.1 只读权限\n\n"
        + ("边缘采集网关必须遵循最小权限原则，仅开启 PLC 只读寄存器权限。" * 15)
        + "\n\n## 1.2 碎屑\n\n太短"
    ).encode("utf-8")
    md_chunks = parse_and_chunk_document("safety.md", md_text, "safety_demo", "工业安全")
    assert len(md_chunks) == 2
    assert md_chunks[0]["quality_status"] == "good"
    assert md_chunks[1]["quality_status"] == "bad"

    docx_chunks = parse_and_chunk_document("sensor.docx", _make_docx_bytes(), "sensor_demo", "传感器")
    assert len(docx_chunks) >= 1
    assert any("采样率" in c["content"] for c in docx_chunks)

    pdf_text = (
        "Chapter 1 Signal Processing\n"
        "1.1 Nyquist Sampling Theorem\n"
        + ("For alias-free sampling of a vibration signal, sampling frequency fs must exceed 2 * fmax. " * 6)
    )
    pdf_chunks = parse_and_chunk_document("signal.pdf", _make_text_pdf_bytes(pdf_text), "sig_demo", "信号处理")
    assert len(pdf_chunks) >= 1
    assert any("Nyquist" in c["section_title"] for c in pdf_chunks)
    assert any("sampling frequency" in c["content"] for c in pdf_chunks)

    with pytest.raises(ValueError, match="扫描件|有效文本层"):
        parse_and_chunk_document("scan.pdf", _make_blank_pdf_bytes(), "scan_demo", "扫描件")


@pytest.mark.asyncio
async def test_draft_publish_unpublish_isolation(tmp_path: Path):
    """验证 Draft -> 质检编辑 -> Published -> Unpublish 全状态机隔离。"""
    local_kb = KnowledgeBase(base_dir=tmp_path)
    svc = KBIngestionService(kb_instance=local_kb)

    svc.create_domain("smart_grid", "智能电网实训", "继电保护与调度")
    md_content = (
        "# 第一章 继电保护\n\n"
        "## 1.1 差动保护原理\n\n"
        + ("纵联差动保护通过比较被保护设备两侧电流相量差实现快速跳闸隔离故障。" * 15)
        + "\n\n## 1.2 残片\n\n坏切片"
    ).encode("utf-8")
    up = svc.ingest_upload("smart_grid", "grid.md", md_content)
    assert up["added_chunks"] == 2
    assert up["quality_summary"]["bad"] == 1

    # Draft 态：学生端检索必须为空，list_domains(include_draft=False) 不含该领域
    assert local_kb.search("差动保护", top_k=3) == []
    assert local_kb.search("差动保护", top_k=3, domain_id="smart_grid") == []
    assert all(d["domain_id"] != "smart_grid" for d in local_kb.list_domains(include_draft=False))

    # 在线剔除 bad 切片并编辑 good 切片
    bad_chunk = next(c for c in up["chunks"] if c["quality_status"] == "bad")
    svc.delete_chunk("smart_grid", bad_chunk["chunk_id"])

    # 发布上线（无 Embedding 配置时自动降级 bm25_fallback）
    with patch.object(app_config, "EMBEDDING_API_KEY", ""):
        pub = await svc.publish_domain("smart_grid")
    assert pub["status"] == "published"
    assert pub["embedding"]["mode"] == "bm25_fallback"

    # 发布后立即可检索
    hits = local_kb.search("差动保护原理", top_k=3, domain_id="smart_grid")
    assert len(hits) >= 1
    assert hits[0]["domain_id"] == "smart_grid"
    assert hits[0]["retrieval_mode"] == "bm25"

    # 下线回退后立即不可检索
    svc.unpublish_domain("smart_grid")
    assert local_kb.search("差动保护原理", top_k=3, domain_id="smart_grid") == []


def test_builtin_domains_activated_and_strictly_isolated():
    """验证 ai_intro(8章)+ai_engineering(3章)=11章 及 industrial_iot(3章) 已发布且严格跨领域隔离。"""
    real_kb = KnowledgeBase()
    real_kb.load()

    published_ids = {d["domain_id"]: d for d in real_kb.list_domains(include_draft=False)}
    assert "ai_intro" in published_ids
    assert "ai_engineering" in published_ids
    assert "industrial_iot" in published_ids
    assert "_disabled" not in published_ids

    assert published_ids["ai_intro"]["total_chapters"] == 8
    assert published_ids["ai_engineering"]["total_chapters"] == 3
    assert published_ids["industrial_iot"]["total_chapters"] == 3
    assert published_ids["ai_intro"]["total_chapters"] + published_ids["ai_engineering"]["total_chapters"] == 11

    # 严格跨领域隔离：查 industrial_iot 绝不混入 ai_intro/ai_engineering
    iot_hits = real_kb.search("Modbus OPC UA 包络解调 峭度", top_k=3, domain_id="industrial_iot")
    assert len(iot_hits) >= 1
    assert all(h["domain_id"] == "industrial_iot" for h in iot_hits)

    # 查 ai_engineering 不混入 industrial_iot
    eng_hits = real_kb.search("RAG PersistentClient LoRA 微调", top_k=3, domain_id="ai_engineering")
    assert len(eng_hits) >= 1
    assert all(h["domain_id"] == "ai_engineering" for h in eng_hits)

    # 交叉无关联词检索：在 industrial_iot 查纯 AI 术语 LoRA / QLoRA 不会混出 ai_engineering
    cross_hits = real_kb.search("QLoRA ChromaDB LangChain", top_k=3, domain_id="industrial_iot")
    assert all(h["domain_id"] == "industrial_iot" for h in cross_hits)


@pytest.mark.asyncio
async def test_rrf_formula_and_hybrid_search_ranking(tmp_path: Path):
    """验证 RRF 倒数秩融合数学排序精确性及双路召回 hit_by 标记。"""
    # 文档 2 在两路都排第 2；文档 0 只在 BM25 排第 1；文档 1 只在向量排第 1
    fused = rrf_fuse([0, 2], [1, 2], k=60)
    top_idx, top_score, b_rank, v_rank = fused[0]
    assert top_idx == 2
    assert b_rank == 2 and v_rank == 2
    assert abs(top_score - (1 / 62 + 1 / 62)) < 1e-12

    # 端到端构造双切片领域并写入正交/对齐向量
    local_kb = KnowledgeBase(base_dir=tmp_path)
    svc = KBIngestionService(kb_instance=local_kb)
    svc.create_domain("rrf_lab", "RRF测试域", "")
    md = (
        "# 第一章 混合检索\n\n"
        "## 1.1 精确术语匹配\n\n"
        "这里专门讨论 BM25 倒排索引与词频统计。\n\n"
        "## 1.2 语义向量表示\n\n"
        "这里讨论高维语义空间里的余弦相似度计算。"
    ).encode("utf-8")
    svc.ingest_upload("rrf_lab", "rrf.md", md)
    with patch.object(app_config, "EMBEDDING_API_KEY", ""):
        await svc.publish_domain("rrf_lab", allow_bad=True)

    # 切片 0 = 精确术语，切片 1 = 语义向量；构造 query_vector 强指向切片 1
    local_kb.save_domain_vectors(
        "rrf_lab",
        vectors=np.array([[0.1, 0.99], [0.99, 0.1]], dtype=np.float32),
        model="mock-embed",
    )
    hits = local_kb.search(
        "BM25 倒排索引 语义向量",
        top_k=2,
        domain_id="rrf_lab",
        query_vector=np.array([1.0, 0.0], dtype=np.float32),
    )
    assert len(hits) == 2
    assert hits[0]["retrieval_mode"] == "hybrid_rrf"
    assert any("vector" in h["hit_by"] for h in hits)
    assert any("bm25" in h["hit_by"] for h in hits)
    assert hits[0]["vec_rank"] == 1 or hits[1]["vec_rank"] == 1


def test_embedding_failure_gracefully_degrades_to_bm25():
    """验证未配置 Embedding 或网络失败时，零报错自动退化为纯 2-gram BM25 检索。"""
    real_kb = KnowledgeBase()
    real_kb.load()
    with patch.object(app_config, "EMBEDDING_API_KEY", ""):
        hits = real_kb.search("机器学习 监督学习", top_k=3, domain_id="ai_intro")
    assert len(hits) >= 1
    assert hits[0]["retrieval_mode"] == "bm25"
    assert hits[0]["hit_by"] == ["bm25"]


def test_student_domains_endpoint_and_admin_kb_auth(tmp_path: Path):
    """验证 /api/learning/domains 仅返回已发布领域，且 /api/admin/kb 拒绝非管理员访问。"""
    from types import SimpleNamespace
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.api.admin_kb import router as admin_kb_router
    from app.api.learning import router as learning_router
    from app.core.security import get_current_admin, get_current_user

    app = FastAPI()
    app.include_router(learning_router, prefix="/api/learning")
    app.include_router(admin_kb_router, prefix="/api/admin/kb")

    client = TestClient(app)
    r_pub = client.get("/api/learning/domains")
    assert r_pub.status_code == 200
    ids = {item["domain_id"] for item in r_pub.json()["items"]}
    assert {"ai_intro", "ai_engineering", "industrial_iot"}.issubset(ids)

    # 非管理员访问 /api/admin/kb 应被拒绝（未认证 401/403）
    r_unauth = client.get("/api/admin/kb/domains")
    assert r_unauth.status_code in (401, 403)

    # 管理员隔离沙箱测试 search-test
    app.dependency_overrides[get_current_admin] = lambda: SimpleNamespace(id=1, username="admin", is_admin=True)
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=1, username="admin", is_admin=True)
    r_search = client.post(
        "/api/admin/kb/search-test",
        json={"query": "Modbus TCP OPC UA", "domain_id": "industrial_iot", "top_k": 3},
    )
    assert r_search.status_code == 200
    data = r_search.json()
    assert len(data["hits"]) >= 1
    assert all(h["domain_id"] == "industrial_iot" for h in data["hits"])
