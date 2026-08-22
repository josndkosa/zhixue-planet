import { Bot, User, Copy, Check, BookmarkPlus, Loader2, Lightbulb } from 'lucide-react'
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
  // Batch 2.2：学生掌握度 ∈ [0,1]，答错场景由外层 page 传入；缺省 0.5
  mastery?: number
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

export default function MessageBubble({ message, mastery }: MessageBubbleProps) {
  const [copied, setCopied] = useState(false)
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const isUser = message.role === 'user'

  // Batch 2.2 Hint state —— 交互式逐层解锁，每层单独请求，不一次性取 3 层
  const [hintList, setHintList] = useState<string[]>([])
  const [maxHintLevel, setMaxHintLevel] = useState(0) // 自适应上限（普通路径固定 3）
  const [hintRationale, setHintRationale] = useState('') // 自适应降维讲解说明
  const [hintAction, setHintAction] = useState<string | null>(null) // advance/consolidate/degrade
  const [hintLoading, setHintLoading] = useState(false)

  const handleHint = async () => {
    if (hintLoading) return
    const nextLevel = hintList.length + 1
    setHintLoading(true)
    try {
      const res = await chatAPI.getHint(message.content, {
        level: nextLevel,
        // mastery 未传（undefined）→ 不发送该字段，后端走中性默认 0.7
        ...(typeof mastery === 'number' ? { mastery } : {}),
      })
      const data = res.data || {}
      const newHints = Array.isArray(data.hints) ? data.hints : []
      // 自适应响应带 mastery/level：cap 取 level；普通按层请求固定 3 层
      const isAdaptive = data.mastery != null
      const cap = isAdaptive
        ? typeof data.level === 'number' ? data.level : newHints.length
        : 3
      // 取本层新提示：自适应可能一次返回多层，按目标层下标取
      let newHint = newHints[nextLevel - 1]
      if (!newHint) newHint = newHints.filter(Boolean).slice(-1)[0] || ''
      if (newHint && newHint !== hintList[hintList.length - 1]) {
        setHintList(prev => [...prev, newHint])
      }
      setMaxHintLevel(prev => Math.max(prev, cap))
      if (isAdaptive && data.rationale) setHintRationale(data.rationale)
      if (isAdaptive && data.action) setHintAction(data.action)
    } catch {
      // 请求失败保持原状，允许重试
    } finally {
      setHintLoading(false)
    }
  }

  const hintUnlocked = hintList.length > 0
  const hintComplete = hintUnlocked && hintList.length >= maxHintLevel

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
                <ResourceCard resource={resource} review={resource.review} debate={resource.debate} />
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
          <div className="flex flex-row-reverse items-center gap-3 mt-1 mr-8">
            <span className="text-xs" style={{ color: 'var(--color-text-muted)' }}>
              {formatTime(message.timestamp)}
            </span>
            <button
              onClick={handleHint}
              disabled={hintLoading || hintComplete}
              className="flex items-center gap-1.5 text-sm px-3 py-1.5 rounded-md transition-colors font-medium"
              style={{
                color: hintUnlocked ? 'var(--agent-evaluate-ink)' : 'var(--color-primary)',
                background: hintUnlocked ? 'var(--color-tint-peach)' : 'var(--color-tint-lavender)',
                border: hintUnlocked
                  ? '1px solid var(--color-warning)'
                  : '1px solid var(--color-primary)30',
                cursor: hintComplete ? 'default' : 'pointer',
                opacity: hintComplete ? 0.7 : 1,
              }}
              onMouseEnter={e => {
                if (hintUnlocked || hintComplete) return
                e.currentTarget.style.background = 'var(--color-tint-peach)'
                e.currentTarget.style.borderColor = 'var(--color-primary)'
              }}
              onMouseLeave={e => {
                if (hintUnlocked || hintComplete) return
                e.currentTarget.style.background = 'var(--color-tint-lavender)'
                e.currentTarget.style.borderColor = 'var(--color-primary)30'
              }}
            >
              {hintLoading ? <Loader2 size={12} className="animate-spin" /> : <Lightbulb size={12} />}
              {!hintUnlocked ? '获取提示'
                : hintComplete ? `提示 (${hintList.length}/${maxHintLevel})`
                : `下一层提示 (${hintList.length + 1}/${maxHintLevel})`}
            </button>
          </div>
        )}

        {hintUnlocked && (
          <div className="mt-2 space-y-2">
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
                className={hintAction === 'degrade' ? 'text-xs px-3 py-2 rounded-md font-medium' : 'text-xs'}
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
    </div>
  )
}
