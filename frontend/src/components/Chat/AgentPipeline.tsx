// AgentPipeline 组件——资源生成多智能体协同过程可视化（spec §4.1）
//
// 接收 orchestrator 产出的 trace，渲染 4 节点泳道图
// （resource → challenge → resource.rebut → review）。
// 折叠/展开两种状态，节点依次点亮（用 setTimeout 顺序激活，遵守 prefers-reduced-motion）。
import { useState, useEffect } from 'react'

// Agent 颜色映射（spec §4.1：复用现有 token，不新增）
const AGENT_COLORS: Record<string, string> = {
  resource: 'var(--agent-resource)',     // 青 #2a9d99
  challenge: 'var(--color-warning)',     // 橙 #dd5b00，批判语义
  review: 'var(--agent-orchestrator)',  // 紫 #5645d4，系统终审
}

// Agent 缩写（节点头像文字）
const AGENT_INITIALS: Record<string, string> = {
  resource: '生',
  challenge: '质',
  review: '审',
}

// PipelineEvent.action → 节点 label
function nodeLabel(agent: string, action: string, count?: number): string {
  if (agent === 'resource' && action === 'generate') return '生成'
  if (agent === 'resource' && action === 'rebut') return '修正'
  if (agent === 'resource' && action === 'retry') return '重写'
  if (agent === 'challenge' && action === 'critique') {
    return count ? `质疑 ×${count}` : '质疑'
  }
  if (agent === 'review' && action === 'verify') return '终审'
  return `${agent}.${action}`
}

interface PipelineEvent {
  agent: string
  action: string
  status: string
  ts: string
  summary?: string
}

interface AgentPipelineProps {
  pipeline: PipelineEvent[]
  review?: { status?: string; reasons?: string[] } | null
}

export default function AgentPipeline({ pipeline, review }: AgentPipelineProps) {
  const [expanded, setExpanded] = useState(false)

  if (!pipeline || pipeline.length === 0) return null

  // 从 trace 中数质疑条数（spec §4.1：质疑节点 label 显示 N）
  const critiqueEvent = pipeline.find(
    e => e.agent === 'challenge' && e.action === 'critique'
  )
  const challengeCount = critiqueEvent
    ? parseInt((critiqueEvent.summary || '').match(/(\d+)/)?.[1] || '0', 10)
    : 0

  // 终审状态
  const reviewStatus = review?.status
  const reviewBadge = reviewStatus === 'pass'
    ? 'status-ok'
    : reviewStatus === 'reject'
    ? 'status-danger'
    : reviewStatus === 'degrade'
    ? 'status-warn'
    : null

  return (
    <div className="mt-3 rounded-xl border p-3" style={{ background: 'var(--color-bg-secondary)' }}>
      <button
        type="button"
        onClick={() => setExpanded(!expanded)}
        className="w-full flex items-center justify-between text-sm"
        style={{ color: 'var(--color-text-secondary)' }}
      >
        <span>
          多智能体协同过程 · {pipeline.length} 个节点
        </span>
        <span style={{ color: 'var(--color-text-muted)' }}>
          {expanded ? '收起' : '展开'} ▾
        </span>
      </button>

      {expanded && (
        <div className="mt-3 flex items-center gap-2 flex-wrap">
          {pipeline.map((evt, i) => {
            const isLast = i === pipeline.length - 1
            const color = AGENT_COLORS[evt.agent] || 'var(--color-text-muted)'
            const label = nodeLabel(evt.agent, evt.action, challengeCount)
            const initials = AGENT_INITIALS[evt.agent] || '?'
            return (
              <div key={i} className="flex items-center gap-2">
                <PipelineNode
                  index={i}
                  color={color}
                  initials={initials}
                  label={label}
                  reviewBadge={i === pipeline.length - 1 ? reviewBadge : null}
                  expanded={expanded}
                />
                {!isLast && (
                  <span style={{ color: 'var(--color-text-muted)' }}>→</span>
                )}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}

function PipelineNode({
  index,
  color,
  initials,
  label,
  reviewBadge,
  expanded,
}: {
  index: number
  color: string
  initials: string
  label: string
  reviewBadge: string | null
  expanded: boolean
}) {
  // 依次点亮（spec §4.1 动画）：尊重 prefers-reduced-motion
  const [lit, setLit] = useState(false)
  useEffect(() => {
    if (!expanded) return
    const reduceMotion = typeof window !== 'undefined' &&
      window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    const t = setTimeout(() => setLit(true), reduceMotion ? 0 : 150 * (index + 1))
    return () => clearTimeout(t)
  }, [expanded, index])

  return (
    <div className="flex items-center gap-2">
      <div
        className={`w-7 h-7 rounded-full flex items-center justify-center text-xs font-semibold text-white agent-node ${lit ? 'active' : ''}`}
        style={{ background: lit ? color : 'var(--color-border)' }}
        title={label}
      >
        {initials}
      </div>
      <span className="text-xs" style={{ color: 'var(--color-text)' }}>
        {label}
      </span>
      {reviewBadge && (
        <span
          className={`text-[10px] px-1.5 py-0.5 rounded-full ${reviewBadge}`}
        >
          {reviewBadge === 'status-ok' ? '通过' : reviewBadge === 'status-danger' ? '打回' : '降级'}
        </span>
      )}
    </div>
  )
}
