"""管理端自助知识库构建与质检发布 API（/api/admin/kb）"""
from __future__ import annotations

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_admin
from app.db import get_db
from app.models.exam import ExamQuestion
from app.models.user import User
from app.services.audit import log_admin_action
from app.services.kb_ingestion import kb_ingestion
from app.services.knowledge_base import kb

router = APIRouter()


class DomainCreateRequest(BaseModel):
    domain_id: str = Field(..., min_length=2, max_length=49)
    course_name: str = Field(..., min_length=1, max_length=100)
    description: str = ""


class ChunkUpdateRequest(BaseModel):
    chapter_title: Optional[str] = None
    section_title: Optional[str] = None
    content: Optional[str] = None


class ExtractMetaRequest(BaseModel):
    generate_quiz: bool = False
    quiz_count: int = Field(6, ge=5, le=10)
    save_quiz_to_bank: bool = False


class PublishRequest(BaseModel):
    allow_bad: bool = False


class SearchTestRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=500)
    domain_id: Optional[str] = None
    top_k: int = Field(3, ge=1, le=10)


@router.get("/domains")
async def list_domains(
    _admin: User = Depends(get_current_admin),
):
    return {"items": kb_ingestion.list_domains_admin()}


@router.post("/domains")
async def create_domain(
    req: DomainCreateRequest,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    try:
        info = kb_ingestion.create_domain(req.domain_id, req.course_name, req.description)
        await log_admin_action(db, _admin, "kb.domain.create", "kb_domain", info["domain_id"], f"创建草稿领域: {info['course_name']}")
        return {"ok": True, "domain": info}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/domains/{domain_id}/upload")
async def upload_document(
    domain_id: str,
    file: UploadFile = File(...),
    chapter_title: Optional[str] = Form(None),
    replace_existing: bool = Form(False),
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    raw_bytes = await file.read()
    # 限制单文件 20MB，防止恶意大文件耗尽内存
    if len(raw_bytes) > 20 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="单文件大小不能超过 20MB")
    try:
        result = kb_ingestion.ingest_upload(
            domain_id=domain_id,
            filename=file.filename or "upload.md",
            raw_bytes=raw_bytes,
            chapter_title=chapter_title,
            replace_existing=replace_existing,
        )
        await log_admin_action(db, _admin, "kb.upload", "kb_domain", domain_id, f"上传解析 {file.filename}（{result['added_chunks']} 条切片）")
        return {"ok": True, **result}
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/domains/{domain_id}/chunks")
async def get_domain_chunks(
    domain_id: str,
    _admin: User = Depends(get_current_admin),
):
    try:
        return kb_ingestion.get_chunks(domain_id)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/domains/{domain_id}/chunks/{chunk_id}")
async def update_chunk(
    domain_id: str,
    chunk_id: str,
    req: ChunkUpdateRequest,
    _admin: User = Depends(get_current_admin),
):
    try:
        result = kb_ingestion.update_chunk(
            domain_id=domain_id,
            chunk_id=chunk_id,
            chapter_title=req.chapter_title,
            section_title=req.section_title,
            content=req.content,
        )
        return {"ok": True, **result}
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/domains/{domain_id}/chunks/{chunk_id}")
async def delete_chunk(
    domain_id: str,
    chunk_id: str,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    try:
        result = kb_ingestion.delete_chunk(domain_id, chunk_id)
        await log_admin_action(db, _admin, "kb.chunk.delete", "kb_chunk", chunk_id, f"领域 {domain_id} 剔除切片 {chunk_id}")
        return {"ok": True, **result}
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/domains/{domain_id}/extract-meta")
async def extract_meta(
    domain_id: str,
    req: ExtractMetaRequest,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    try:
        result = await kb_ingestion.extract_core_points_and_quiz(
            domain_id=domain_id,
            generate_quiz=req.generate_quiz,
            quiz_count=req.quiz_count,
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    saved_count = 0
    if req.save_quiz_to_bank and result.get("quiz_drafts"):
        info = kb.get_domain_info(domain_id) or {}
        course_name = info.get("course_name", domain_id)
        course_id = domain_id.replace("_", "-")
        for q in result["quiz_drafts"]:
            if not isinstance(q, dict) or not q.get("question") or not q.get("options"):
                continue
            qid = f"{course_id[:12]}-{uuid.uuid4().hex[:8]}"
            ans = q.get("answer", 0)
            if isinstance(ans, str) and ans.strip().upper() in ("A", "B", "C", "D"):
                ans = ["A", "B", "C", "D"].index(ans.strip().upper())
            db.add(ExamQuestion(
                id=qid,
                course_id=course_id,
                course_name=course_name,
                dimension=str(q.get("dimension") or course_name)[:50],
                type="choice",
                difficulty=q.get("difficulty") if q.get("difficulty") in ("easy", "medium", "hard") else "medium",
                question=str(q["question"]),
                options=list(q["options"])[:4],
                answer=ans,
            ))
            saved_count += 1
        await db.commit()

    return {"ok": True, **result, "saved_quiz_count": saved_count}


@router.post("/domains/{domain_id}/publish")
async def publish_domain(
    domain_id: str,
    req: PublishRequest = PublishRequest(),
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    try:
        result = await kb_ingestion.publish_domain(domain_id, allow_bad=req.allow_bad)
        await log_admin_action(db, _admin, "kb.domain.publish", "kb_domain", domain_id, f"发布领域 {domain_id} 上线（{result['total_chapters']} 章）")
        return {"ok": True, **result}
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/domains/{domain_id}/unpublish")
async def unpublish_domain(
    domain_id: str,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    try:
        result = kb_ingestion.unpublish_domain(domain_id)
        await log_admin_action(db, _admin, "kb.domain.unpublish", "kb_domain", domain_id, f"下线领域 {domain_id} 回退为草稿")
        return {"ok": True, **result}
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/domains/{domain_id}/reindex")
async def reindex_domain(
    domain_id: str,
    _admin: User = Depends(get_current_admin),
):
    kb.reload()
    result = await kb.build_domain_embeddings(domain_id)
    if not result.get("ok") and result.get("mode") == "error":
        raise HTTPException(status_code=404, detail=result.get("reason", "重建失败"))
    return {"domain_id": domain_id, **result}


@router.post("/search-test")
async def search_test(
    req: SearchTestRequest,
    _admin: User = Depends(get_current_admin),
):
    hits = kb.search(req.query, top_k=req.top_k, domain_id=req.domain_id or None)
    return {
        "query": req.query,
        "domain_id": req.domain_id,
        "retrieval_mode": hits[0]["retrieval_mode"] if hits else "bm25",
        "hits": hits,
    }
