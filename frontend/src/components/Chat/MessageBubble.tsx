import { Bot, User, Copy, Check, BookmarkPlus, Loader2, Lightbulb, ChevronDown } from 'lucide-react'
import { useState } from 'react'
import ReactMarkdown from 'react-markdown'
import ResourceCard from '../Resources/ResourceCard'
import AgentPipeline from './AgentPipeline'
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

// 身份色，用于实底填充
const agentColors: Record<string, string> = {
  orchestrator: 'var(--agent-orchestrator)',
  profile: 'var(--agent-profile)',
  resource: 'var(--agent-resource)',
  path: 'var(--agent-path)',
  tutor: 'var(--agent-tutor)',
  evaluate: 'var(--agent-evaluate)',
}

// 头像内是白色图标而非文字，按 WCAG 1.4.11 取 3:1。
// 六色中仅 path 绿的白色图标为 2.9:1，换深档；其余五色原色已达标，保持不变。
const avatarColors: Record<string, string> = {
  ...agentColors,
  path: 'var(--agent-path-deep)',
}

// 智能体名称是 12px 文字，阈值 4.5:1。原色中蜜桃/青/绿/橙四色仅 2.9~3.8:1，
// 一律走 ink 档：浅色主题用深档、深色主题用亮档，两侧均达标。
const agentTextColors: Record<string, string> = {
  orchestrator: 'var(--agent-orchestrator-ink)',
  profile: 'var(--agent-profile-ink)',
  resource: 'var(--agent-resource-ink)',
  path: 'var(--agent-path-ink)',
  tutor: 'var(--agent-tutor-ink)',
  evaluate: 'var(--agent-evaluate-ink)',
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

  const agentKey = message.agent || 'orchestrator'
  const avatarColor = avatarColors[agentKey]
  const agentTextColor = agentTextColors[agentKey]

  return (
    <div className={`flex items-start gap-3 ${isUser ? 'flex-row-reverse' : ''}`}>
      {/* Avatar */}
      <div
        className="w-8 h-8 rounded-lg flex items-center justify-center shrink-0 text-xs font-bold text-white"
        style={{ background: isUser ? 'var(--color-text)' : avatarColor }}
      >
        {isUser ? <User size={16} /> : <Bot size={16} />}
      </div>

      {/* Content */}
      <div className={`flex-1 max-w-[80%] ${isUser ? 'text-right' : ''}`}>
        {!isUser && (
          <div className="flex items-center gap-2 mb-1">
            <span className="text-xs font-medium" style={{ color: agentTextColor }}>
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
            background: isUser ? 'var(--agent-orchestrator-tint)' : 'var(--color-bg-secondary)',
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
              <div key={index}>
                <ResourceCard resource={resource} />
                {/* P0-6：每个资源卡下方挂协同可视化泳道图（spec §4.2） */}
                {resource.pipeline && resource.pipeline.length > 0 && (
                  <AgentPipeline
                    pipeline={resource.pipeline}
                    review={resource.review ?? null}
                  />
                )}
              </div>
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
                color: hints.length > 0 ? 'var(--agent-evaluate-ink)' : 'var(--color-text-muted)',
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
                  border: '1px solid var(--color-border-light)',
                }}
              >
                <Lightbulb size={14} className="shrink-0 mt-0.5" style={{ color: 'var(--agent-evaluate-ink)' }} />
                <span>{hint}</span>
              </div>
            ))}
            {revealedCount < hints.length && (
              <button
                onClick={() => setRevealedCount(prev => Math.min(prev + 1, hints.length))}
                className="flex items-center gap-1 text-xs px-2 py-1 rounded-md"
                style={{ color: 'var(--agent-evaluate-ink)' }}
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
