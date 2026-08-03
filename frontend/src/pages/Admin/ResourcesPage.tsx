import { useState, useEffect, useCallback } from 'react'
import { Trash2, FileText, GitBranch, BookOpen, Lightbulb, Video, Code, Eye, Loader2 } from 'lucide-react'
import { adminAPI } from '../../services/api'
import AdminTable from '../../components/Admin/AdminTable'
import AdminModal from '../../components/Admin/AdminModal'
import ResourceCard from '../../components/Resources/ResourceCard'

interface ResourceItem {
  id: number; user_id: number; username: string; resource_type: string
  title: string; difficulty: string; created_at: string
}

interface ResourceDetail extends ResourceItem {
  content: string
  chapter?: string
  extra_data?: Record<string, unknown>
}

const typeNames: Record<string, string> = {
  document: '学习文档', mind_map: '思维导图', exercises: '练习题目',
  reading_material: '拓展阅读', video_script: '视频脚本', code_case: '代码案例',
}

const typeIcons: Record<string, any> = {
  document: FileText, mind_map: GitBranch, exercises: BookOpen,
  reading_material: Lightbulb, video_script: Video, code_case: Code,
}

// 色相与 ResourceCard 逐类一致，走 ink 档（此处同时用于图标与 12px 文字）
const typeColors: Record<string, string> = {
  document: 'var(--agent-resource-ink)',
  mind_map: 'var(--agent-orchestrator-ink)',
  exercises: 'var(--agent-path-ink)',
  reading_material: 'var(--agent-evaluate-ink)',
  video_script: 'var(--agent-tutor-ink)',
  code_case: 'var(--color-text-secondary)',
}

export default function ResourcesPage() {
  const [resources, setResources] = useState<ResourceItem[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(true)

  const [preview, setPreview] = useState<ResourceDetail | null>(null)
  const [previewLoading, setPreviewLoading] = useState(false)

  const loadResources = useCallback(async () => {
    setLoading(true)
    try {
      const res = await adminAPI.getResources({ page, page_size: 15 })
      setResources(res.data.items)
      setTotal(res.data.total)
    } finally {
      setLoading(false)
    }
  }, [page])

  useEffect(() => { loadResources() }, [loadResources])

  const handleDelete = async (id: number) => {
    if (!confirm('确认删除该资源？')) return
    await adminAPI.deleteResource(id)
    loadResources()
  }

  const handlePreview = async (id: number) => {
    setPreviewLoading(true)
    setPreview(null)
    try {
      const res = await adminAPI.getResourceDetail(id)
      setPreview(res.data)
    } catch {
      setPreview(null)
    } finally {
      setPreviewLoading(false)
    }
  }

  const columns = [
    { key: 'id', title: 'ID', width: '60px' },
    { key: 'username', title: '用户' },
    { key: 'resource_type', title: '类型', render: (r: ResourceItem) => {
      const Icon = typeIcons[r.resource_type] || FileText
      const color = typeColors[r.resource_type] || 'var(--agent-orchestrator-ink)'
      return (
        <div className="flex items-center gap-2">
          <Icon size={14} style={{ color }} />
          <span className="text-xs" style={{ color }}>{typeNames[r.resource_type] || r.resource_type}</span>
        </div>
      )
    }},
    { key: 'title', title: '标题', render: (r: ResourceItem) => (
      <span className="truncate max-w-[200px] block">{r.title}</span>
    )},
    { key: 'difficulty', title: '难度', render: (r: ResourceItem) => {
      const labels: Record<string, string> = { easy: '简单', medium: '中等', hard: '困难' }
      // 徽章底原为 `${hex}15` 拼透明度后缀，var() 无法拼接，改用成对的 tint token
      const badgeBg: Record<string, string> = {
        easy: 'var(--color-tint-mint)', medium: 'var(--color-tint-yellow)', hard: 'var(--color-tint-rose)',
      }
      const badgeFg: Record<string, string> = {
        easy: 'var(--color-success-text)', medium: 'var(--color-warning-text)', hard: 'var(--color-danger-text)',
      }
      return r.difficulty ? (
        <span className="text-xs px-2 py-0.5 rounded-full" style={{
          background: badgeBg[r.difficulty] || 'var(--color-tint-gray)',
          color: badgeFg[r.difficulty] || 'var(--color-text-secondary)',
        }}>{labels[r.difficulty] || r.difficulty}</span>
      ) : '-'
    }},
    { key: 'created_at', title: '生成时间', render: (r: ResourceItem) => (
      <span className="text-xs">{r.created_at ? new Date(r.created_at).toLocaleString('zh-CN') : '-'}</span>
    )},
    { key: 'actions', title: '操作', render: (r: ResourceItem) => (
      <div className="flex items-center gap-1">
        <button
          onClick={() => handlePreview(r.id)}
          className="p-1.5 rounded-md transition-colors"
          style={{ color: 'var(--color-primary)' }}
          title="查看"
        >
          <Eye size={14} />
        </button>
        <button
          onClick={() => handleDelete(r.id)}
          className="p-1.5 rounded-md transition-colors"
          style={{ color: 'var(--color-danger)' }}
          title="删除"
        >
          <Trash2 size={14} />
        </button>
      </div>
    )},
  ]

  return (
    <div className="animate-fade-in">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-semibold" style={{ color: 'var(--color-text)' }}>AI 资源管理</h1>
          <p className="text-sm mt-1" style={{ color: 'var(--color-text-secondary)' }}>查看和管理 AI 生成的学习资源</p>
        </div>
      </div>

      {loading ? (
        <div className="flex items-center justify-center h-40" style={{ color: 'var(--color-text-muted)' }}>加载中...</div>
      ) : (
        <AdminTable columns={columns} data={resources} total={total} page={page} pageSize={15} onPageChange={setPage} />
      )}

      {/* Preview modal */}
      <AdminModal
        open={!!preview || previewLoading}
        onClose={() => setPreview(null)}
        title={preview ? `${typeNames[preview.resource_type] || preview.resource_type} - ${preview.title}` : '加载中...'}
        width="max-w-3xl"
      >
        {previewLoading ? (
          <div className="flex items-center justify-center h-40 gap-2" style={{ color: 'var(--color-text-muted)' }}>
            <Loader2 size={18} className="animate-spin" />
            加载资源内容...
          </div>
        ) : preview ? (
          <ResourceCard
            resource={{
              id: String(preview.id),
              type: preview.resource_type as any,
              title: preview.title,
              content: preview.content,
              metadata: preview.extra_data,
            }}
            initialExpanded
          />
        ) : (
          <div className="text-center py-12" style={{ color: 'var(--color-text-muted)' }}>
            加载失败，请稍后重试
          </div>
        )}
      </AdminModal>
    </div>
  )
}
