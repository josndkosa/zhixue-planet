import { useState, useEffect, useMemo } from 'react'
import {
  FolderKanban, Search, Trash2, X, Loader2, Sparkles, CheckCircle2, AlertCircle,
} from 'lucide-react'
import { resourceAPI, learningAPI } from '../services/api'
import { useStore } from '../store/useStore'
import ResourceCard from '../components/Resources/ResourceCard'
import AgentPipeline from '../components/Chat/AgentPipeline'

interface ResourceRow {
  id: number
  resource_type: string
  title: string
  content: string
  extra_data?: Record<string, any>
  chapter?: string
  difficulty?: string
  created_at?: string
}

const TYPE_OPTIONS: Array<{ value: string; label: string }> = [
  { value: '', label: '全部形态' },
  { value: 'document', label: '学习文档' },
  { value: 'lab_guide', label: '实操指南' },
  { value: 'code_case', label: '代码案例' },
  { value: 'quiz', label: '分阶测试题' },
  { value: 'exercises', label: '练习题目' },
  { value: 'mind_map', label: '思维导图' },
  { value: 'html_animation', label: 'HTML5 教学动画' },
  { value: 'reading_material', label: '拓展阅读' },
  { value: 'video_script', label: '视频脚本' },
]

const TYPE_LABEL_MAP = Object.fromEntries(TYPE_OPTIONS.filter((o) => o.value).map((o) => [o.value, o.label]))

