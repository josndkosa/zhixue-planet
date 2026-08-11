import { useEffect, useState } from 'react'
import { Brain, Target, Route, Loader2, BookOpen, Layers, Clock, CheckCircle2 } from 'lucide-react'
import BlindspotRadar from '../components/Report/BlindspotRadar'
import DifficultyMatchChart, {
  type DifficultyRecord,
} from '../components/Report/DifficultyMatchChart'
import PathGraph, { type PathData } from '../components/Report/PathGraph'
import { useStore } from '../store/useStore'
import { learningAPI } from '../services/api'
import { getExamHistory, type ExamRecord } from '../utils/examHistory'

interface ReportStats {
  total_records: number
  total_resources: number
  total_paths: number
  completed_paths: number
  total_time: number
}

export default function ReportPage() {
  const userId = useStore((s) => s.userId)
  const [loading, setLoading] = useState(true)
  const [examHistory, setExamHistory] = useState<ExamRecord[]>([])
  const [paths, setPaths] = useState<PathData[]>([])
  const [stats, setStats] = useState<ReportStats>({
    total_records: 0,
    total_resources: 0,
    total_paths: 0,
    completed_paths: 0,
    total_time: 0,
  })

  useEffect(() => {
    if (!userId) {
      setLoading(false)
      return
    }
    setExamHistory(getExamHistory(userId))
    Promise.all([
      learningAPI.getPath(userId).catch(() => ({ data: { paths: [] } })),
      learningAPI.getReport(userId).catch(() => ({ data: { report: {} } })),
    ])
      .then(([pathRes, reportRes]) => {
        const pathList = (pathRes.data?.paths || []) as PathData[]
        setPaths(pathList)
        const r = reportRes.data?.report || {}
        setStats({
          total_records: r.total_records ?? 0,
          total_resources: r.total_resources ?? 0,
          total_paths: r.total_paths ?? pathList.length,
          completed_paths: r.completed_paths ?? 0,
          total_time: r.total_time ?? 0,
        })
      })
      .finally(() => setLoading(false))
  }, [userId])

  // 聚合盲区：跨所有考试记录聚合 dimensionScores
  const dimensionScores: Record<string, { correct: number; total: number }> = {}
  for (const record of examHistory) {
    for (const [dim, score] of Object.entries(record.dimensionScores || {})) {
      if (!dimensionScores[dim]) dimensionScores[dim] = { correct: 0, total: 0 }
      dimensionScores[dim].correct += score.correct
      dimensionScores[dim].total += score.total
    }
  }

  // 难度匹配
  const difficultyRecords: DifficultyRecord[] = examHistory.map((r) => ({
    difficulty: r.difficulty,
    correctCount: r.correctCount,
    totalQuestions: r.totalQuestions,
  }))

  const formatTime = (sec: number) => {
    if (sec < 60) return `${sec}秒`
    const min = Math.round(sec / 60)
    if (min < 60) return `${min} 分钟`
    return `${(min / 60).toFixed(1)} 小时`
  }

  const statCards = [
    { label: '考试次数', value: stats.total_records, icon: BookOpen, color: 'var(--color-chart-1)' },
    { label: '已生成资源', value: stats.total_resources, icon: Layers, color: 'var(--color-chart-2, var(--color-chart-1))' },
    { label: '学习时长', value: formatTime(stats.total_time), icon: Clock, color: 'var(--color-warning)' },
    { label: '完成路径', value: `${stats.completed_paths}/${stats.total_paths}`, icon: CheckCircle2, color: 'var(--color-success)' },
  ]

  return (
    <div className="p-6 max-w-6xl mx-auto">
      <h1 className="text-2xl font-semibold mb-2" style={{ color: 'var(--color-text)' }}>学情报告</h1>
      <p className="text-sm mb-8" style={{ color: 'var(--color-text-secondary)' }}>
        个人学情与资源匹配度可视化报告
      </p>

      {loading && (
        <div className="flex items-center justify-center py-8 gap-2" style={{ color: 'var(--color-text-muted)' }}>
          <Loader2 size={16} className="animate-spin" />
          <span className="text-sm">加载数据中…</span>
        </div>
      )}

      {/* 顶部统计概览 */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-6">
        {statCards.map((s) => {
          const Icon = s.icon
          return (
            <div
              key={s.label}
              className="card-lift rounded-xl border p-4"
              style={{ background: 'var(--color-bg-secondary)', borderColor: 'var(--color-border)' }}
            >
              <div className="flex items-center gap-2 mb-2">
                <Icon size={14} style={{ color: s.color }} />
                <span className="text-xs" style={{ color: 'var(--color-text-muted)' }}>{s.label}</span>
              </div>
              <p className="text-2xl font-semibold" style={{ color: 'var(--color-text)' }}>{s.value}</p>
            </div>
          )
        })}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="card p-6">
          <h3 className="text-base font-semibold mb-3 flex items-center gap-2" style={{ color: 'var(--color-text)' }}>
            <Brain size={16} style={{ color: 'var(--color-chart-1)' }} />
            知识盲区定位
          </h3>
          <BlindspotRadar dimensionScores={dimensionScores} />
        </div>

        <div className="card p-6">
          <h3 className="text-base font-semibold mb-3 flex items-center gap-2" style={{ color: 'var(--color-text)' }}>
            <Target size={16} style={{ color: 'var(--color-chart-1)' }} />
            资源难度匹配曲线
          </h3>
          <DifficultyMatchChart records={difficultyRecords} />
        </div>
      </div>

      <div className="card p-6 mt-6">
        <h3 className="text-base font-semibold mb-3 flex items-center gap-2" style={{ color: 'var(--color-text)' }}>
          <Route size={16} style={{ color: 'var(--color-chart-1)' }} />
          学习路径规划图
        </h3>
        <PathGraph paths={paths} />
      </div>
    </div>
  )
}