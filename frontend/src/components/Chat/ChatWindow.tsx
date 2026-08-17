import { useState, useRef, useEffect } from 'react'
import { Send, Loader2, Bot, Sparkles, CheckCircle } from 'lucide-react'
import { useStore } from '../../store/useStore'
import { chatAPI } from '../../services/api'
import MessageBubble from './MessageBubble'
import { getRecentMastery } from '../../utils/examHistory'

interface PathData {
  title: string
  description?: string
  steps: any[]
}

const suggestions = [
  '我想学习人工智能',
  '帮我生成学习画像',
  '规划我的学习路径',
  '解释什么是机器学习',
]

export default function ChatWindow() {
  const [input, setInput] = useState('')
  const [profileNotice, setProfileNotice] = useState(false)
  const messagesEndRef = useRef<HTMLDivElement>(null)
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const { messages, isTyping, addMessage, updateMessageContent, setIsTyping, currentSessionId, setCurrentSessionId } = useStore()
  // Batch 2.2 接线：最近一次考试的 mastery（0-1）；无考试历史为 null
  const userId = useStore((s) => s.userId)
  const mastery = getRecentMastery(userId)

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }

  useEffect(() => {
    scrollToBottom()
  }, [messages])

  // Auto-resize textarea
  useEffect(() => {
    const el = textareaRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = Math.min(el.scrollHeight, 120) + 'px'
  }, [input])

  const handleSend = async () => {
    if (!input.trim() || isTyping) return

    const userMessage = {
      id: Date.now().toString(),
      role: 'user' as const,
      content: input,
      timestamp: new Date(),
    }

    addMessage(userMessage)
    const currentInput = input
    setInput('')
    setIsTyping(true)

    try {
      const assistantId = (Date.now() + 1).toString()
      let firstChunk = true
      let accumulatedContent = ''
      let pathData: PathData | undefined
      let resourceData: any = undefined

      for await (const data of chatAPI.sendMessageStream(currentInput, currentSessionId ?? undefined)) {
        if (data.type === 'session') {
          setCurrentSessionId(data.session_id)
        } else if (data.type === 'chunk') {
          if (firstChunk) {
            addMessage({
              id: assistantId,
              role: 'assistant',
              content: '',
              timestamp: new Date(),
              agent: 'orchestrator',
            })
            firstChunk = false
          }
          accumulatedContent += data.content || ''
          updateMessageContent(assistantId, accumulatedContent)
        } else if (data.type === 'message') {
          if (firstChunk) {
            addMessage({
              id: assistantId,
              role: 'assistant',
              content: '',
              timestamp: new Date(),
              agent: data.agent || 'orchestrator',
            })
            firstChunk = false
          }
          accumulatedContent += data.content || ''
          if (data.path_data) {
            pathData = data.path_data
          }
          if (data.resource) {
            resourceData = data.resource
          }
          if (data.profile_updated) {
            setProfileNotice(true)
            setTimeout(() => setProfileNotice(false), 4000)
          }
          updateMessageContent(assistantId, accumulatedContent)
        }
      }

      // 如果收到了结构化的路径数据，更新message
      if (pathData) {
        useStore.setState((state) => ({
          messages: state.messages.map(m =>
            m.id === assistantId ? { ...m, pathData } : m
          )
        }))
      }

      // 如果收到了资源数据，更新message
      if (resourceData) {
        useStore.setState((state) => ({
          messages: state.messages.map(m =>
            m.id === assistantId ? { ...m, resources: [resourceData] } : m
          )
        }))
      }
    } catch {
      addMessage({
        id: (Date.now() + 1).toString(),
        role: 'assistant',
        content: '抱歉，处理消息时出现错误，请稍后重试。',
        timestamp: new Date(),
      })
    } finally {
      setIsTyping(false)
    }
  }

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    }
  }

  return (
    <div className="flex flex-col h-full" style={{ background: 'var(--color-bg)' }}>
      {/* Messages */}
      <div className="flex-1 overflow-y-auto px-4 py-6 space-y-5">
        {messages.length === 0 && (
          <div className="flex flex-col items-center justify-center h-full text-center px-4">
            <div className="w-16 h-16 rounded-2xl flex items-center justify-center mb-5" style={{ background: 'var(--color-tint-lavender)' }}>
              <Bot size={32} style={{ color: 'var(--color-primary)' }} />
            </div>
            <h2 className="text-xl font-semibold mb-2" style={{ color: 'var(--color-text)' }}>欢迎来到智学星球</h2>
            <p className="text-sm max-w-md mb-8" style={{ color: 'var(--color-text-secondary)' }}>
              我是你的AI学习助手，可以帮助你构建学习画像、生成学习资源、规划学习路径。
              试着告诉我你想学什么吧！
            </p>

            <div className="grid grid-cols-2 gap-2 max-w-md">
              {suggestions.map((s) => (
                <button
                  key={s}
                  onClick={() => setInput(s)}
                  className="text-left px-4 py-3 rounded-xl text-sm transition-all duration-200"
                  style={{
                    background: 'var(--color-bg-secondary)',
                    border: '1px solid var(--color-border)',
                    color: 'var(--color-text-secondary)',
                  }}
                  onMouseEnter={(e) => {
                    e.currentTarget.style.borderColor = 'var(--color-primary)'
                    e.currentTarget.style.color = 'var(--color-primary)'
                  }}
                  onMouseLeave={(e) => {
                    e.currentTarget.style.borderColor = 'var(--color-border)'
                    e.currentTarget.style.color = 'var(--color-text-secondary)'
                  }}
                >
                  <Sparkles size={14} className="inline mr-2" style={{ color: 'var(--color-primary)' }} />
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((msg, i) => (
          <div key={msg.id} className={i === messages.length - 1 ? 'chat-msg-enter' : ''}>
            <MessageBubble message={msg} mastery={mastery ?? undefined} />
          </div>
        ))}

        {isTyping && (
          <div className="flex items-start gap-3">
            <div className="w-8 h-8 rounded-lg flex items-center justify-center" style={{ background: 'var(--color-tint-lavender)' }}>
              <Bot size={16} style={{ color: 'var(--color-primary)' }} />
            </div>
            <div className="rounded-xl px-4 py-3 border border-[var(--color-border)]" style={{ background: 'var(--color-bg-secondary)' }}>
              <div className="flex gap-1.5">
                <span className="w-2 h-2 rounded-full animate-pulse agent-node" />
                <span className="w-2 h-2 rounded-full animate-pulse agent-node" style={{ animationDelay: '150ms' }} />
                <span className="w-2 h-2 rounded-full animate-pulse agent-node" style={{ animationDelay: '300ms' }} />
              </div>
            </div>
          </div>
        )}

        {profileNotice && (
          <div className="flex items-center gap-2 px-4 py-2.5 rounded-xl text-sm animate-pulse" style={{ background: 'var(--color-tint-mint)', color: 'var(--color-success)' }}>
            <CheckCircle size={16} />
            学习画像已更新，可在个人中心查看
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      {/* Input */}
      <div className="border-t border-[var(--color-border)] p-4" style={{ background: 'var(--color-bg-secondary)' }}>
        <div className="flex items-end gap-3 max-w-3xl mx-auto">
          <div className="flex-1 relative">
            <textarea
              ref={textareaRef}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="输入你的问题... (Enter 发送，Shift+Enter 换行)"
              rows={1}
              className="w-full rounded-xl px-4 py-3 pr-12 text-sm resize-none transition-all focus:outline-none"
              style={{
                background: 'var(--color-bg)',
                border: '1px solid var(--color-border)',
                color: 'var(--color-text)',
                minHeight: 48,
                maxHeight: 120,
              }}
              onFocus={(e) => {
                e.target.style.borderColor = 'var(--color-primary)'
                e.target.style.boxShadow = '0 0 0 3px rgba(86, 69, 212, 0.1)'
              }}
              onBlur={(e) => {
                e.target.style.borderColor = 'var(--color-border)'
                e.target.style.boxShadow = 'none'
              }}
            />
          </div>
          <button
            onClick={handleSend}
            disabled={!input.trim() || isTyping}
            className="btn-primary btn-send p-3 rounded-xl disabled:opacity-50 disabled:cursor-not-allowed shrink-0"
          >
            {isTyping ? (
              <Loader2 size={20} className="animate-spin" />
            ) : (
              <Send size={20} />
            )}
          </button>
        </div>
      </div>
    </div>
  )
}
