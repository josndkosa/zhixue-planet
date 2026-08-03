import { useState, useEffect } from 'react'
import { Brain, User, ChevronDown, ChevronUp } from 'lucide-react'
import { Radar, RadarChart, PolarGrid, PolarAngleAxis, PolarRadiusAxis, ResponsiveContainer } from 'recharts'
import { adminAPI } from '../../services/api'

interface DimensionItem {
  type: string; value: string; confidence: number; evidence: string | null
}

interface ProfileItem {
  id: number; user_id: number; username: string; major: string
  summary: string | null; dimensions: DimensionItem[]; updated_at: string
}

const dimensionLabels: Record<string, string> = {
  knowledge_level: '知识水平', cognitive_style: '认知风格',
  learning_preference: '学习偏好', error_patterns: '错误模式',
  learning_pace: '学习节奏', interest_areas: '兴趣领域',
  strength_weakness: '优劣势', motivation_type: '动机类型',
}

export default function ProfilesPage() {
  const [profiles, setProfiles] = useState<ProfileItem[]>([])
  const [loading, setLoading] = useState(true)
  const [expandedId, setExpandedId] = useState<number | null>(null)

  useEffect(() => {
    const load = async () => {
      try {
        const res = await adminAPI.getProfiles()
        setProfiles(res.data.items || [])
      } finally {
        setLoading(false)
      }
    }
    load()
  }, [])

  if (loading) {
    return (
      <div className="flex items-center justify-center h-40" style={{ color: 'var(--color-text-muted)' }}>加载中...</div>
    )
  }

  return (
    <div className="animate-fade-in">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-semibold" style={{ color: 'var(--color-text)' }}>学习画像总览</h1>
          <p className="text-sm mt-1" style={{ color: 'var(--color-text-secondary)' }}>查看所有学生的 AI 学习画像分析结果</p>
        </div>
        <div className="flex items-center gap-2 text-sm" style={{ color: 'var(--color-text-muted)' }}>
          <Brain size={16} />
          共 {profiles.length} 个画像
        </div>
      </div>

      {profiles.length === 0 ? (
        <div className="text-center py-16">
          <Brain size={48} className="mx-auto mb-4 opacity-20" style={{ color: 'var(--color-text-muted)' }} />
          <p style={{ color: 'var(--color-text-secondary)' }}>暂无学习画像数据</p>
          <p className="text-sm mt-1" style={{ color: 'var(--color-text-muted)' }}>学生在对话中触发画像生成后会出现在这里</p>
        </div>
      ) : (
        <div className="space-y-4">
          {profiles.map((profile) => {
            const expanded = expandedId === profile.id
            const radarData = profile.dimensions.map(d => ({
              dimension: dimensionLabels[d.type] || d.type,
              score: Math.round(d.confidence * 100),
            }))

            return (
              <div
                key={profile.id}
                className="rounded-xl border overflow-hidden"
                style={{ background: 'var(--color-bg-secondary)', borderColor: 'var(--color-border)' }}
              >
                {/* Header */}
                <button
                  onClick={() => setExpandedId(expanded ? null : profile.id)}
                  className="w-full flex items-center justify-between px-5 py-4 transition-colors hover:bg-[var(--color-bg)]"
                >
                  <div className="flex items-center gap-4">
                    <div className="w-10 h-10 rounded-lg flex items-center justify-center" style={{ background: 'var(--color-tint-lavender)' }}>
                      <User size={18} style={{ color: 'var(--color-primary)' }} />
                    </div>
                    <div className="text-left">
                      <p className="text-sm font-semibold" style={{ color: 'var(--color-text)' }}>{profile.username}</p>
                      <p className="text-xs" style={{ color: 'var(--color-text-muted)' }}>
                        {profile.major || '未填写专业'} · {profile.dimensions.length} 个维度
                        {profile.updated_at && ` · ${new Date(profile.updated_at).toLocaleDateString('zh-CN')}`}
                      </p>
                    </div>
                  </div>
                  <div className="flex items-center gap-3">
                    {/* Mini radar preview */}
                    {radarData.length >= 3 && !expanded && (
                      <div className="w-16 h-16 hidden sm:block">
                        <ResponsiveContainer width="100%" height="100%">
                          <RadarChart cx="50%" cy="50%" outerRadius="45%" data={radarData}>
                            <PolarGrid stroke="var(--color-border)" />
                            <Radar dataKey="score" stroke="var(--color-primary)" fill="var(--color-primary)" fillOpacity={0.15} />
                          </RadarChart>
                        </ResponsiveContainer>
                      </div>
                    )}
                    {expanded ? <ChevronUp size={16} style={{ color: 'var(--color-text-muted)' }} /> : <ChevronDown size={16} style={{ color: 'var(--color-text-muted)' }} />}
                  </div>
                </button>

                {/* Expanded detail */}
                {expanded && (
                  <div className="px-5 pb-5 border-t" style={{ borderColor: 'var(--color-border)' }}>
                    {/* Summary */}
                    {profile.summary && (
                      <div className="mt-4 px-4 py-3 rounded-lg text-sm" style={{ background: 'var(--color-bg)', color: 'var(--color-text-secondary)' }}>
                        {profile.summary}
                      </div>
                    )}

                    <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mt-4">
                      {/* Radar chart */}
                      {radarData.length >= 3 && (
                        <div className="rounded-xl p-4" style={{ background: 'var(--color-bg)', border: '1px solid var(--color-border)' }}>
                          <h4 className="text-sm font-semibold mb-3" style={{ color: 'var(--color-text)' }}>画像雷达图</h4>
                          <div className="h-56">
                            <ResponsiveContainer width="100%" height="100%">
                              <RadarChart cx="50%" cy="50%" outerRadius="70%" data={radarData}>
                                <PolarGrid stroke="var(--color-border)" />
                                <PolarAngleAxis dataKey="dimension" tick={{ fill: 'var(--color-text-secondary)', fontSize: 10 }} />
                                <PolarRadiusAxis angle={30} domain={[0, 100]} tick={false} />
                                <Radar dataKey="score" stroke="var(--color-primary)" fill="var(--color-primary)" fillOpacity={0.2} />
                              </RadarChart>
                            </ResponsiveContainer>
                          </div>
                        </div>
                      )}

                      {/* Dimension details */}
                      <div className="space-y-3">
                        <h4 className="text-sm font-semibold" style={{ color: 'var(--color-text)' }}>维度详情</h4>
                        {profile.dimensions.map((dim) => (
                          <div key={dim.type} className="rounded-lg p-3" style={{ background: 'var(--color-bg)', border: '1px solid var(--color-border)' }}>
                            <div className="flex items-center justify-between mb-1">
                              <span className="text-xs font-medium" style={{ color: 'var(--color-primary)' }}>
                                {dimensionLabels[dim.type] || dim.type}
                              </span>
                              <span className="text-[10px] px-1.5 py-0.5 rounded-full" style={{
                                background: dim.confidence >= 0.7 ? 'var(--color-tint-mint)' : 'var(--color-tint-peach)',
                                color: dim.confidence >= 0.7 ? 'var(--color-success-text)' : 'var(--color-warning-text)',
                              }}>
                                置信度 {Math.round(dim.confidence * 100)}%
                              </span>
                            </div>
                            <p className="text-sm" style={{ color: 'var(--color-text)' }}>{dim.value}</p>
                            {dim.evidence && (
                              <p className="text-xs mt-1" style={{ color: 'var(--color-text-muted)' }}>依据：{dim.evidence}</p>
                            )}
                          </div>
                        ))}
                      </div>
                    </div>
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
