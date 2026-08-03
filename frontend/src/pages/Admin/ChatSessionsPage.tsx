import { useState, useEffect, useCallback } from 'react'
import { MessageSquare, Bot, User, ChevronRight, ArrowLeft } from 'lucide-react'
import { adminAPI } from '../../services/api'
import AdminTable from '../../components/Admin/AdminTable'

interface SessionItem {
  id: number; user_id: number; username: string; title: string
  message_count: number; agents: Record<string, number>
  created_at: string; updated_at: string
}

interface MessageItem {
  id: number; role: string; content: string; agent: string; created_at: string
}

const agentNames: Record<string, string> = {
  orchestrator: '智能助手', profile: '画像分析师', resource: '资源生成师',
  path: '路径规划师', tutor: '智能导师', evaluate: '评估分析师', system: '系统',
}

// 三档取色，与 MessageBubble 同一套规则：
// solid = 实底填充（白色图标画在上面，path 绿需换深档）
// ink   = 文字/图标前景（随主题反向切换，两侧均过 AA）
// tint  = 徽章浅底（原写法是 `${hex}15` 拼透明度后缀，var() 无法拼，改用 tint token）
const agentSolid: Record<string, string> = {
  orchestrator: 'var(--agent-orchestrator)',
  profile: 'var(--agent-profile)',
  resource: 'var(--agent-resource)',
  path: 'var(--agent-path-deep)',
  tutor: 'var(--agent-tutor)',
  evaluate: 'var(--agent-evaluate)',
  system: 'var(--color-text-muted)',
}

const agentInk: Record<string, string> = {
  orchestrator: 'var(--agent-orchestrator-ink)',
  profile: 'var(--agent-profile-ink)',
  resource: 'var(--agent-resource-ink)',
  path: 'var(--agent-path-ink)',
  tutor: 'var(--agent-tutor-ink)',
  evaluate: 'var(--agent-evaluate-ink)',
  system: 'var(--color-text-secondary)',
}

const agentTint: Record<string, string> = {
  orchestrator: 'var(--agent-orchestrator-tint)',
  profile: 'var(--agent-profile-tint)',
  resource: 'var(--agent-resource-tint)',
  path: 'var(--agent-path-tint)',
  tutor: 'var(--agent-tutor-tint)',
  evaluate: 'var(--agent-evaluate-tint)',
  system: 'var(--color-tint-gray)',
}

