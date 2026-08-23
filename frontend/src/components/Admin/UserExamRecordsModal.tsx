import { useEffect, useState } from 'react'
import { BarChart3 } from 'lucide-react'
import { Radar, RadarChart, PolarGrid, PolarAngleAxis, PolarRadiusAxis, ResponsiveContainer, AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip } from 'recharts'
import { adminAPI } from '../../services/api'
import AdminModal from './AdminModal'

interface ExamRecordItem {
  id: string; timestamp: number; difficulty: string; courses: string[]
  total_questions: number; correct_count: number; exam_score: number
  posture_score: number; composite_score: number
  dimension_scores: Record<string, { correct: number; total: number }>
}

interface UserItem {
  id: number
  username: string
}

interface Props {
  user: UserItem | null
  onClose: () => void
}

export default function UserExamRecordsModal({ user, onClose }: Props) {
  const [records, setRecords] = useState<ExamRecordItem[]>([])
  const [loading, setLoading] = useState(false)
  const [selectedIdx, setSelectedIdx] = useState(0)

  useEffect(() => {
    if (!user) return
    setLoading(true)
    setSelectedIdx(0)
    adminAPI.getUserExamRecords(user.id)
      .then((res) => setRecords(res.data.records || []))
      .catch(() => setRecords([]))
      .finally(() => setLoading(false))
  }, [user])

  return (
    <AdminModal open={!!user} onClose={onClose} title={`考试记录 - ${user?.username}`}>
      {loading ? (
        <div className="flex items-center justify-center h-40" style={{ color: 'var(--color-text-muted)' }}>加载中...</div>
      ) : records.length === 0 ? (
        <div className="text-center py-12">
          <BarChart3 size={40} className="mx-auto mb-3 opacity-20" style={{ color: 'var(--color-text-muted)' }} />
          <p className="text-sm" style={{ color: 'var(--color-text-secondary)' }}>暂无考试记录</p>
        </div>
      ) : (
        <div className="space-y-4">
          {/* Record selector */}
          {records.length > 1 && (
            <div className="flex gap-2 overflow-x-auto pb-1">
              {records.map((r, i) => (
                <button
                  key={r.id}
                  onClick={() => setSelectedIdx(i)}
                  className="px-3 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap transition-colors"
                  style={{
                    background: selectedIdx === i ? 'var(--color-primary)' : 'var(--color-bg)',
                    color: selectedIdx === i ? '#fff' : 'var(--color-text-secondary)',
                    border: '1px solid var(--color-border)',
                  }}
                >
                  {new Date(r.timestamp).toLocaleDateString()} {r.composite_score}分
                </button>
              ))}
            </div>
          )}

          {/* Selected record detail */}
          {(() => {
            const record = records[selectedIdx]
            if (!record) return null
            const radarData = Object.entries(record.dimension_scores).map(([dim, { correct, total }]) => ({
              dimension: dim,
              score: total > 0 ? Math.round((correct / total) * 100) : 0,
            }))
            const trendData = [...records].reverse().map((r, i) => ({
              name: `#${i + 1}`,
              score: r.composite_score,
              exam: r.exam_score,
            }))
            return (
              <>
                {/* Score trend */}
                {trendData.length > 1 && (
                  <div className="rounded-xl p-4" style={{ background: 'var(--color-bg)', border: '1px solid var(--color-border)' }}>
                    <h4 className="text-sm font-semibold mb-3" style={{ color: 'var(--color-text)' }}>成绩趋势</h4>
                    <div className="h-40">
                      <ResponsiveContainer width="100%" height="100%">
                        <AreaChart data={trendData}>
                          <defs>
                            <linearGradient id="gradTrend" x1="0" y1="0" x2="0" y2="1">
                              <stop offset="5%" stopColor="var(--color-primary)" stopOpacity={0.2} />
                              <stop offset="95%" stopColor="var(--color-primary)" stopOpacity={0} />
                            </linearGradient>
                          </defs>
                          <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
                          <XAxis dataKey="name" tick={{ fill: 'var(--color-text-muted)', fontSize: 10 }} />
                          <YAxis domain={[0, 100]} tick={{ fill: 'var(--color-text-muted)', fontSize: 10 }} />
                          <Tooltip contentStyle={{ background: 'var(--color-bg)', border: '1px solid var(--color-border)', borderRadius: 8, fontSize: 12 }} />
                          <Area type="monotone" dataKey="score" name="综合分" stroke="var(--color-primary)" fill="url(#gradTrend)" strokeWidth={2} />
                          <Area type="monotone" dataKey="exam" name="考试分" stroke="var(--color-success)" fill="none" strokeWidth={1.5} strokeDasharray="4 4" />
                        </AreaChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                )}

                {/* Score summary */}
                <div className="grid grid-cols-3 gap-3">
                  {[
                    { label: '考试得分', value: record.exam_score },
                    { label: '坐姿得分', value: record.posture_score },
                    { label: '综合得分', value: record.composite_score },
                  ].map(s => (
                    <div key={s.label} className="rounded-xl p-3 text-center" style={{ background: 'var(--color-bg)', border: '1px solid var(--color-border)' }}>
                      <p className="text-xs mb-1" style={{ color: 'var(--color-text-muted)' }}>{s.label}</p>
                      <p className="text-xl font-bold" style={{ color: 'var(--color-primary)' }}>{s.value}</p>
                    </div>
                  ))}
                </div>

                {/* Radar chart */}
                {radarData.length >= 3 && (
                  <div className="rounded-xl p-4" style={{ background: 'var(--color-bg)', border: '1px solid var(--color-border)' }}>
                    <h4 className="text-sm font-semibold mb-3" style={{ color: 'var(--color-text)' }}>能力雷达图</h4>
                    <div className="h-56">
                      <ResponsiveContainer width="100%" height="100%">
                        <RadarChart cx="50%" cy="50%" outerRadius="70%" data={radarData}>
                          <PolarGrid stroke="var(--color-border)" />
                          <PolarAngleAxis dataKey="dimension" tick={{ fill: 'var(--color-text-secondary)', fontSize: 11 }} />
                          <PolarRadiusAxis angle={30} domain={[0, 100]} tick={false} />
                          <Radar name="得分" dataKey="score" stroke="var(--color-primary)" fill="var(--color-primary)" fillOpacity={0.2} />
                        </RadarChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                )}

                {/* Dimension detail */}
                <div className="space-y-2">
                  {radarData.map(item => (
                    <div key={item.dimension} className="flex items-center gap-3">
                      <span className="text-xs w-20 shrink-0" style={{ color: 'var(--color-text-secondary)' }}>{item.dimension}</span>
                      <div className="flex-1 h-1.5 rounded-full" style={{ background: 'var(--color-border)' }}>
                        <div className="h-full rounded-full" style={{ width: `${item.score}%`, background: item.score >= 60 ? 'var(--color-success)' : 'var(--color-danger)' }} />
                      </div>
                      <span className="text-xs font-medium w-8 text-right" style={{ color: 'var(--color-text)' }}>{item.score}%</span>
                    </div>
                  ))}
                </div>

                {/* Meta */}
                <p className="text-xs" style={{ color: 'var(--color-text-muted)' }}>
                  {record.difficulty === 'easy' ? '简单' : record.difficulty === 'medium' ? '中等' : '困难'}难度
                  {record.courses.length} 门课程
                  {record.total_questions} 道题
                  正确 {record.correct_count} 道
                </p>
              </>
            )
          })()}
        </div>
      )}
    </AdminModal>
  )
}