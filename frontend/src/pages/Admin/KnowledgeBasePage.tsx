import { useState, useEffect, useRef } from 'react'
import {
  Database, Plus, Upload, CheckCircle2, AlertTriangle, XCircle,
  Trash2, Edit2, RefreshCw, Sparkles, Search, Globe, EyeOff, Loader2,
} from 'lucide-react'
import { adminAPI } from '../../services/api'
import AdminModal from '../../components/Admin/AdminModal'

interface QualitySummary {
  total: number
  good: number
  warn: number
  bad: number
  avg_score: number
}

interface DomainItem {
  domain_id: string
  course_name: string
  description: string
  status: 'published' | 'draft' | string
  total_chapters: number
  chunk_count: number
  draft_chunk_count?: number
  has_vectors: boolean
  vector_model?: string
  has_draft_staging?: boolean
  updated_at?: string
  quality_summary?: QualitySummary
}

interface ChunkItem {
  chunk_id: string
  chapter_id: string
  chapter_title: string
  section_title: string
  content: string
  source_file?: string
  source?: string
  core_points?: string[]
  char_count: number
  garbled_ratio: number
  has_title: boolean
  quality_score: number
  quality_status: 'good' | 'warn' | 'bad'
  issues: string[]
}

const QUALITY_STYLE: Record<string, { label: string; bg: string; fg: string; Icon: any }> = {
  good: { label: '优质', bg: 'var(--color-tint-mint)', fg: 'var(--color-success)', Icon: CheckCircle2 },
  warn: { label: '告警', bg: 'var(--color-tint-peach)', fg: 'var(--color-warning-text)', Icon: AlertTriangle },
  bad: { label: '异常', bg: 'rgba(220,38,38,0.12)', fg: 'var(--color-danger)', Icon: XCircle },
}

