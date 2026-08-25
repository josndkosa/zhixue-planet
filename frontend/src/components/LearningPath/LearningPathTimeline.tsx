import { CheckCircle, Circle, Clock, FileText, Code, Video, GitBranch, BookOpen } from 'lucide-react'

interface PathStep {
  id: string
  title: string
  description: string
  resourceTypes: string[]
  estimatedTime: string
  completed: boolean
}

interface LearningPathTimelineProps {
  title: string
  description: string
  steps: PathStep[]
  progress: number
  onStepClick?: (stepId: string) => void
}

const resourceIcons: Record<string, any> = {
  document: FileText,
  mind_map: GitBranch,
  exercises: BookOpen,
  video_script: Video,
  code_case: Code,
}

const resourceTypeNames: Record<string, string> = {
  document: '文档',
  mind_map: '思维导图',
  exercises: '练习',
  video_script: '视频',
  code_case: '代码',
}

export default function LearningPathTimeline({
  title,
  description,
  steps,
  progress,
  onStepClick,
}: LearningPathTimelineProps) {
  return (
    <div className="card p-6">
      <div className="mb-6">
        <h3 className="text-xl font-semibold mb-2" style={{ color: 'var(--color-text)' }}>{title}</h3>
        <p className="text-sm" style={{ color: 'var(--color-text-secondary)' }}>{description}</p>

        {/* Progress bar */}
        <div className="mt-4">
          <div className="flex justify-between text-xs mb-2" style={{ color: 'var(--color-text-secondary)' }}>
            <span>学习进度</span>
            <span className="font-medium" style={{ color: '#5645d4' }}>{Math.round(progress)}%</span>
          </div>
          <div className="w-full h-2 rounded-full overflow-hidden" style={{ background: '#e5e3df' }}>
            <div
              className="h-full rounded-full transition-all duration-500"
              style={{ width: `${progress}%`, background: '#5645d4' }}
            />
          </div>
        </div>
      </div>

      {/* Timeline */}
      <div className="space-y-0">
        {steps.map((step, index) => {
          const isLast = index === steps.length - 1

          return (
            <div
              key={step.id}
              className={`relative ${!isLast ? 'pb-6' : ''}`}
              onClick={() => onStepClick?.(step.id)}
            >
              {!isLast && (
                <div
                  className="absolute left-3.5 top-8 w-px h-full"
                  style={{ background: step.completed ? '#d9f3e1' : '#e5e3df' }}
                />
              )}

              <div className="flex items-start gap-4 cursor-pointer group">
                <div className="relative z-10 mt-1">
                  {step.completed ? (
                    <CheckCircle size={20} style={{ color: '#1aae39' }} />
                  ) : (
                    <Circle size={20} style={{ color: '#a4a097' }} />
                  )}
                </div>

                <div
                  className="flex-1 p-4 rounded-xl border transition-all"
                  style={{
                    background: step.completed ? '#d9f3e120' : '#f6f5f4',
                    borderColor: step.completed ? '#d9f3e1' : '#e5e3df',
                  }}
                >
                  <div className="flex items-center justify-between mb-2">
                    <h4 className="text-sm font-semibold" style={{ color: step.completed ? '#1aae39' : 'var(--color-text)' }}>
                      {step.title}
                    </h4>
                    <div className="flex items-center gap-1 text-xs" style={{ color: '#a4a097' }}>
                      <Clock size={12} />
                      {step.estimatedTime}
                    </div>
                  </div>

                  <p className="text-xs mb-3" style={{ color: 'var(--color-text-secondary)' }}>{step.description}</p>

                  <div className="flex flex-wrap gap-1.5">
                    {step.resourceTypes.map((type) => {
                      const Icon = resourceIcons[type] || FileText
                      return (
                        <span
                          key={type}
                          className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-xs"
                          style={{ background: '#e5e3df', color: 'var(--color-text-secondary)' }}
                        >
                          <Icon size={12} />
                          <span>{resourceTypeNames[type] || type}</span>
                        </span>
                      )
                    })}
                  </div>
                </div>
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
