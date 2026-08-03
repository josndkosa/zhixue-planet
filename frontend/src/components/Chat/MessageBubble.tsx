import { Bot, User, Copy, Check, BookmarkPlus, Loader2, Lightbulb, ChevronDown } from 'lucide-react'
import { useState } from 'react'
import ReactMarkdown from 'react-markdown'
import ResourceCard from '../Resources/ResourceCard'
import { learningAPI, chatAPI } from '../../services/api'

interface PathData {
  title: string
  description?: string
  steps: any[]
}

interface Message {
  id: string
  role: 'user' | 'assistant' | 'system'
  content: string
  timestamp: Date
  agent?: string
  resources?: any[]
  pathData?: PathData
}

interface MessageBubbleProps {
  message: Message
}

const agentNames: Record<string, string> = {
  orchestrator: '智能助手',
  profile: '画像分析师',
  resource: '资源生成师',
  path: '路径规划师',
  tutor: '智能导师',
  evaluate: '评估分析师',
}

const agentColors: Record<string, string> = {
  orchestrator: '#5645d4',
  profile: '#cc785c',
  resource: '#2a9d99',
  path: '#1aae39',
  tutor: '#e03131',
  evaluate: '#dd5b00',
}

export default function MessageBubble({ message }: MessageBubbleProps) {
  const [copied, setCopied] = useState(false)
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const isUser = message.role === 'user'

  // Hint state
  const [hints, setHints] = useState<string[]>([])
  const [hintLoading, setHintLoading] = useState(false)
  const [revealedCount, setRevealedCount] = useState(0)

  const handleHint = async () => {
    if (hints.length > 0) {
      // Already have hints, reveal next one
      setRevealedCount(prev => Math.min(prev + 1, hints.length))
      return
    }
    setHintLoading(true)
    try {
      const res = await chatAPI.getHint(message.content)
      const hintList = res.data?.hints || []
      setHints(hintList)
      setRevealedCount(1)
    } catch {} finally {
      setHintLoading(false)
    }
  }

  const handleCopy = async () => {
    await navigator.clipboard.writeText(message.content)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  const handleSavePath = async () => {
    if (!message.pathData || saving || saved) return
    setSaving(true)
    try {
      await learningAPI.savePath(message.pathData)
      setSaved(true)
    } catch {
      alert('保存失败，请重试')
    } finally {
      setSaving(false)
    }
  }

  const formatTime = (date: Date) => {
    return new Date(date).toLocaleTimeString('zh-CN', {
      hour: '2-digit',
      minute: '2-digit',
    })
  }

  const agentColor = agentColors[message.agent || 'orchestrator']

  return (
    <div className={`flex items-start gap-3 ${isUser ? 'flex-row-reverse' : ''}`}>
      {/* Avatar */}
      <div
        className="w-8 h-8 rounded-lg flex items-center justify-center shrink-0 text-xs font-bold text-white"
        style={{ background: isUser ? 'var(--color-text)' : agentColor }}
      >
        {isUser ? <User size={16} /> : <Bot size={16} />}
      </div>

      {/* Content */}
      <div className={`flex-1 max-w-[80%] ${isUser ? 'text-right' : ''}`}>
        {!isUser && (
          <div className="flex items-center gap-2 mb-1">
            <span className="text-xs font-medium" style={{ color: agentColor }}>
              {agentNames[message.agent || 'orchestrator']}
            </span>
            <span className="text-xs" style={{ color: 'var(--color-text-muted)' }}>
              {formatTime(message.timestamp)}
            </span>
          </div>
        )}

        <div
          className={`relative group px-4 py-3 rounded-xl text-sm leading-relaxed ${
            isUser ? 'inline-block text-left' : ''
          }`}
          style={{
            background: isUser ? 'var(--color-tint-lavender)' : 'var(--color-bg-secondary)',
            color: 'var(--color-text)',
            border: isUser ? 'none' : '1px solid var(--color-border)',
          }}
        >
          <ReactMarkdown>{message.content}</ReactMarkdown>

          <button
            onClick={handleCopy}
            className="absolute top-2 right-2 opacity-0 group-hover:opacity-100 transition-opacity p-1 rounded"
            style={{ color: 'var(--color-text-muted)' }}
          >
            {copied ? <Check size={14} /> : <Copy size={14} />}
          </button>
        </div>

        {message.resources && message.resources.length > 0 && (
          <div className="mt-3 space-y-2">
            {message.resources.map((resource, index) => (
              <ResourceCard key={index} resource={resource} />
            ))}
          </div>
        )}

        {message.pathData && !isUser && (
          <div className="mt-3">
            <button
              onClick={handleSavePath}
              disabled={saving || saved}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-all disabled:opacity-60"
              style={{
                background: saved ? 'var(--color-tint-mint)' : 'var(--color-tint-lavender)',
                color: saved ? 'var(--color-success)' : 'var(--color-primary)',
                border: `1px solid ${saved ? 'var(--color-success)' : 'var(--color-primary)'}20`,
              }}
            >
              {saving ? (
                <Loader2 size={14} className="animate-spin" />
              ) : saved ? (
                <Check size={14} />
              ) : (
                <BookmarkPlus size={14} />
              )}
              {saving ? '保存中...' : saved ? '已保存到学习规划' : '保存到学习规划'}
            </button>
          </div>
        )}

        {isUser && (
          <div className="flex items-center gap-3 mt-1">
            <span className="text-xs" style={{ color: 'var(--color-text-muted)' }}>
              {formatTime(message.timestamp)}
            </span>
            <button
              onClick={handleHint}
              disabled={hintLoading}
              className="flex items-center gap-1 text-xs px-2 py-1 rounded-md transition-colors"
              style={{
                color: hints.length > 0 ? '#dd5b00' : 'var(--color-text-muted)',
                background: hints.length > 0 ? 'var(--color-tint-peach)' : 'transparent',
              }}
              onMouseEnter={e => { if (!hints.length) e.currentTarget.style.background = 'var(--color-tint-peach)' }}
              onMouseLeave={e => { if (!hints.length) e.currentTarget.style.background = 'transparent' }}
            >
              {hintLoading ? <Loader2 size={12} className="animate-spin" /> : <Lightbulb size={12} />}
              {hints.length > 0 ? `提示 (${revealedCount}/${hints.length})` : '获取提示'}
            </button>
          </div>
        )}

        {hints.length > 0 && revealedCount > 0 && (
          <div className="mt-2 space-y-2">
            {hints.slice(0, revealedCount).map((hint, i) => (
              <div
                key={i}
                className="flex items-start gap-2 px-3 py-2 rounded-lg text-sm"
                style={{
                  background: 'var(--color-tint-peach)',
                  color: 'var(--color-text)',
                  border: '1px solid #dd5b0020',
                }}
              >
                <Lightbulb size={14} className="shrink-0 mt-0.5" style={{ color: '#dd5b00' }} />
                <span>{hint}</span>
              </div>
            ))}
            {revealedCount < hints.length && (
              <button
                onClick={() => setRevealedCount(prev => Math.min(prev + 1, hints.length))}
                className="flex items-center gap-1 text-xs px-2 py-1 rounded-md"
                style={{ color: '#dd5b00' }}
              >
                <ChevronDown size={12} />
                查看下一层提示
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