export default function ResourcesPage() {
  const userId = useStore((s) => s.userId)
  const [items, setItems] = useState<ResourceRow[]>([])
  const [domains, setDomains] = useState<Array<{ domain_id: string; course_name: string }>>([])
  const [loading, setLoading] = useState(true)
  const [keyword, setKeyword] = useState('')
  const [typeFilter, setTypeFilter] = useState('')
  const [diffFilter, setDiffFilter] = useState('')
  const [reviewFilter, setReviewFilter] = useState('')
  const [domainFilter, setDomainFilter] = useState('')
  const [previewItem, setPreviewItem] = useState<ResourceRow | null>(null)

  const loadData = async () => {
    if (!userId) { setLoading(false); return }
    setLoading(true)
    try {
      const [resRes, domRes] = await Promise.all([
        resourceAPI.getResources(userId),
        learningAPI.getDomains().catch(() => ({ data: { items: [] } })),
      ])
      setItems(resRes.data?.resources || [])
      setDomains(domRes.data?.items || [])
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadData()
  }, [userId])

  const filtered = useMemo(() => {
    const kw = keyword.trim().toLowerCase()
    return items.filter((r) => {
      if (typeFilter && r.resource_type !== typeFilter) return false
      const diff = r.difficulty || r.extra_data?.difficulty || ''
      if (diffFilter && diff !== diffFilter) return false
      const reviewStatus = r.extra_data?.review?.status || 'none'
      if (reviewFilter === 'pass' && reviewStatus !== 'pass') return false
      if (reviewFilter === 'reject' && reviewStatus !== 'reject') return false
      if (reviewFilter === 'none' && (reviewStatus === 'pass' || reviewStatus === 'reject')) return false
      if (domainFilter) {
        const kbSources = JSON.stringify(r.extra_data?.kb_sources || [])
        const metaDomain = r.extra_data?.domain_id || ''
        const domainObj = domains.find((d) => d.domain_id === domainFilter)
        const nameMatch = domainObj ? kbSources.includes(domainObj.course_name) : false
        if (metaDomain !== domainFilter && !kbSources.includes(domainFilter) && !nameMatch) return false
      }
      if (kw) {
        const hay = `${r.title} ${r.chapter || ''} ${r.content}`.toLowerCase()
        if (!hay.includes(kw)) return false
      }
      return true
    })
  }, [items, keyword, typeFilter, diffFilter, reviewFilter, domainFilter, domains])

  const handleDelete = async (id: number) => {
    if (!confirm('确定删除这条学习资源？')) return
    await resourceAPI.deleteResource(id)
    setItems((prev) => prev.filter((x) => x.id !== id))
    if (previewItem?.id === id) setPreviewItem(null)
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <Loader2 size={24} className="animate-spin" style={{ color: 'var(--color-primary)' }} />
      </div>
    )
  }

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold flex items-center gap-2" style={{ color: 'var(--color-text)' }}>
            <FolderKanban size={22} style={{ color: 'var(--color-primary)' }} />
            我的资源中心
          </h1>
          <p className="text-sm mt-1" style={{ color: 'var(--color-text-secondary)' }}>
            聚合管理全部 9 类 AI 生成资源，支持多维筛选、全屏预览、互动测验与修订溯源检阅
          </p>
        </div>
        <span className="text-xs px-3 py-1.5 rounded-full font-medium" style={{ background: 'var(--color-tint-lavender)', color: 'var(--color-primary)' }}>
          共 {filtered.length} / {items.length} 份资源
        </span>
      </div>

      {/* 筛选栏 */}
      <div className="card p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
        <div className="relative lg:col-span-1">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2" style={{ color: 'var(--color-text-muted)' }} />
          <input
            value={keyword}
            onChange={(e) => setKeyword(e.target.value)}
            placeholder="搜索标题/章节/正文"
            className="input w-full pl-8 text-xs py-2"
            style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }}
          />
        </div>
        <select value={domainFilter} onChange={(e) => setDomainFilter(e.target.value)} className="input text-xs py-2" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }}>
          <option value="">全部领域</option>
          {domains.map((d) => <option key={d.domain_id} value={d.domain_id}>{d.course_name}</option>)}
        </select>
        <select value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)} className="input text-xs py-2" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }}>
          {TYPE_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
        <select value={diffFilter} onChange={(e) => setDiffFilter(e.target.value)} className="input text-xs py-2" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }}>
          <option value="">全部难度</option>
          <option value="easy">入门</option>
          <option value="medium">中级</option>
          <option value="hard">进阶</option>
        </select>
        <select value={reviewFilter} onChange={(e) => setReviewFilter(e.target.value)} className="input text-xs py-2" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }}>
          <option value="">全部终审状态</option>
          <option value="pass">✓ 通过终审</option>
          <option value="reject">✗ 打回修改</option>
          <option value="none">低风险直出</option>
        </select>
      </div>

      {/* 资产列表 */}
      {filtered.length === 0 ? (
        <div className="card p-14 text-center">
          <Sparkles size={40} className="mx-auto mb-3 opacity-25" style={{ color: 'var(--color-text-muted)' }} />
          <p className="text-sm" style={{ color: 'var(--color-text-secondary)' }}>暂无匹配的学习资源</p>
          <p className="text-xs mt-1" style={{ color: 'var(--color-text-muted)' }}>可在「对话学习」或「学习规划」中一键生成并自动沉淀到这里</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {filtered.map((item) => {
            const reviewStatus = item.extra_data?.review?.status
            const diff = item.difficulty || item.extra_data?.difficulty
            return (
              <div
                key={item.id}
                onClick={() => setPreviewItem(item)}
                className="card card-lift p-4 cursor-pointer flex flex-col justify-between gap-3"
              >
                <div>
                  <div className="flex items-center justify-between gap-2 mb-2">
                    <span className="text-[11px] px-2 py-0.5 rounded-full font-medium" style={{ background: 'var(--color-tint-lavender)', color: 'var(--color-primary)' }}>
                      {TYPE_LABEL_MAP[item.resource_type] || item.resource_type}
                    </span>
                    <div className="flex items-center gap-1.5">
                      {reviewStatus === 'pass' && (
                        <span className="inline-flex items-center gap-0.5 text-[11px] px-1.5 py-0.5 rounded-full status-ok">
                          <CheckCircle2 size={11} /> 终审通过
                        </span>
                      )}
                      {reviewStatus === 'reject' && (
                        <span className="inline-flex items-center gap-0.5 text-[11px] px-1.5 py-0.5 rounded-full status-danger">
                          <AlertCircle size={11} /> 打回修改
                        </span>
                      )}
                    </div>
                  </div>
                  <h3 className="text-sm font-semibold line-clamp-2" style={{ color: 'var(--color-text)' }}>
                    {item.title}
                  </h3>
                  {item.chapter && (
                    <p className="text-xs mt-1 truncate" style={{ color: 'var(--color-text-muted)' }}>
                      关联章节：{item.chapter}
                    </p>
                  )}
                  <p className="text-xs mt-2 line-clamp-2" style={{ color: 'var(--color-text-secondary)' }}>
                    {item.content.replace(/[#*`]/g, '').slice(0, 120)}
                  </p>
                </div>

                <div className="flex items-center justify-between pt-2 border-t border-[var(--color-border-light)] text-[11px]" style={{ color: 'var(--color-text-muted)' }}>
                  <div className="flex items-center gap-2">
                    {diff && <span>难度：{diff === 'easy' ? '入门' : diff === 'hard' ? '进阶' : '中级'}</span>}
                    {item.created_at && <span>{item.created_at.slice(0, 10)}</span>}
                  </div>
                  <button
                    type="button"
                    onClick={(e) => { e.stopPropagation(); handleDelete(item.id) }}
                    className="p-1 rounded hover:bg-[var(--color-tint-rose)]"
                    style={{ color: 'var(--color-danger)' }}
                    title="删除资源"
                  >
                    <Trash2 size={13} />
                  </button>
                </div>
              </div>
            )
          })}
        </div>
      )}

      {/* 全屏预览弹窗 */}
      {previewItem && (
        <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4" onClick={() => setPreviewItem(null)}>
          <div
            className="w-full max-w-4xl max-h-[90vh] overflow-y-auto rounded-2xl p-5 border space-y-4"
            style={{ background: 'var(--color-bg)', borderColor: 'var(--color-border)' }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold" style={{ color: 'var(--color-text)' }}>
                资源全屏预览
              </h2>
              <button
                type="button"
                onClick={() => setPreviewItem(null)}
                className="p-1.5 rounded-lg hover:bg-[var(--color-bg-secondary)]"
                style={{ color: 'var(--color-text-muted)' }}
              >
                <X size={18} />
              </button>
            </div>

            <ResourceCard
              resource={{
                id: String(previewItem.id),
                type: previewItem.resource_type as any,
                title: previewItem.title,
                content: previewItem.content,
                metadata: { ...(previewItem.extra_data || {}), difficulty: previewItem.difficulty || previewItem.extra_data?.difficulty },
                review: previewItem.extra_data?.review,
                debate: previewItem.extra_data?.debate,
                revisions: previewItem.extra_data?.revisions,
              }}
              initialExpanded
              review={previewItem.extra_data?.review}
              debate={previewItem.extra_data?.debate}
              domainId={previewItem.extra_data?.domain_id}
            />

            {(previewItem.extra_data?.pipeline?.length > 0 || previewItem.extra_data?.revisions?.length > 0 || previewItem.extra_data?.debate?.challenges?.length > 0) && (
              <AgentPipeline
                pipeline={previewItem.extra_data?.pipeline || []}
                review={previewItem.extra_data?.review}
                revisions={previewItem.extra_data?.revisions}
                challenges={previewItem.extra_data?.debate?.challenges}
              />
            )}
          </div>
        </div>
      )}
    </div>
  )
}
