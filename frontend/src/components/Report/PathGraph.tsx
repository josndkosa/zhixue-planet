import { Route, Sparkles } from 'lucide-react'

export interface PathStep {
  title: string
  description?: string
  estimated_time?: number | string
  completed?: boolean
}

export interface PathGraphProps {
  steps: PathStep[]
}

export default function PathGraph({ steps }: PathGraphProps) {
  if (steps.length === 0) {
    return (
      <div className="text-center py-12">
        <Route size={32} className="mx-auto mb-2 opacity-20" style={{ color: 'var(--color-text-muted)' }} />
        <p className="text-sm" style={{ color: 'var(--color-text-secondary)' }}>
          在对话中生成学习路径后展示
        </p>
      </div>
    )
  }

  // 第一个未完成 = 当前步；之前都视为 completed（路径 JSON 中可能未标）
  let firstIncompleteIdx = steps.findIndex((s) => !s.completed)
  if (firstIncompleteIdx === -1) firstIncompleteIdx = steps.length // 全完成

  const currentStep = firstIncompleteIdx < steps.length ? steps[firstIncompleteIdx] : null

  return (
    <div>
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
            <div key={idx} className="flex items-start gap-3 min-w-0 shrink-0" style={{ width: `${100 / steps.length}%` }}>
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
 background: idx < firstIncompleteIdx ? 'var(--color-success)' : 'var(--color-border)' }}
                  />
                )}
              </div>
              <div className="min-w-0 pb-3">
                <p className="text-xs font-medium truncate" style={{ color: titleColor }}>
                  {step.title}
                </p>
                {step.description && (
                  <p className="text-xs mt-0.5 line-clamp-2" style={{ color: 'var(--color-text-muted)' }}>
                    {step.description}
                  </p>
                )}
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
          className="mt-4 flex items-center gap-2 px-3 py-2 rounded-lg"
          style={{ background: 'var(--color-tint-mint)' }}
        >
          <Sparkles size={14} style={{ color: 'var(--color-success)' }} />
          <span className="text-xs" style={{ color: 'var(--color-text-secondary)' }}>
            下一步：<span style={{ color: 'var(--color-text)', fontWeight: 600 }}>{currentStep.title}</span>
          </span>
        </div>
      )}
    </div>
  )
}