export default function ChatSessionsPage() {
  const [sessions, setSessions] = useState<SessionItem[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(true)

  const [selectedSession, setSelectedSession] = useState<SessionItem | null>(null)
  const [messages, setMessages] = useState<MessageItem[]>([])
  const [msgLoading, setMsgLoading] = useState(false)

  const loadSessions = useCallback(async () => {
    setLoading(true)
    try {
      const res = await adminAPI.getChatSessions({ page, page_size: 15 })
      setSessions(res.data.items)
      setTotal(res.data.total)
    } finally {
      setLoading(false)
    }
  }, [page])

  useEffect(() => { loadSessions() }, [loadSessions])

  const handleViewMessages = async (session: SessionItem) => {
    setSelectedSession(session)
    setMsgLoading(true)
    try {
      const res = await adminAPI.getChatSessionMessages(session.id)
      setMessages(res.data.messages || [])
    } catch {
      setMessages([])
    } finally {
      setMsgLoading(false)
    }
  }

  // Message detail view
  if (selectedSession) {
    return (
      <div className="animate-fade-in">
        <div className="flex items-center gap-3 mb-6">
          <button
            onClick={() => setSelectedSession(null)}
            className="p-2 rounded-lg transition-colors"
            style={{ color: 'var(--color-text-secondary)', border: '1px solid var(--color-border)' }}
          >
            <ArrowLeft size={16} />
          </button>
          <div>
            <h1 className="text-xl font-semibold" style={{ color: 'var(--color-text)' }}>
              {selectedSession.title || '新对话'}
            </h1>
            <p className="text-sm" style={{ color: 'var(--color-text-secondary)' }}>
              用户：{selectedSession.username} · {selectedSession.message_count} 条消息
            </p>
          </div>
        </div>

        {msgLoading ? (
          <div className="flex items-center justify-center h-40" style={{ color: 'var(--color-text-muted)' }}>加载中...</div>
        ) : (
          <div className="space-y-3 max-w-3xl">
            {messages.map((msg) => {
              const isUser = msg.role === 'user'
              const agentKey = msg.agent || 'orchestrator'
              const solid = agentSolid[agentKey] || 'var(--agent-orchestrator)'
              const ink = agentInk[agentKey] || 'var(--agent-orchestrator-ink)'
              const tint = agentTint[agentKey] || 'var(--agent-orchestrator-tint)'
              return (
                <div key={msg.id} className="flex items-start gap-3">
                  <div
                    className="w-8 h-8 rounded-lg flex items-center justify-center shrink-0"
                    style={{ background: isUser ? 'var(--color-text)' : solid }}
                  >
                    {isUser ? <User size={14} className="text-white" /> : <Bot size={14} className="text-white" />}
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 mb-1">
                      <span className="text-xs font-medium" style={{ color: isUser ? 'var(--color-text)' : ink }}>
                        {isUser ? selectedSession.username : agentNames[msg.agent || 'orchestrator']}
                      </span>
                      {!isUser && msg.agent && (
                        <span className="text-[10px] px-1.5 py-0.5 rounded-full" style={{ background: tint, color: ink }}>
                          {msg.agent}
                        </span>
                      )}
                      <span className="text-[10px]" style={{ color: 'var(--color-text-muted)' }}>
                        {msg.created_at ? new Date(msg.created_at).toLocaleString('zh-CN') : ''}
                      </span>
                    </div>
                    <div
                      className="px-3 py-2 rounded-lg text-sm whitespace-pre-wrap"
                      style={{
                        background: isUser ? 'var(--color-tint-lavender)' : 'var(--color-bg-secondary)',
                        color: 'var(--color-text)',
                        border: isUser ? 'none' : '1px solid var(--color-border)',
                      }}
                    >
                      {msg.content.length > 500 ? msg.content.slice(0, 500) + '...' : msg.content}
                    </div>
                  </div>
                </div>
              )
            })}
            {messages.length === 0 && (
              <p className="text-center py-12 text-sm" style={{ color: 'var(--color-text-muted)' }}>暂无消息</p>
            )}
          </div>
        )}
      </div>
    )
  }

  // Session list view
  const columns = [
    { key: 'id', title: 'ID', width: '60px' },
    { key: 'username', title: '用户' },
    { key: 'title', title: '对话标题', render: (s: SessionItem) => (
      <span className="truncate max-w-[200px] block">{s.title || '新对话'}</span>
    )},
    { key: 'message_count', title: '消息数', render: (s: SessionItem) => (
      <span className="font-medium">{s.message_count}</span>
    )},
    { key: 'agents', title: '调用Agent', render: (s: SessionItem) => (
      <div className="flex flex-wrap gap-1">
        {Object.entries(s.agents).map(([agent, count]) => (
          <span key={agent} className="text-[10px] px-1.5 py-0.5 rounded-full" style={{
            background: agentTint[agent] || 'var(--agent-orchestrator-tint)',
            color: agentInk[agent] || 'var(--agent-orchestrator-ink)',
          }}>
            {agentNames[agent] || agent}({count})
          </span>
        ))}
      </div>
    )},
    { key: 'updated_at', title: '最后更新', render: (s: SessionItem) => (
      <span className="text-xs">{s.updated_at ? new Date(s.updated_at).toLocaleString('zh-CN') : '-'}</span>
    )},
    { key: 'actions', title: '操作', render: (s: SessionItem) => (
      <button
        onClick={() => handleViewMessages(s)}
        className="flex items-center gap-1 text-xs px-2 py-1 rounded-md transition-colors"
        style={{ color: 'var(--color-primary)', border: '1px solid var(--color-border)' }}
      >
        查看对话 <ChevronRight size={12} />
      </button>
    )},
  ]

  return (
    <div className="animate-fade-in">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-semibold" style={{ color: 'var(--color-text)' }}>AI 对话管理</h1>
          <p className="text-sm mt-1" style={{ color: 'var(--color-text-secondary)' }}>查看所有用户的 AI 对话记录及智能体调用情况</p>
        </div>
        <div className="flex items-center gap-2 text-sm" style={{ color: 'var(--color-text-muted)' }}>
          <MessageSquare size={16} />
          共 {total} 个对话
        </div>
      </div>

      {loading ? (
        <div className="flex items-center justify-center h-40" style={{ color: 'var(--color-text-muted)' }}>加载中...</div>
      ) : (
        <AdminTable columns={columns} data={sessions} total={total} page={page} pageSize={15} onPageChange={setPage} />
      )}
    </div>
  )
}
