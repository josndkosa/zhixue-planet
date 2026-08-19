import { Route, Sparkles, CheckCircle2 } from 'lucide-react'
import { Link } from 'react-router-dom'

export interface PathStep {
  id?: string
  title: string
  description?: string
  estimated_time?: number | string
  completed?: boolean
}

export interface PathData {
  id: number
  title: string
  steps: PathStep[]
  progress: number
  status?: string
}

export interface PathGraphProps {
  paths: PathData[]
}

function SinglePath({ path }: { path: PathData }) {
  const steps = path.steps || []
  let firstIncompleteIdx = steps.findIndex((s) => !s.completed)
  if (firstIncompleteIdx === -1) firstIncompleteIdx = steps.length

  const currentStep = firstIncompleteIdx < steps.length ? steps[firstIncompleteIdx] : null
  const progressPct = Math.round(path.progress || 0)

  return (
    <div
      className="rounded-lg p-4 mb-3"
      style={{ background: 'var(--color-bg)', border: '1px solid var(--color-border)' }}
    >
      <div className="flex items-center justify-between mb-2">
        <p className="text-sm font-medium truncate flex-1" style={{ color: 'var(--color-text)' }}>
          {path.title || '学习路径'}
        </p>
        <span
          className="text-xs px-2 py-0.5 rounded-full shrink-0 ml-2"
          style={{ background: 'var(--color-tint-lavender)', color: 'var(--color-primary)' }}
        >
          {progressPct}%
        </span>
      </div>
      <div className="flex items-center gap-2 mb-2">
        <div className="flex-1 h-1.5 rounded-full" style={{ background: 'var(--color-border)' }}>
          <div
            className="h-full rounded-full transition-all"
            style={{ width: `${progressPct}%`, background: 'var(--color-success)' }}
          />
        </div>
        {progressPct >= 100 && (
          <span className="text-xs px-2 py-0.5 rounded-full font-medium shrink-0"
            style={{ background: 'var(--color-tint-mint)', color: 'var(--color-success)' }}>
            已完成 ✓
          </span>
        )}
      </div>
      <div className="flex items-start gap-3 overflow-x-auto pb-2">
        {steps.map((step, idx) => {
          const isCurrent = idx === firstIncompleteIdx
          const isDone = step.completed === true
          const isFuture = idx > firstIncompleteIdx
          const dotColor = isDone
            ? 'var(--color-success)'
            : isCurrent
            ? 'var(--color-chart-1)'
            : 'var(--color-border)'
          const titleColor = isFuture ? 'var(--color-text-muted)' : 'var(--color-text)'
          return (
            <div
              key={idx}
              className="flex items-start gap-3 min-w-0 shrink-0"
              style={{ width: `${100 / steps.length}%` }}
            >
              <div className="flex flex-col items-center gap-1 shrink-0">
                <div
                  className={`w-7 h-7 rounded-full flex items-center justify-center text-xs font-semibold text-white agent-node ${isCurrent ? 'active' : ''}`}
                  style={{ background: dotColor }}
                >
                  {idx + 1}
                </div>
                {idx < steps.length - 1 && (
                  <div
                    className="w-0.5 flex-1 min-h-[2rem]"
                    style={{
                      background: idx < firstIncompleteIdx ? 'var(--color-success)' : 'var(--color-border)',
                    }}
                  />
                )}
              </div>
              <div className="min-w-0 pb-3">
                <p className="text-xs font-medium truncate" style={{ color: titleColor }}>
                  {step.title}
                </p>
                {step.estimated_time && (
                  <p className="text-xs mt-0.5" style={{ color: 'var(--color-text-muted)' }}>
                    ⏱ {step.estimated_time}
                  </p>
                )}
              </div>
            </div>
          )
        })}
      </div>
      {currentStep && (
        <div
          className="mt-3 flex items-center gap-2 px-3 py-2 rounded-lg"
          style={{ background: 'var(--color-tint-mint)' }}
        >
          <Sparkles size={14} style={{ color: 'var(--color-success)' }} />
          <span className="text-xs" style={{ color: 'var(--color-text-secondary)' }}>
            下一步：
            <span style={{ color: 'var(--color-text)', fontWeight: 600 }}>{currentStep.title}</span>
          </span>
        </div>
      )}
    </div>
  )
}

export default function PathGraph({ paths }: PathGraphProps) {
  if (!paths || paths.length === 0) {
    return (
      <div className="text-center py-12">
        <Route size={32} className="mx-auto mb-2 opacity-20" style={{ color: 'var(--color-text-muted)' }} />
        <p className="text-sm mb-3" style={{ color: 'var(--color-text-secondary)' }}>
          在对话中生成学习路径后展示
        </p>
        <Link
          to="/chat"
          className="inline-flex items-center gap-1 text-xs px-3 py-1.5 rounded-lg"
          style={{ background: 'var(--color-tint-lavender)', color: 'var(--color-primary)' }}
        >
          去对话生成学习路径 →
        </Link>
      </div>
    )
  }

  return (
    <div>
      <div className="flex items-center gap-2 mb-3">
        <CheckCircle2 size={14} style={{ color: 'var(--color-success)' }} />
        <span className="text-xs" style={{ color: 'var(--color-text-secondary)' }}>
          共 {paths.length} 条路径
        </span>
      </div>
      {paths.map((p) => (
        <SinglePath key={p.id} path={p} />
      ))}
    </div>
  )
}