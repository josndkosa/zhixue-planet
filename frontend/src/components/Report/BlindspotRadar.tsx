import { Link } from 'react-router-dom'
import {
  Radar,
  RadarChart,
  PolarGrid,
  PolarAngleAxis,
  PolarRadiusAxis,
  ResponsiveContainer,
} from 'recharts'
import { Brain } from 'lucide-react'

export interface DimensionScore {
  correct: number
  total: number
}

export interface BlindspotRadarProps {
  dimensionScores: Record<string, DimensionScore>
}

const BLINDSPOT_THRESHOLD = 60

export default function BlindspotRadar({ dimensionScores }: BlindspotRadarProps) {
  const entries = Object.entries(dimensionScores)

  if (entries.length === 0) {
    return (
      <div className="text-center py-12">
        <Brain size={32} className="mx-auto mb-2 opacity-20" style={{ color: 'var(--color-text-muted)' }} />
        <p className="text-sm mb-3" style={{ color: 'var(--color-text-secondary)' }}>
          完成一次智能考试后生成盲区定位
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

  // 聚合：每个维度 sum(correct) / sum(total) → 掌握度 %
  const data = entries.map(([dim, score]) => {
    const mastery = score.total > 0 ? Math.round((score.correct / score.total) * 100) : 0
    return {
      dimension: dim,
      mastery,
      isBlindspot: mastery < BLINDSPOT_THRESHOLD,
    }
  })

  const blindspots = data.filter((d) => d.isBlindspot)

  return (
    <div>
      <div className="h-56">
        <ResponsiveContainer width="100%" height="100%">
          <RadarChart cx="50%" cy="50%" outerRadius="75%" data={data}>
            <PolarGrid stroke="var(--color-border-light)" />
            <PolarAngleAxis dataKey="dimension" tick={{ fill: 'var(--color-text-secondary)', fontSize: 11 }} />
            <PolarRadiusAxis angle={90} domain={[0, 100]} tick={{ fill: 'var(--color-text-muted)', fontSize: 9 }} />
            <Radar
              dataKey="mastery"
              stroke="var(--color-chart-1)"
              fill="var(--color-chart-1)"
              fillOpacity={0.2}
            />
          </RadarChart>
        </ResponsiveContainer>
      </div>
      {blindspots.length > 0 && (
        <div className="mt-4 flex flex-wrap gap-2">
          <span className="text-xs" style={{ color: 'var(--color-text-muted)' }}>盲区 (&lt;60%)：</span>
          {blindspots.map((b) => (
            <span
              key={b.dimension}
              className="text-xs px-2 py-0.5 rounded-full"
              style={{
                background: 'var(--color-danger-tint)',
                color: 'var(--color-danger-text)',
              }}
            >
              {b.dimension} {b.mastery}%
            </span>
          ))}
        </div>
      )}
    </div>
  )
}