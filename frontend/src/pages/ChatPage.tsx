import { useState, useEffect, useCallback } from 'react'
import ChatWindow from '../components/Chat/ChatWindow'
import ResourceCard from '../components/Resources/ResourceCard'
import { useStore } from '../store/useStore'
import { chatAPI } from '../services/api'
import { Brain, Sparkles, PanelLeftClose, PanelLeft, MessageSquarePlus, MessageCircle, Clock, Trash2 } from 'lucide-react'
import { formatRelativeTime } from '../utils/time'

export default function ChatPage() {
  const [sidebarOpen, setSidebarOpen] = useState(true)
  const {
    resources, userId,
    conversations, setConversations,
    currentSessionId, setCurrentSessionId,
    clearMessages, messages, setMessages,
  } = useStore()

  const loadConversations = useCallback(async () => {
    if (!userId) return
    try {
      const res = await chatAPI.getSessions(userId)
      setConversations(res.data.sessions || [])
    } catch (e) { console.warn('加载会话列表失败:', e) }
  }, [userId, setConversations])

  useEffect(() => {
    loadConversations()
  }, [loadConversations])

  // Refresh conversation list when messages change (new conversation created)
  useEffect(() => {
    if (messages.length > 0 && currentSessionId) {
      loadConversations()
    }
  }, [currentSessionId, messages.length, loadConversations])

  const handleNewChat = () => {
    clearMessages()
  }

  const handleSelectSession = async (sessionId: number) => {
    if (!userId) return
    setCurrentSessionId(sessionId)
    try {
      const res = await chatAPI.getHistory(userId, sessionId)
      const historyMessages = (res.data.messages || []).map((m: { id: number; role: string; content: string; created_at: string; agent?: string; extra_data?: any }) => {
        const msg: any = {
          id: String(m.id),
          role: m.role,
          content: m.content,
          timestamp: new Date(m.created_at),
          agent: m.agent,
        }
        if (m.extra_data) {
          if (m.extra_data.resource) msg.resources = [m.extra_data.resource]
          if (m.extra_data.path_data) msg.pathData = m.extra_data.path_data
        }
        return msg
      })
      setMessages(historyMessages)
    } catch (e) { console.warn('加载聊天记录失败:', e) }
  }

  const handleDeleteSession = async (e: React.MouseEvent, sessionId: number) => {
    e.stopPropagation()
    try {
      await chatAPI.deleteSession(sessionId)
      setConversations(conversations.filter(c => c.id !== sessionId))
      if (currentSessionId === sessionId) {
        clearMessages()
      }
    } catch (e) { console.warn('删除会话失败:', e) }
  }

  return (
    <div className="flex h-[calc(100vh-4rem)] relative">
      {/* Sidebar */}
      <div
        className={`border-r border-[var(--color-border)] transition-all duration-300 overflow-hidden flex flex-col
          ${sidebarOpen ? 'w-80' : 'w-0 border-r-0'}`}
        style={{ background: 'var(--color-bg-secondary)' }}
      >
        <div className="flex-1 overflow-y-auto p-4 space-y-5">
          {/* Assistant info */}
          <div className="flex items-center gap-3 px-2 py-3">
            <div className="w-10 h-10 rounded-xl flex items-center justify-center" style={{ background: 'var(--color-tint-lavender)' }}>
              <Brain size={22} style={{ color: 'var(--color-primary)' }} />
            </div>
            <div>
              <h3 className="text-sm font-semibold" style={{ color: 'var(--color-text)' }}>智学助手</h3>
              <div className="flex items-center gap-1.5 text-xs" style={{ color: 'var(--color-text-muted)' }}>
                <span className="w-1.5 h-1.5 rounded-full" style={{ background: 'var(--color-success)' }} />
                multi-agent · online
              </div>
            </div>
          </div>

          {/* New Chat Button */}
          <button
            onClick={handleNewChat}
            className="w-full flex items-center gap-2.5 px-3 py-2.5 rounded-xl text-sm font-medium transition-all duration-200 hover:shadow-sm"
            style={{
              background: currentSessionId === null ? 'var(--color-primary)' : 'var(--color-tint-lavender)',
              color: currentSessionId === null ? '#ffffff' : 'var(--color-primary)',
              border: currentSessionId === null ? 'none' : '1px solid var(--color-border)',
            }}
          >
            <MessageSquarePlus size={16} />
            新建对话
          </button>

          {/* Chat History */}
          {conversations.length > 0 && (
            <div>
              <div className="flex items-center gap-2 mb-3 px-1">
                <Clock size={14} style={{ color: 'var(--color-primary)' }} />
                <h4 className="text-sm font-semibold" style={{ color: 'var(--color-text)' }}>历史对话</h4>
                <span className="text-xs" style={{ color: 'var(--color-text-muted)' }}>{conversations.length}</span>
              </div>
              <div className="space-y-1">
                {conversations.map((conv) => (
                  <button
                    key={conv.id}
                    onClick={() => handleSelectSession(conv.id)}
                    className="w-full flex items-start gap-2.5 px-3 py-2.5 rounded-lg text-left transition-all duration-200 group relative"
                    style={{
                      background: currentSessionId === conv.id ? 'var(--color-tint-lavender)' : 'transparent',
                      border: currentSessionId === conv.id ? '1px solid var(--color-border)' : '1px solid transparent',
                    }}
                  >
                    <MessageCircle size={14} className="mt-0.5 shrink-0" style={{
                      color: currentSessionId === conv.id ? 'var(--color-primary)' : 'var(--color-text-muted)'
                    }} />
                    <div className="flex-1 min-w-0">
                      <p className="text-sm truncate pr-6" style={{
                        color: currentSessionId === conv.id ? 'var(--color-primary)' : 'var(--color-text)',
                        fontWeight: currentSessionId === conv.id ? 500 : 400,
                      }}>
                        {conv.title || '新对话'}
                      </p>
                      <p className="text-xs mt-0.5" style={{ color: 'var(--color-text-muted)' }}>
                        {formatRelativeTime(conv.updated_at)}
                      </p>
                    </div>
                    <button
                      onClick={(e) => handleDeleteSession(e, conv.id)}
                      className="absolute right-2 top-1/2 -translate-y-1/2 opacity-0 group-hover:opacity-100 transition-opacity p-1.5 rounded-md hover:bg-[var(--color-bg-elevated)]"
                      title="删除对话"
                    >
                      <Trash2 size={13} style={{ color: 'var(--color-danger)' }} />
                    </button>
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Resources */}
          {resources.length > 0 && (
            <div>
              <div className="flex items-center gap-2 mb-3 px-1">
                <Sparkles size={16} style={{ color: 'var(--color-primary)' }} />
                <h4 className="text-sm font-semibold" style={{ color: 'var(--color-text)' }}>学习资源</h4>
                <span className="text-xs" style={{ color: 'var(--color-text-muted)' }}>{resources.length}</span>
              </div>
              <div className="space-y-2">
                {resources.slice(-5).map((resource, index) => (
                  <ResourceCard key={index} resource={resource} compact />
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Sidebar footer */}
        <div className="p-3 border-t border-[var(--color-border)]">
          <button
            onClick={() => setSidebarOpen(false)}
            className="flex items-center gap-2 w-full px-3 py-2 rounded-lg text-xs transition-colors"
            style={{ color: 'var(--color-text-muted)' }}
          >
            <PanelLeftClose size={14} />
            收起侧边栏
          </button>
        </div>
      </div>

      {/* Toggle button when closed */}
      {!sidebarOpen && (
        <button
          onClick={() => setSidebarOpen(true)}
          className="absolute left-0 top-1/2 -translate-y-1/2 z-10 w-8 h-16 border border-[var(--color-border)] border-l-0 rounded-r-lg flex items-center justify-center transition-colors hover:bg-[var(--color-bg-elevated)]"
          style={{ background: 'var(--color-bg-secondary)', color: 'var(--color-text-muted)' }}
        >
          <PanelLeft size={16} />
        </button>
      )}

      {/* Main chat */}
      <div className="flex-1 flex flex-col min-w-0">
        <ChatWindow key={currentSessionId ?? 'new'} />
      </div>
    </div>
  )
}
