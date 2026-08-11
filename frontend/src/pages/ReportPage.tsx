import { useEffect, useState } from 'react'
import { Brain, Target, Route, Loader2 } from 'lucide-react'
import BlindspotRadar from '../components/Report/BlindspotRadar'
import DifficultyMatchChart, {
  type DifficultyRecord,
} from '../components/Report/DifficultyMatchChart'
import PathGraph, { type PathStep } from '../components/Report/PathGraph'
import { useStore } from '../store/useStore'
import { learningAPI } from '../services/api'
import { getExamHistory, type ExamRecord } from '../utils/examHistory'

interface PathData {
  id: number
  title: string
  steps: PathStep[]
  progress: number
  status: string
}

export default function ReportPage() {
  const userId = useStore((s) => s.userId)
  const [loading, setLoading] = useState(true)
  const [examHistory, setExamHistory] = useState<ExamRecord[]>([])
  const [pathSteps, setPathSteps] = useState<PathStep[]>([])

  useEffect(() => {
    if (!userId) {
      setLoading(false)
      return
    }
    setExamHistory(getExamHistory(userId))
    learningAPI
      .getPath(userId)
      .then((res) => {
        const paths = (res.data?.paths || []) as PathData[]
        const active = paths.find((p) => p.status === 'active') || paths[0]
        setPathSteps((active?.steps || []) as PathStep[])
      })
      .catch(() => setPathSteps([]))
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

  // 难度匹配：所有记录转 DifficultyRecord
  const difficultyRecords: DifficultyRecord[] = examHistory.map((r) => ({
    difficulty: r.difficulty,
    correctCount: r.correctCount,
    totalQuestions: r.totalQuestions,
  }))

  return (
    <div className="p-6 max-w-6xl mx-auto">
      <h1 className="text-2xl font-semibold mb-2" style={{ color: 'var(--color-text)' }}>学情报告</h1>
      <p className="text-sm mb-8" style={{ color: 'var(--color-text-secondary)' }}>
        个人学情与资源匹配度可视化报告
      </p>

      {loading && (
        <div className="flex items-center justify-center py-8 gap-2" style={{ color: 'var(--color-text-muted)' }}>
          <Loader2 size={16} className="animate-spin" />
          <span className="text-sm">加载路径数据中…</span>
        </div>
      )}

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
        <PathGraph steps={pathSteps} />
      </div>
    </div>
  )
}