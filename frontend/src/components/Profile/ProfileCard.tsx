import { Radar, RadarChart, PolarGrid, PolarAngleAxis, PolarRadiusAxis, ResponsiveContainer } from 'recharts'
import { User, Brain, BookOpen, Target, Zap, Clock, Star, TrendingUp } from 'lucide-react'

interface ProfileDimension {
  type: string
  value: string
  confidence: number
  evidence?: string
}

interface ProfileCardProps {
  summary: string
  dimensions: ProfileDimension[]
}

const dimensionLabels: Record<string, string> = {
  knowledge_level: '知识基础',
  cognitive_style: '认知风格',
  learning_preference: '学习偏好',
  error_patterns: '易错点',
  learning_pace: '学习节奏',
  interest_areas: '兴趣方向',
  strength_weakness: '优势与薄弱点',
  motivation_type: '动机类型',
}

const dimensionIcons: Record<string, any> = {
  knowledge_level: BookOpen,
  cognitive_style: Brain,
  learning_preference: Target,
  error_patterns: Zap,
  learning_pace: Clock,
  interest_areas: Star,
  strength_weakness: TrendingUp,
  motivation_type: User,
}

export default function ProfileCard({ summary, dimensions }: ProfileCardProps) {
  const radarData = dimensions.map((dim) => ({
    dimension: dimensionLabels[dim.type] || dim.type,
    score: dim.confidence * 100,
    fullMark: 100,
  }))

  return (
    <div className="card p-6">
      <div className="flex items-center gap-3 mb-5">
        <div className="w-10 h-10 rounded-lg flex items-center justify-center" style={{ background: 'var(--color-tint-lavender)' }}>
          <User size={20} style={{ color: 'var(--color-primary)' }} />
        </div>
        <div>
          <h3 className="text-sm font-semibold" style={{ color: 'var(--color-text)' }}>学习画像</h3>
          <p className="text-xs" style={{ color: 'var(--color-text-muted)' }}>{summary || '正在构建你的学习画像...'}</p>
        </div>
      </div>

      {dimensions.length > 0 ? (
        <>
          {/* Radar chart */}
          <div className="h-56 mb-5">
            <ResponsiveContainer width="100%" height="100%">
              <RadarChart cx="50%" cy="50%" outerRadius="75%" data={radarData}>
                <PolarGrid stroke="var(--color-border-light)" />
                <PolarAngleAxis
                  dataKey="dimension"
                  tick={{ fill: 'var(--color-text-secondary)', fontSize: 11 }}
                />
                <PolarRadiusAxis angle={30} domain={[0, 100]} tick={false} />
                <Radar
                  name="学习特征"
                  dataKey="score"
                  stroke="#5645d4"
                  fill="#5645d4"
                  fillOpacity={0.15}
                />
              </RadarChart>
            </ResponsiveContainer>
          </div>

          {/* Dimension details */}
          <div className="space-y-2">
            {dimensions.map((dim) => {
              const Icon = dimensionIcons[dim.type] || User
              const label = dimensionLabels[dim.type] || dim.type
              return (
                <div
                  key={dim.type}
                  className="flex items-center justify-between p-3 rounded-lg"
                  style={{ background: 'var(--color-bg)', border: '1px solid var(--color-border)' }}
                >
                  <div className="flex items-center gap-3">
                    <div className="w-7 h-7 rounded flex items-center justify-center" style={{ background: 'var(--color-tint-lavender)' }}>
                      <Icon size={14} style={{ color: 'var(--color-primary)' }} />
                    </div>
                    <div>
                      <p className="text-xs font-medium" style={{ color: 'var(--color-text)' }}>{label}</p>
                      <p className="text-xs" style={{ color: 'var(--color-text-muted)' }}>{dim.value}</p>
                    </div>
                  </div>
                  <div className="text-right">
                    <div className="text-xs font-semibold" style={{ color: 'var(--color-primary)' }}>
                      {Math.round(dim.confidence * 100)}%
                    </div>
                    <div className="w-14 h-1 rounded-full mt-1" style={{ background: 'var(--color-border)' }}>
                      <div
                        className="h-full rounded-full transition-all duration-500"
                        style={{ width: `${dim.confidence * 100}%`, background: 'var(--color-primary)' }}
                      />
                    </div>
                  </div>
                </div>
              )
            })}
          </div>
        </>
      ) : (
        <div className="text-center py-8">
          <Brain size={40} className="mx-auto mb-3 opacity-20" style={{ color: 'var(--color-text-muted)' }} />
          <p className="text-sm" style={{ color: 'var(--color-text-secondary)' }}>开始对话，让我了解你的学习特点</p>
          <p className="text-xs mt-1" style={{ color: 'var(--color-text-muted)' }}>我会根据你的回答构建个性化学习画像</p>
        </div>
      )}
    </div>
  )
}
