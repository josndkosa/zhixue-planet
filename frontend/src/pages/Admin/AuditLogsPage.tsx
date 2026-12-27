import { useState, useEffect } from 'react'
import { ScrollText, RefreshCw } from 'lucide-react'
import { adminAPI } from '../../services/api'

interface AuditItem {
  id: number
  admin_id: number
  admin_username: string
  action: string
  target_type: string
  target_id: string
  summary: string
  created_at: string
}

export default function AuditLogsPage() {
  const [items, setItems] = useState<AuditItem[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [targetType, setTargetType] = useState('')
  const [loading, setLoading] = useState(true)

  const loadLogs = async (p = page) => {
    setLoading(true)
    try {
      const res = await adminAPI.getAuditLogs({
        page: p,
        page_size: 20,
        ...(targetType ? { target_type: targetType } : {}),
      })
      setItems(res.data?.items || [])
      setTotal(res.data?.total || 0)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { loadLogs(1); setPage(1) }, [targetType])

  const totalPages = Math.max(1, Math.ceil(total / 20))

  return (
    <div className="animate-fade-in space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold flex items-center gap-2" style={{ color: 'var(--color-text)' }}>
            <ScrollText size={22} style={{ color: 'var(--color-primary)' }} />
            操作审计日志
          </h1>
          <p className="text-sm mt-1" style={{ color: 'var(--color-text-secondary)' }}>
            全量追踪管理端写操作（用户、题库、课程、知识库发布与资源管理），只读留痕防篡改
          </p>
        </div>
        <div className="flex items-center gap-2">
          <select
            value={targetType}
            onChange={(e) => setTargetType(e.target.value)}
            className="input text-xs py-1.5"
            style={{ background: 'var(--color-bg-secondary)', color: 'var(--color-text)' }}
          >
            <option value="">全部对象类型</option>
            <option value="user">用户</option>
            <option value="exam_question">题库题目</option>
            <option value="course">课程</option>
            <option value="lesson">课时</option>
            <option value="kb_domain">知识库领域</option>
            <option value="kb_chunk">知识库切片</option>
            <option value="resource">学习资源</option>
          </select>
          <button
            onClick={() => loadLogs(page)}
            className="p-2 rounded-lg border"
            style={{ borderColor: 'var(--color-border)', color: 'var(--color-text-secondary)' }}
            title="刷新"
          >
            <RefreshCw size={15} className={loading ? 'animate-spin' : ''} />
          </button>
        </div>
      </div>

      <div className="rounded-xl border overflow-hidden" style={{ background: 'var(--color-bg-secondary)', borderColor: 'var(--color-border)' }}>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead>
              <tr style={{ background: 'var(--color-bg)', color: 'var(--color-text-muted)' }}>
                <th className="px-4 py-3 font-medium">时间 (UTC)</th>
                <th className="px-4 py-3 font-medium">管理员</th>
                <th className="px-4 py-3 font-medium">动作</th>
                <th className="px-4 py-3 font-medium">目标对象</th>
                <th className="px-4 py-3 font-medium">操作摘要</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr><td colSpan={5} className="px-4 py-8 text-center" style={{ color: 'var(--color-text-muted)' }}>加载中...</td></tr>
              ) : items.length === 0 ? (
                <tr><td colSpan={5} className="px-4 py-8 text-center" style={{ color: 'var(--color-text-muted)' }}>暂无审计记录</td></tr>
              ) : (
                items.map((r) => (
                  <tr key={r.id} className="border-t" style={{ borderColor: 'var(--color-border-light)' }}>
                    <td className="px-4 py-3 font-mono whitespace-nowrap" style={{ color: 'var(--color-text-muted)' }}>{r.created_at?.replace('T', ' ').replace('Z', '')}</td>
                    <td className="px-4 py-3 font-medium" style={{ color: 'var(--color-text)' }}>{r.admin_username}</td>
                    <td className="px-4 py-3">
                      <span className="px-2 py-0.5 rounded-full font-mono text-[11px]" style={{ background: 'var(--color-tint-lavender)', color: 'var(--color-primary)' }}>
                        {r.action}
                      </span>
                    </td>
                    <td className="px-4 py-3 font-mono" style={{ color: 'var(--color-text-secondary)' }}>{r.target_type}:{r.target_id}</td>
                    <td className="px-4 py-3" style={{ color: 'var(--color-text-secondary)' }}>{r.summary}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        <div className="flex items-center justify-between px-4 py-3 border-t text-xs" style={{ borderColor: 'var(--color-border-light)', color: 'var(--color-text-muted)' }}>
          <span>共 {total} 条流水</span>
          <div className="flex items-center gap-2">
            <button disabled={page <= 1} onClick={() => { const np = page - 1; setPage(np); loadLogs(np) }} className="px-2.5 py-1 rounded border disabled:opacity-40" style={{ borderColor: 'var(--color-border)' }}>上一页</button>
            <span>{page} / {totalPages}</span>
            <button disabled={page >= totalPages} onClick={() => { const np = page + 1; setPage(np); loadLogs(np) }} className="px-2.5 py-1 rounded border disabled:opacity-40" style={{ borderColor: 'var(--color-border)' }}>下一页</button>
          </div>
        </div>
      </div>
    </div>
  )
}