export default function KnowledgeBasePage() {
  const [domains, setDomains] = useState<DomainItem[]>([])
  const [selectedId, setSelectedId] = useState<string>('')
  const [chunks, setChunks] = useState<ChunkItem[]>([])
  const [summary, setSummary] = useState<QualitySummary | null>(null)
  const [isStaging, setIsStaging] = useState(false)
  const [loading, setLoading] = useState(true)
  const [chunksLoading, setChunksLoading] = useState(false)
  const [busyAction, setBusyAction] = useState('')
  const [banner, setBanner] = useState<{ type: 'ok' | 'err' | 'warn'; text: string } | null>(null)

  // 创建领域
  const [createOpen, setCreateOpen] = useState(false)
  const [newDomain, setNewDomain] = useState({ domain_id: '', course_name: '', description: '' })

  // 上传文档
  const fileRef = useRef<HTMLInputElement>(null)
  const [uploadChapter, setUploadChapter] = useState('')

  // 编辑切片
  const [editChunk, setEditChunk] = useState<ChunkItem | null>(null)
  const [chunkForm, setChunkForm] = useState({ chapter_title: '', section_title: '', content: '' })

  // 考点抽取结果
  const [extractResult, setExtractResult] = useState<{ mode: string; chapters: any[]; quiz_drafts: any[]; saved_quiz_count?: number } | null>(null)

  // 检索调试台
  const [searchQuery, setSearchQuery] = useState('')
  const [searchHits, setSearchHits] = useState<any[]>([])
  const [searchMode, setSearchMode] = useState('')
  const [searchLoading, setSearchLoading] = useState(false)

  const showBanner = (type: 'ok' | 'err' | 'warn', text: string) => {
    setBanner({ type, text })
  }

  const loadDomains = async (keepSelected?: string) => {
    setLoading(true)
    try {
      const res = await adminAPI.getKBDomains()
      const list: DomainItem[] = res.data?.items || []
      setDomains(list)
      const target = keepSelected || selectedId || list[0]?.domain_id || ''
      if (target && list.some((d) => d.domain_id === target)) {
        setSelectedId(target)
      } else if (list.length > 0) {
        setSelectedId(list[0].domain_id)
      }
    } catch (e: any) {
      showBanner('err', e?.response?.data?.detail || '加载知识库列表失败')
    } finally {
      setLoading(false)
    }
  }

  const loadChunks = async (domainId: string) => {
    if (!domainId) {
      setChunks([])
      setSummary(null)
      return
    }
    setChunksLoading(true)
    try {
      const res = await adminAPI.getKBChunks(domainId)
      setChunks(res.data?.chunks || [])
      setSummary(res.data?.quality_summary || null)
      setIsStaging(Boolean(res.data?.is_staging))
    } catch (e: any) {
      showBanner('err', e?.response?.data?.detail || '加载切片失败')
    } finally {
      setChunksLoading(false)
    }
  }

  useEffect(() => {
    loadDomains()
  }, [])

  useEffect(() => {
    if (selectedId) {
      setExtractResult(null)
      loadChunks(selectedId)
    }
  }, [selectedId])

  const selectedDomain = domains.find((d) => d.domain_id === selectedId) || null

  const handleCreateDomain = async () => {
    if (!newDomain.domain_id.trim() || !newDomain.course_name.trim()) return
    setBusyAction('create')
    try {
      const res = await adminAPI.createKBDomain(newDomain)
      const createdId = res.data?.domain?.domain_id || newDomain.domain_id.trim().toLowerCase()
      setCreateOpen(false)
      setNewDomain({ domain_id: '', course_name: '', description: '' })
      showBanner('ok', `已创建草稿领域「${createdId}」，请上传讲义文档进入质检流水线`)
      await loadDomains(createdId)
    } catch (e: any) {
      showBanner('err', e?.response?.data?.detail || '创建领域失败')
    } finally {
      setBusyAction('')
    }
  }

  const handleUploadFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file || !selectedId) return
    setBusyAction('upload')
    try {
      const res = await adminAPI.uploadKBDocument(selectedId, file, {
        chapter_title: uploadChapter.trim() || undefined,
      })
      const qs = res.data?.quality_summary
      showBanner(
        qs?.bad > 0 ? 'warn' : 'ok',
        `已解析「${file.name}」生成 ${res.data?.added_chunks || 0} 条草稿切片（优质 ${qs?.good || 0} / 告警 ${qs?.warn || 0} / 异常 ${qs?.bad || 0}），请预览确认后发布`
      )
      setUploadChapter('')
      await loadDomains(selectedId)
      await loadChunks(selectedId)
    } catch (err: any) {
      showBanner('err', err?.response?.data?.detail || '文档解析失败，请确认格式为 MD/TXT/DOCX/原生文本 PDF')
    } finally {
      setBusyAction('')
    }
  }

  const handleSaveChunk = async () => {
    if (!editChunk || !selectedId) return
    setBusyAction('edit')
    try {
      await adminAPI.updateKBChunk(selectedId, editChunk.chunk_id, chunkForm)
      setEditChunk(null)
      showBanner('ok', '切片已更新并重新完成质量评分')
      await loadChunks(selectedId)
      await loadDomains(selectedId)
    } catch (e: any) {
      showBanner('err', e?.response?.data?.detail || '更新切片失败')
    } finally {
      setBusyAction('')
    }
  }

  const handleDeleteChunk = async (chunkId: string) => {
    if (!selectedId || !confirm('确定剔除此切片？')) return
    try {
      await adminAPI.deleteKBChunk(selectedId, chunkId)
      showBanner('ok', '已剔除问题切片')
      await loadChunks(selectedId)
      await loadDomains(selectedId)
    } catch (e: any) {
      showBanner('err', e?.response?.data?.detail || '删除切片失败')
    }
  }

  const handleExtractMeta = async (saveQuiz: boolean) => {
    if (!selectedId) return
    setBusyAction('extract')
    try {
      const res = await adminAPI.extractKBMeta(selectedId, {
        generate_quiz: true,
        quiz_count: 6,
        save_quiz_to_bank: saveQuiz,
      })
      setExtractResult(res.data)
      showBanner(
        'ok',
        saveQuiz
          ? `已完成考点抽取并将 ${res.data?.saved_quiz_count || 0} 道草稿题存入题库`
          : `已完成考点抽取（模式：${res.data?.mode === 'llm_fast' ? '轻量模型' : '规则回退'}）`
      )
      await loadChunks(selectedId)
    } catch (e: any) {
      showBanner('err', e?.response?.data?.detail || '考点抽取失败')
    } finally {
      setBusyAction('')
    }
  }

  const handlePublish = async () => {
    if (!selectedId) return
    setBusyAction('publish')
    try {
      const res = await adminAPI.publishKBDomain(selectedId, false)
      const embMode = res.data?.embedding?.mode === 'hybrid_rrf' ? 'BM25 + 向量 RRF 混合检索' : 'BM25 检索（未配置向量服务时自动降级）'
      showBanner('ok', `领域「${selectedId}」已正式发布上线（共 ${res.data?.total_chapters || 0} 章，当前索引：${embMode}）`)
      await loadDomains(selectedId)
      await loadChunks(selectedId)
    } catch (e: any) {
      showBanner('err', e?.response?.data?.detail || '发布失败')
    } finally {
      setBusyAction('')
    }
  }

  const handleUnpublish = async () => {
    if (!selectedId || !confirm('下线后学生端检索将立即屏蔽该领域，是否继续？')) return
    setBusyAction('unpublish')
    try {
      await adminAPI.unpublishKBDomain(selectedId)
      showBanner('warn', `领域「${selectedId}」已下线回退为草稿状态`)
      await loadDomains(selectedId)
      await loadChunks(selectedId)
    } catch (e: any) {
      showBanner('err', e?.response?.data?.detail || '下线失败')
    } finally {
      setBusyAction('')
    }
  }

  const handleReindex = async () => {
    if (!selectedId) return
    setBusyAction('reindex')
    try {
      const res = await adminAPI.reindexKBDomain(selectedId)
      showBanner(
        res.data?.mode === 'hybrid_rrf' ? 'ok' : 'warn',
        res.data?.mode === 'hybrid_rrf'
          ? `混合索引重建完成：${res.data.chunk_count} 条切片，维度 ${res.data.dim}`
          : res.data?.reason || '已重载 BM25 索引'
      )
      await loadDomains(selectedId)
    } catch (e: any) {
      showBanner('err', e?.response?.data?.detail || '重建索引失败')
    } finally {
      setBusyAction('')
    }
  }

  const handleSearchTest = async () => {
    if (!searchQuery.trim()) return
    setSearchLoading(true)
    try {
      const res = await adminAPI.searchTestKB({
        query: searchQuery.trim(),
        domain_id: selectedId || undefined,
        top_k: 4,
      })
      setSearchHits(res.data?.hits || [])
      setSearchMode(res.data?.retrieval_mode || 'bm25')
    } catch (e: any) {
      showBanner('err', e?.response?.data?.detail || '检索调试失败')
    } finally {
      setSearchLoading(false)
    }
  }

  if (loading) {
    return <div className="flex items-center justify-center h-64" style={{ color: 'var(--color-text-muted)' }}>加载知识库工作台...</div>
  }

  return (
    <div className="animate-fade-in space-y-5">
      {/* 标题栏 */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold flex items-center gap-2" style={{ color: 'var(--color-text)' }}>
            <Database size={22} style={{ color: 'var(--color-primary)' }} />
            知识库自助构建与质检工作台
          </h1>
          <p className="text-sm mt-1" style={{ color: 'var(--color-text-secondary)' }}>
            受控流水线：上传 MD / TXT / DOCX / 原生文本 PDF → 草稿切片质检预览 → 一键发布上线 → BM25 / Embedding RRF 混合检索
          </p>
        </div>
        <button
          onClick={() => setCreateOpen(true)}
          className="btn-primary flex items-center gap-1.5 px-4 py-2 rounded-lg text-sm font-medium"
        >
          <Plus size={16} /> 新建领域知识库
        </button>
      </div>

      {/* 提示条 */}
      {banner && (
        <div
          className="flex items-center justify-between px-4 py-3 rounded-xl text-sm border"
          style={{
            background: banner.type === 'ok' ? 'var(--color-tint-mint)' : banner.type === 'warn' ? 'var(--color-tint-peach)' : 'rgba(220,38,38,0.1)',
            color: banner.type === 'ok' ? 'var(--color-success)' : banner.type === 'warn' ? 'var(--color-warning-text)' : 'var(--color-danger)',
            borderColor: 'var(--color-border)',
          }}
        >
          <span>{banner.text}</span>
          <button onClick={() => setBanner(null)} className="text-xs underline ml-4 shrink-0">关闭</button>
        </div>
      )}

      {/* 主体两栏 */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* 左栏：领域列表 */}
        <div className="lg:col-span-4 space-y-3">
          {domains.map((d) => {
            const active = d.domain_id === selectedId
            const qs = d.quality_summary
            return (
              <button
                key={d.domain_id}
                onClick={() => setSelectedId(d.domain_id)}
                className="w-full text-left rounded-xl p-4 border transition-all"
                style={{
                  background: 'var(--color-bg-secondary)',
                  borderColor: active ? 'var(--color-primary)' : 'var(--color-border)',
                  boxShadow: active ? '0 0 0 1px var(--color-primary)' : 'none',
                }}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-sm truncate" style={{ color: 'var(--color-text)' }}>
                    {d.course_name}
                  </span>
                  <span
                    className="text-[11px] px-2 py-0.5 rounded-full font-medium shrink-0"
                    style={{
                      background: d.status === 'published' ? 'var(--color-tint-mint)' : 'var(--color-tint-peach)',
                      color: d.status === 'published' ? 'var(--color-success)' : 'var(--color-warning-text)',
                    }}
                  >
                    {d.status === 'published' ? '已发布' : '草稿'}
                  </span>
                </div>
                <p className="text-xs mt-1 font-mono" style={{ color: 'var(--color-text-muted)' }}>
                  {d.domain_id} · {d.total_chapters} 章 · {d.has_draft_staging ? `${d.draft_chunk_count} 草稿切片` : `${d.chunk_count} 切片`}
                </p>
                <div className="flex flex-wrap items-center gap-2 mt-2.5 text-[11px]">
                  <span
                    className="px-2 py-0.5 rounded-md"
                    style={{ background: 'var(--color-tint-lavender)', color: 'var(--color-primary)' }}
                  >
                    {d.has_vectors ? 'BM25 + RRF 向量' : '纯 2-gram BM25'}
                  </span>
                  {qs && qs.total > 0 && (
                    <span style={{ color: 'var(--color-text-secondary)' }}>
                      均分 {qs.avg_score}（好 {qs.good} / 警 {qs.warn} / 坏 {qs.bad}）
                    </span>
                  )}
                </div>
              </button>
            )
          })}
          {domains.length === 0 && (
            <div className="rounded-xl p-6 text-center text-sm border" style={{ background: 'var(--color-bg-secondary)', borderColor: 'var(--color-border)', color: 'var(--color-text-muted)' }}>
              暂无领域知识库
            </div>
          )}
        </div>

        {/* 右栏：操作与质检预览 */}
        <div className="lg:col-span-8 space-y-4">
          {selectedDomain ? (
            <>
              {/* 操作工具条 */}
              <div className="rounded-xl p-4 border space-y-3" style={{ background: 'var(--color-bg-secondary)', borderColor: 'var(--color-border)' }}>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <h2 className="text-base font-semibold" style={{ color: 'var(--color-text)' }}>
                        {selectedDomain.course_name}
                      </h2>
                      {isStaging && (
                        <span className="text-[11px] px-2 py-0.5 rounded-full" style={{ background: 'var(--color-tint-peach)', color: 'var(--color-warning-text)' }}>
                          有未发布草稿改动
                        </span>
                      )}
                    </div>
                    <p className="text-xs mt-1" style={{ color: 'var(--color-text-secondary)' }}>
                      {selectedDomain.description || '暂无简介'}
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    {selectedDomain.status === 'published' && (
                      <button
                        onClick={handleUnpublish}
                        disabled={!!busyAction}
                        className="flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-medium border"
                        style={{ borderColor: 'var(--color-border)', color: 'var(--color-text-secondary)' }}
                      >
                        <EyeOff size={13} /> 下线回退
                      </button>
                    )}
                    <button
                      onClick={handleReindex}
                      disabled={!!busyAction}
                      className="flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-medium border"
                      style={{ borderColor: 'var(--color-border)', color: 'var(--color-primary)' }}
                    >
                      <RefreshCw size={13} className={busyAction === 'reindex' ? 'animate-spin' : ''} /> 重建混合索引
                    </button>
                    <button
                      onClick={handlePublish}
                      disabled={!!busyAction}
                      className="btn-primary flex items-center gap-1 px-3.5 py-1.5 rounded-lg text-xs font-medium"
                    >
                      {busyAction === 'publish' ? <Loader2 size={13} className="animate-spin" /> : <Globe size={13} />}
                      发布上线
                    </button>
                  </div>
                </div>

                {/* 上传与智能抽取栏 */}
                <div className="flex flex-wrap items-center gap-2 pt-2 border-t" style={{ borderColor: 'var(--color-border)' }}>
                  <input
                    value={uploadChapter}
                    onChange={(e) => setUploadChapter(e.target.value)}
                    placeholder="可选：指定章节名"
                    className="input text-xs py-1.5 px-2.5 w-44"
                    style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }}
                  />
                  <input
                    ref={fileRef}
                    type="file"
                    accept=".md,.markdown,.txt,.docx,.pdf"
                    onChange={handleUploadFile}
                    className="hidden"
                  />
                  <button
                    onClick={() => fileRef.current?.click()}
                    disabled={!!busyAction}
                    className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium"
                    style={{ background: 'var(--color-tint-lavender)', color: 'var(--color-primary)' }}
                  >
                    {busyAction === 'upload' ? <Loader2 size={13} className="animate-spin" /> : <Upload size={13} />}
                    上传 MD/TXT/DOCX/PDF
                  </button>
                  <button
                    onClick={() => handleExtractMeta(false)}
                    disabled={!!busyAction || chunks.length === 0}
                    className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border disabled:opacity-40"
                    style={{ borderColor: 'var(--color-border)', color: 'var(--color-text)' }}
                  >
                    <Sparkles size={13} /> 抽取考点
                  </button>
                  <button
                    onClick={() => handleExtractMeta(true)}
                    disabled={!!busyAction || chunks.length === 0}
                    className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border disabled:opacity-40"
                    style={{ borderColor: 'var(--color-border)', color: 'var(--color-text)' }}
                  >
                    <Sparkles size={13} /> 抽取并出题入库
                  </button>
                </div>

                {/* 质量统计 */}
                {summary && (
                  <div className="grid grid-cols-4 gap-2 pt-1 text-center">
                    <div className="rounded-lg py-2 px-2" style={{ background: 'var(--color-bg)' }}>
                      <div className="text-xs" style={{ color: 'var(--color-text-muted)' }}>切片总数</div>
                      <div className="text-sm font-semibold" style={{ color: 'var(--color-text)' }}>{summary.total}</div>
                    </div>
                    <div className="rounded-lg py-2 px-2" style={{ background: 'var(--color-tint-mint)' }}>
                      <div className="text-xs" style={{ color: 'var(--color-success)' }}>优质</div>
                      <div className="text-sm font-semibold" style={{ color: 'var(--color-success)' }}>{summary.good}</div>
                    </div>
                    <div className="rounded-lg py-2 px-2" style={{ background: 'var(--color-tint-peach)' }}>
                      <div className="text-xs" style={{ color: 'var(--color-warning-text)' }}>告警</div>
                      <div className="text-sm font-semibold" style={{ color: 'var(--color-warning-text)' }}>{summary.warn}</div>
                    </div>
                    <div className="rounded-lg py-2 px-2" style={{ background: 'rgba(220,38,38,0.1)' }}>
                      <div className="text-xs" style={{ color: 'var(--color-danger)' }}>异常拦截</div>
                      <div className="text-sm font-semibold" style={{ color: 'var(--color-danger)' }}>{summary.bad}</div>
                    </div>
                  </div>
                )}
              </div>

              {/* 考点抽取预览 */}
              {extractResult && (
                <div className="rounded-xl p-4 border text-xs space-y-2" style={{ background: 'var(--color-bg-secondary)', borderColor: 'var(--color-border)' }}>
                  <div className="font-semibold" style={{ color: 'var(--color-text)' }}>
                    自动抽取结果（{extractResult.mode === 'llm_fast' ? 'LLM_FAST_MODEL' : '规则回退'}）
                  </div>
                  {(extractResult.chapters || []).map((ch, idx) => (
                    <div key={idx} className="flex flex-wrap items-center gap-1.5">
                      <span className="font-medium" style={{ color: 'var(--color-text)' }}>{ch.chapter_title}：</span>
                      {(ch.core_points || []).map((pt: string, j: number) => (
                        <span key={j} className="px-2 py-0.5 rounded-full" style={{ background: 'var(--color-tint-lavender)', color: 'var(--color-primary)' }}>
                          {pt}
                        </span>
                      ))}
                    </div>
                  ))}
                  {extractResult.quiz_drafts?.length > 0 && (
                    <div className="pt-1" style={{ color: 'var(--color-text-secondary)' }}>
                      已生成 {extractResult.quiz_drafts.length} 道配套草稿题
                      {extractResult.saved_quiz_count ? `（已入库 ${extractResult.saved_quiz_count} 道）` : '（未勾选入库）'}
                    </div>
                  )}
                </div>
              )}

              {/* 检索调试台 */}
              <div className="rounded-xl p-4 border space-y-3" style={{ background: 'var(--color-bg-secondary)', borderColor: 'var(--color-border)' }}>
                <div className="flex items-center gap-2">
                  <Search size={15} style={{ color: 'var(--color-primary)' }} />
                  <span className="text-sm font-semibold" style={{ color: 'var(--color-text)' }}>多领域检索调试台</span>
                  {searchMode && (
                    <span className="text-[11px] px-2 py-0.5 rounded-full" style={{ background: 'var(--color-tint-lavender)', color: 'var(--color-primary)' }}>
                      {searchMode === 'hybrid_rrf' ? 'BM25 + 向量 RRF 融合' : '纯 2-gram BM25'}
                    </span>
                  )}
                </div>
                <div className="flex gap-2">
                  <input
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    onKeyDown={(e) => e.key === 'Enter' && handleSearchTest()}
                    placeholder={`在「${selectedDomain.course_name}」中测试检索（仅已发布内容可见）...`}
                    className="input flex-1 text-xs py-2"
                    style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }}
                  />
                  <button
                    onClick={handleSearchTest}
                    disabled={searchLoading}
                    className="btn-primary px-4 py-2 rounded-lg text-xs font-medium shrink-0"
                  >
                    {searchLoading ? '检索中...' : '测试检索'}
                  </button>
                </div>
                {searchHits.length > 0 && (
                  <div className="space-y-2">
                    {searchHits.map((h, idx) => (
                      <div key={idx} className="rounded-lg p-3 border text-xs" style={{ background: 'var(--color-bg)', borderColor: 'var(--color-border)' }}>
                        <div className="flex flex-wrap items-center justify-between gap-2 mb-1">
                          <span className="font-medium" style={{ color: 'var(--color-text)' }}>
                            #{idx + 1} {h.source} / {h.section_title}
                          </span>
                          <div className="flex items-center gap-1.5">
                            {(h.hit_by || ['bm25']).map((src: string) => (
                              <span key={src} className="px-1.5 py-0.5 rounded text-[10px]" style={{ background: src === 'vector' ? 'var(--color-tint-mint)' : 'var(--color-tint-lavender)', color: src === 'vector' ? 'var(--color-success)' : 'var(--color-primary)' }}>
                                {src}
                              </span>
                            ))}
                            <span className="font-mono" style={{ color: 'var(--color-text-muted)' }}>score={h.score}</span>
                          </div>
                        </div>
                        <p className="line-clamp-2" style={{ color: 'var(--color-text-secondary)' }}>{h.content}</p>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* 切片质检列表 */}
              <div className="space-y-2.5">
                <div className="text-sm font-semibold" style={{ color: 'var(--color-text)' }}>
                  切片质检预览（{chunks.length} 条）
                </div>
                {chunksLoading ? (
                  <div className="text-xs py-8 text-center" style={{ color: 'var(--color-text-muted)' }}>加载切片中...</div>
                ) : chunks.length === 0 ? (
                  <div className="rounded-xl p-8 text-center text-xs border" style={{ background: 'var(--color-bg-secondary)', borderColor: 'var(--color-border)', color: 'var(--color-text-muted)' }}>
                    当前领域暂无切片，请点击上方「上传 MD/TXT/DOCX/PDF」解析入库。
                  </div>
                ) : (
                  chunks.map((c) => {
                    const st = QUALITY_STYLE[c.quality_status] || QUALITY_STYLE.warn
                    const Icon = st.Icon
                    return (
                      <div key={c.chunk_id} className="rounded-xl p-4 border space-y-2" style={{ background: 'var(--color-bg-secondary)', borderColor: c.quality_status === 'bad' ? 'var(--color-danger)' : 'var(--color-border)' }}>
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex flex-wrap items-center gap-2 min-w-0">
                            <span className="inline-flex items-center gap-1 text-[11px] px-2 py-0.5 rounded-full font-medium" style={{ background: st.bg, color: st.fg }}>
                              <Icon size={12} /> {st.label} {c.quality_score}
                            </span>
                            <span className="text-xs font-semibold truncate" style={{ color: 'var(--color-text)' }}>
                              {c.chapter_title} · {c.section_title}
                            </span>
                            <span className="text-[11px]" style={{ color: 'var(--color-text-muted)' }}>
                              {c.char_count} 字
                            </span>
                          </div>
                          <div className="flex items-center gap-1">
                            <button
                              onClick={() => {
                                setEditChunk(c)
                                setChunkForm({ chapter_title: c.chapter_title, section_title: c.section_title, content: c.content })
                              }}
                              className="p-1.5 rounded-md"
                              style={{ color: 'var(--color-primary)' }}
                              title="编辑切片"
                            >
                              <Edit2 size={14} />
                            </button>
                            <button
                              onClick={() => handleDeleteChunk(c.chunk_id)}
                              className="p-1.5 rounded-md"
                              style={{ color: 'var(--color-danger)' }}
                              title="剔除切片"
                            >
                              <Trash2 size={14} />
                            </button>
                          </div>
                        </div>
                        {c.issues?.length > 0 && (
                          <div className="flex flex-wrap gap-1.5">
                            {c.issues.map((iss, i) => (
                              <span key={i} className="text-[11px] px-2 py-0.5 rounded" style={{ background: st.bg, color: st.fg }}>
                                {iss}
                              </span>
                            ))}
                          </div>
                        )}
                        <p className="text-xs whitespace-pre-wrap line-clamp-4" style={{ color: 'var(--color-text-secondary)' }}>
                          {c.content}
                        </p>
                      </div>
                    )
                  })
                )}
              </div>
            </>
          ) : (
            <div className="rounded-xl p-10 text-center text-sm border" style={{ background: 'var(--color-bg-secondary)', borderColor: 'var(--color-border)', color: 'var(--color-text-muted)' }}>
              请选择左侧领域或新建知识库
            </div>
          )}
        </div>
      </div>

      {/* 新建领域弹窗 */}
      <AdminModal open={createOpen} onClose={() => setCreateOpen(false)} title="新建领域知识库（Draft 草稿态）">
        <div className="space-y-4">
          <div>
            <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>领域 ID（英文小写/数字/下划线）</label>
            <input
              value={newDomain.domain_id}
              onChange={(e) => setNewDomain({ ...newDomain, domain_id: e.target.value })}
              placeholder="例如: smart_grid"
              className="input w-full"
              style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }}
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>课程/领域名称</label>
            <input
              value={newDomain.course_name}
              onChange={(e) => setNewDomain({ ...newDomain, course_name: e.target.value })}
              placeholder="例如: 智能电网与继电保护实训"
              className="input w-full"
              style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }}
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>简介</label>
            <textarea
              value={newDomain.description}
              onChange={(e) => setNewDomain({ ...newDomain, description: e.target.value })}
              rows={3}
              className="input w-full resize-none"
              style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }}
            />
          </div>
          <button
            onClick={handleCreateDomain}
            disabled={!newDomain.domain_id.trim() || !newDomain.course_name.trim() || busyAction === 'create'}
            className="btn-primary w-full py-2.5 disabled:opacity-40"
          >
            创建草稿领域
          </button>
        </div>
      </AdminModal>

      {/* 编辑切片弹窗 */}
      <AdminModal open={!!editChunk} onClose={() => setEditChunk(null)} title="编辑切片并重算质量分" width="max-w-2xl">
        <div className="space-y-3">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>章节标题</label>
              <input
                value={chunkForm.chapter_title}
                onChange={(e) => setChunkForm({ ...chunkForm, chapter_title: e.target.value })}
                className="input w-full"
                style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>小节标题</label>
              <input
                value={chunkForm.section_title}
                onChange={(e) => setChunkForm({ ...chunkForm, section_title: e.target.value })}
                className="input w-full"
                style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }}
              />
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>切片正文</label>
            <textarea
              value={chunkForm.content}
              onChange={(e) => setChunkForm({ ...chunkForm, content: e.target.value })}
              rows={12}
              className="input w-full resize-none font-mono text-xs"
              style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }}
            />
          </div>
          <button
            onClick={handleSaveChunk}
            disabled={busyAction === 'edit'}
            className="btn-primary w-full py-2.5"
          >
            保存并重新质检
          </button>
        </div>
      </AdminModal>
    </div>
  )
}
