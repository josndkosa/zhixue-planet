import { Link } from 'react-router-dom'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  XAxis,
  YAxis,
} from 'recharts'
import { Target } from 'lucide-react'

export interface DifficultyRecord {
  difficulty: 'easy' | 'medium' | 'hard'
  correctCount: number
  totalQuestions: number
}

export interface DifficultyMatchChartProps {
  records: DifficultyRecord[]
}

// spec §3.2：掌握度 ≥70% 的难度视为适配（推荐难度带）
const ADAPTATION_THRESHOLD = 70

const DIFFICULTY_ORDER: Record<DifficultyRecord['difficulty'], number> = {
  easy: 0,
  medium: 1,
  hard: 2,
}

const DIFFICULTY_LABEL: Record<DifficultyRecord['difficulty'], string> = {
  easy: '入门',
  medium: '进阶',
  hard: '挑战',
}

export default function DifficultyMatchChart({ records }: DifficultyMatchChartProps) {
  if (records.length === 0) {
    return (
      <div className="text-center py-12">
        <Target size={32} className="mx-auto mb-2 opacity-20" style={{ color: 'var(--color-text-muted)' }} />
        <p className="text-sm mb-3" style={{ color: 'var(--color-text-secondary)' }}>
          完成一次智能考试后生成难度匹配曲线
        </p>
        <Link
          to="/exam"
          className="inline-flex items-center gap-1 text-xs px-3 py-1.5 rounded-lg"
          style={{ background: 'var(--color-tint-lavender)', color: 'var(--color-primary)' }}
        >
          去考试中心 →
        </Link>
      </div>
    )
  }

  // 按难度分组求正确率
  const buckets: Record<string, { correct: number; total: number; diff: DifficultyRecord['difficulty'] }> = {}
  for (const r of records) {
    if (!buckets[r.difficulty]) {
      buckets[r.difficulty] = { correct: 0, total: 0, diff: r.difficulty }
    }
    buckets[r.difficulty].correct += r.correctCount
    buckets[r.difficulty].total += r.totalQuestions
  }
  const data = Object.values(buckets)
    .map((b) => ({
      difficulty: b.diff,
      label: DIFFICULTY_LABEL[b.diff],
      correctRate: b.total > 0 ? Math.round((b.correct / b.total) * 100) : 0,
      adapted: b.total > 0 ? (b.correct / b.total) * 100 >= ADAPTATION_THRESHOLD : false,
    }))
    .sort((a, b) => DIFFICULTY_ORDER[a.difficulty] - DIFFICULTY_ORDER[b.difficulty])

  // 当前学习者位置：第一个 correctRate ≥ ADAPTATION_THRESHOLD 的难度
  const currentIdx = data.findIndex((d) => d.adapted)

  return (
    <div>
      <div className="h-56">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 10, right: 12, bottom: 0, left: -20 }}>
            <CartesianGrid stroke="var(--color-border-light)" strokeDasharray="3 3" />
            <XAxis dataKey="label" tick={{ fill: 'var(--color-text-secondary)', fontSize: 12 }} />
            <YAxis
              domain={[0, 100]}
              tick={{ fill: 'var(--color-text-muted)', fontSize: 10 }}
              tickFormatter={(v) => `${v}%`}
            />
            {/* 推荐难度带：70% 阈值参考线 */}
            <ReferenceLine
              y={ADAPTATION_THRESHOLD}
              stroke="var(--color-success)"
              strokeDasharray="4 4"
              label={{
                value: '适配阈值 70%',
                position: 'right',
                fill: 'var(--color-text-muted)',
                fontSize: 10,
              }}
            />
            <Bar dataKey="correctRate" radius={[6, 6, 0, 0]}>
              {data.map((d, i) => (
                <Cell
                  key={d.difficulty}
                  fill={i === currentIdx ? 'var(--color-chart-1)' : 'var(--color-chart-3, var(--color-chart-1))'}
                />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      {currentIdx >= 0 && (
        <p className="text-xs mt-3 text-center" style={{ color: 'var(--color-text-secondary)' }}>
          当前推荐：<span style={{ color: 'var(--color-chart-1)', fontWeight: 600 }}>{data[currentIdx].label}</span>
          <span className="ml-2" style={{ color: 'var(--color-text-muted)' }}>
            ({data[currentIdx].correctRate}%)
          </span>
        </p>
      )}
    </div>
  )
}