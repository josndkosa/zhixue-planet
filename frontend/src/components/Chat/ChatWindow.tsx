import { useState, useRef, useEffect } from 'react'
import { Send, Loader2, Bot, Sparkles, CheckCircle, Lightbulb, Database } from 'lucide-react'
import { useStore } from '../../store/useStore'
import { chatAPI, learningAPI } from '../../services/api'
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
  // Batch 2.2 + Round 1 SSOT：优先从后端数据库读取最近一次考试 mastery（0-1），失败回退 localStorage
  const userId = useStore((s) => s.userId)
  const [mastery, setMastery] = useState<number | null>(() => getRecentMastery(userId))

  useEffect(() => {
    if (!userId) {
      setMastery(null)
      return
    }
    let active = true
    learningAPI.getActivitySummary()
      .then((res) => {
        if (!active) return
        const m = res.data?.recent_mastery
        setMastery(typeof m === 'number' ? m : null)
      })
      .catch(() => {
        if (!active) return
        setMastery(getRecentMastery(userId))
      })
    return () => { active = false }
  }, [userId])

  // 提示 hint state —— 对话中间独立渲染（不在消息气泡内）
  const [hintList, setHintList] = useState<string[]>([])
  const [maxHintLevel, setMaxHintLevel] = useState(0)
  const [hintRationale, setHintRationale] = useState('')
  const [hintAction, setHintAction] = useState<string | null>(null)
  const [hintLoading, setHintLoading] = useState(false)

  // Round 4：多领域知识库切换器（拉取已发布领域并透传 context.domain_id）
  const [domains, setDomains] = useState<Array<{ domain_id: string; course_name: string; total_chapters: number }>>([])
  const [selectedDomain, setSelectedDomain] = useState<string>('')

  useEffect(() => {
    let active = true
    learningAPI.getDomains()
      .then((res) => {
        if (!active) return
        setDomains(Array.isArray(res.data?.items) ? res.data.items : [])
      })
      .catch(() => { /* 静默回退全部领域 */ })
    return () => { active = false }
  }, [])

  // 最近一条用户提问（hint 触发对象）
  const lastUserQuestion = [...messages].reverse().find((m) => m.role === 'user')?.content || ''
  const hintUnlocked = hintList.length > 0
  const hintComplete = hintUnlocked && hintList.length >= maxHintLevel
  const showHintArea = lastUserQuestion.length > 0  // 只在有用户提问时显示

  const handleHint = async () => {
    if (hintLoading || !lastUserQuestion) return
    const nextLevel = hintList.length + 1
    setHintLoading(true)
    try {
      const res = await chatAPI.getHint(lastUserQuestion, {
        level: nextLevel,
        ...(typeof mastery === 'number' ? { mastery } : {}),
        ...(selectedDomain ? { domain_id: selectedDomain } : {}),
      })
      const data = res.data || {}
      const newHints = Array.isArray(data.hints) ? data.hints : []
      const isAdaptive = data.mastery != null
      const cap = isAdaptive
        ? typeof data.level === 'number' ? data.level : newHints.length
        : 3
      const newHint = newHints[nextLevel - 1] || newHints.filter(Boolean).slice(-1)[0] || ''
      if (newHint && newHint !== hintList[hintList.length - 1]) {
        setHintList((prev) => [...prev, newHint])
      }
      setMaxHintLevel((prev) => Math.max(prev, cap))
      if (isAdaptive && data.rationale) setHintRationale(data.rationale)
      if (isAdaptive && data.action) setHintAction(data.action)
    } catch {
      // 静默
    } finally {
      setHintLoading(false)
    }
  }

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
      let liveSteps: any[] = []
      let revoked = false

      for await (const data of chatAPI.sendMessageStream(
        currentInput,
        currentSessionId ?? undefined,
        selectedDomain ? { domain_id: selectedDomain } : undefined
      )) {
        if (data.type === 'session') {
          setCurrentSessionId(data.session_id)
        } else if (data.type === 'pipeline_step' && data.step) {
          liveSteps = [...liveSteps, data.step]
          if (firstChunk) {
            addMessage({
              id: assistantId,
              role: 'assistant',
              content: '',
              timestamp: new Date(),
              agent: data.step.agent || 'resource',
              pipelineLive: liveSteps,
            })
            firstChunk = false
          } else {
            useStore.setState((state) => ({
              messages: state.messages.map(m =>
                m.id === assistantId ? { ...m, pipelineLive: liveSteps } : m
              )
            }))
          }
        } else if (data.type === 'revoke') {
          // 前瞻安全流式撤回：立即清空并覆写当前气泡为系统安全提示
          revoked = true
          accumulatedContent = data.content || '该问题涉及的内容超出了课程辅导范围，我无法回答。'
          if (firstChunk) {
            addMessage({
              id: assistantId,
              role: 'assistant',
              content: accumulatedContent,
              timestamp: new Date(),
              agent: 'system',
              safetyRevoked: true,
            })
            firstChunk = false
          } else {
            useStore.setState((state) => ({
              messages: state.messages.map(m =>
                m.id === assistantId
                  ? { ...m, content: accumulatedContent, agent: 'system', safetyRevoked: true }
                  : m
              )
            }))
          }
        } else if (data.type === 'chunk') {
          if (revoked) continue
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
          updateMessageContent(assistantId, accumulatedContent)
        } else if (data.type === 'message') {
          if (revoked) continue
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
          useStore.setState((state) => ({
            messages: state.messages.map(m =>
              m.id === assistantId
                ? { ...m, content: accumulatedContent, agent: data.agent || m.agent }
                : m
            )
          }))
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

      // 如果收到了资源数据，更新message并清除 live 占位态
      if (resourceData) {
        useStore.setState((state) => ({
          messages: state.messages.map(m =>
            m.id === assistantId ? { ...m, resources: [resourceData], pipelineLive: undefined } : m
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
                    border: '1px solid var(--color-border-light)',
                    color: 'var(--color-text-secondary)',
                  }}
                  onMouseEnter={(e) => {
                    e.currentTarget.style.borderColor = 'var(--color-primary)'
                    e.currentTarget.style.color = 'var(--color-primary)'
                  }}
                  onMouseLeave={(e) => {
                    e.currentTarget.style.borderColor = 'var(--color-border-light)'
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
            <MessageBubble message={msg} />
          </div>
        ))}

        {isTyping && (
          <div className="flex items-start gap-3">
            <div className="w-8 h-8 rounded-lg flex items-center justify-center" style={{ background: 'var(--color-tint-lavender)' }}>
              <Bot size={16} style={{ color: 'var(--color-primary)' }} />
            </div>
            <div className="rounded-[18px] px-4 py-3" style={{ background: 'var(--color-bg-secondary)' }}>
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

        {/* 获取提示——独立渲染在对话中间，水平居中 */}
        {showHintArea && (
          <div className="flex flex-col items-center gap-2 mt-3">
            <button
              onClick={handleHint}
              disabled={hintLoading || hintComplete}
              className="flex items-center gap-1.5 text-sm px-4 py-2 rounded-md transition-colors font-medium"
              style={{
                color: hintUnlocked ? 'var(--agent-evaluate-ink)' : 'var(--color-primary)',
                background: hintUnlocked ? 'var(--color-tint-peach)' : 'var(--color-tint-lavender)',
                border: hintUnlocked
                  ? '1px solid var(--color-warning)'
                  : '1px solid var(--color-primary)30',
                cursor: hintComplete ? 'default' : 'pointer',
                opacity: hintComplete ? 0.7 : 1,
              }}
              onMouseEnter={(e) => {
                if (hintUnlocked || hintComplete) return
                e.currentTarget.style.background = 'var(--color-tint-peach)'
                e.currentTarget.style.borderColor = 'var(--color-primary)'
              }}
              onMouseLeave={(e) => {
                if (hintUnlocked || hintComplete) return
                e.currentTarget.style.background = 'var(--color-tint-lavender)'
                e.currentTarget.style.borderColor = 'var(--color-primary)30'
              }}
            >
              {hintLoading ? <Loader2 size={14} className="animate-spin" /> : <Lightbulb size={14} />}
              {!hintUnlocked ? '获取提示'
                : hintComplete ? `提示 (${hintList.length}/${maxHintLevel})`
                : `下一层提示 (${hintList.length + 1}/${maxHintLevel})`}
            </button>
            {hintUnlocked && (
              <div className="w-full max-w-2xl space-y-2 mt-2">
                {hintList.map((hint, i) => (
                  <div
                    key={i}
                    className="flex items-start gap-2 px-3 py-2 rounded-lg text-sm"
                    style={{
                      background: 'var(--color-tint-peach)',
                      color: 'var(--color-text)',
                      border: '1px solid var(--color-border-light)',
                    }}
                  >
                    <Lightbulb size={14} className="shrink-0 mt-0.5" style={{ color: 'var(--agent-evaluate-ink)' }} />
                    <span>{hint}</span>
                  </div>
                ))}
                {hintRationale && (
                  <p
                    className={hintAction === 'degrade' ? 'text-xs px-3 py-2 rounded-md font-medium text-center' : 'text-xs text-center'}
                    style={{
                      color: hintAction === 'degrade' ? 'var(--color-warning-text)' : 'var(--color-text-muted)',
                      background: hintAction === 'degrade' ? 'var(--color-tint-peach)' : 'transparent',
                      border: hintAction === 'degrade' ? '1px solid var(--color-warning)' : 'none',
                    }}
                  >
                    {hintRationale}
                  </p>
                )}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Input */}
      <div className="border-t border-[var(--color-border)] p-4" style={{ background: 'var(--color-bg-secondary)' }}>
        <div className="max-w-3xl mx-auto mb-2 flex items-center justify-between gap-2">
          <div className="inline-flex items-center gap-1.5 text-xs" style={{ color: 'var(--color-text-secondary)' }}>
            <Database size={13} style={{ color: 'var(--color-primary)' }} />
            <span>当前学习领域：</span>
            <select
              value={selectedDomain}
              onChange={(e) => setSelectedDomain(e.target.value)}
              aria-label="当前学习领域"
              className="rounded-lg px-2 py-1 text-xs border focus:outline-none"
              style={{
                background: 'var(--color-bg)',
                borderColor: 'var(--color-border-light)',
                color: 'var(--color-text)',
              }}
            >
              <option value="">全部已发布领域</option>
              {domains.map((d) => (
                <option key={d.domain_id} value={d.domain_id}>
                  {d.course_name}（{d.total_chapters}章）
                </option>
              ))}
            </select>
          </div>
          {selectedDomain && (
            <span className="text-[11px]" style={{ color: 'var(--color-text-muted)' }}>
              检索与资源生成将仅基于所选领域
            </span>
          )}
        </div>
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
                border: '1px solid var(--color-border-light)',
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
