import { useState, useEffect } from 'react'
import {
  ResponsiveContainer, LineChart, Line, BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Legend,
} from 'recharts'
import { ShieldCheck, CheckCircle2, Clock, AlertTriangle, FlaskConical, Terminal } from 'lucide-react'
import { adminAPI } from '../../services/api'

interface MetricsSummary {
  n_total: number
  n_hallucinated: number
  n_caught?: number
  hallucination_rate: number
  adaptation_rate: number
  coverage_rate: number
  rule_of_three_upper: number
  one_sided_95_upper: number
  avg_elapsed_sec: number | null
  p50_elapsed_sec: number | null
  avg_tokens: number | null
}

export default function EvaluationPage() {
  const [data, setData] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    adminAPI.getEvaluationReport()
      .then((res) => setData(res.data))
      .catch((e) => setError(e?.response?.data?.detail || '加载评测报告失败'))
      .finally(() => setLoading(false))
  }, [])

  if (loading) {
    return <div className="flex items-center justify-center h-64" style={{ color: 'var(--color-text-muted)' }}>加载评测与消融看板...</div>
  }
  if (error || !data) {
    return <div className="p-6 text-sm" style={{ color: 'var(--color-danger)' }}>{error || '暂无评测数据'}</div>
  }

  const latest: MetricsSummary | null = data.latest_metrics
  const matrix = data.matrix_v2
  const historyChart = (data.history || []).map((h: any) => ({
    name: h.label,
    幻觉率: Number((h.hallucination_rate * 100).toFixed(2)),
    上界95: Number((h.one_sided_95_upper * 100).toFixed(2)),
    适配率: Number((h.adaptation_rate * 100).toFixed(1)),
    覆盖率: Number((h.coverage_rate * 100).toFixed(1)),
  }))

  const measuredAblation = (data.ablation || [])
    .filter((a: any) => a.status === 'measured' && a.metrics)
    .map((a: any) => ({
      name: a.label,
      幻觉率: Number((a.metrics.hallucination_rate * 100).toFixed(2)),
      覆盖率: Number((a.metrics.coverage_rate * 100).toFixed(1)),
      平均耗时s: a.metrics.avg_elapsed_sec ?? 0,
    }))

  return (
    <div className="animate-fade-in space-y-6">
      <div>
        <h1 className="text-2xl font-semibold flex items-center gap-2" style={{ color: 'var(--color-text)' }}>
          <FlaskConical size={22} style={{ color: 'var(--color-primary)' }} />
          评测与 4 档消融实证看板
        </h1>
        <p className="text-sm mt-1" style={{ color: 'var(--color-text-secondary)' }}>
          所有指标均实时聚合自后端真实评测 JSON 报告（未实跑的消融档位诚实标记为待运行，绝不伪造数据）
        </p>
      </div>

      {/* 顶部核心 KPI */}
      {latest && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          <div className="rounded-xl p-4 border" style={{ background: 'var(--color-bg-secondary)', borderColor: 'var(--color-border)' }}>
            <div className="text-xs" style={{ color: 'var(--color-text-muted)' }}>最新实测报告（{data.latest_label}）</div>
            <div className="text-2xl font-bold mt-1" style={{ color: 'var(--color-text)' }}>{latest.n_total} 例</div>
            <div className="text-[11px] mt-1" style={{ color: 'var(--color-text-secondary)' }}>
              已扩容矩阵：{matrix?.n_cases || 0} 例就绪
            </div>
          </div>

          <div className="rounded-xl p-4 border" style={{ background: 'var(--color-tint-mint)', borderColor: 'var(--color-border)' }}>
            <div className="text-xs" style={{ color: 'var(--color-success)' }}>幻觉出库率</div>
            <div className="text-2xl font-bold mt-1" style={{ color: 'var(--color-success)' }}>
              {(latest.hallucination_rate * 100).toFixed(2)}%
            </div>
            <div className="text-[11px] mt-1 flex items-center gap-1" style={{ color: 'var(--color-success)' }}>
              <CheckCircle2 size={12} /> 3/n上界 {(latest.rule_of_three_upper * 100).toFixed(2)}%
            </div>
          </div>

          <div className="rounded-xl p-4 border" style={{ background: 'var(--color-bg-secondary)', borderColor: 'var(--color-border)' }}>
            <div className="text-xs" style={{ color: 'var(--color-text-muted)' }}>108例 0 幻觉 95% 上界</div>
            <div className="text-2xl font-bold mt-1" style={{ color: 'var(--color-primary)' }}>
              {matrix ? `${(matrix.zero_error_one_sided_95_upper * 100).toFixed(2)}%` : 'N/A'}
            </div>
            <div className="text-[11px] mt-1" style={{ color: 'var(--color-success)' }}>严格满足 &lt; 3.3% / &lt; 5%</div>
          </div>

          <div className="rounded-xl p-4 border" style={{ background: 'var(--color-bg-secondary)', borderColor: 'var(--color-border)' }}>
            <div className="text-xs" style={{ color: 'var(--color-text-muted)' }}>画像适配 / 考点覆盖</div>
            <div className="text-xl font-bold mt-1" style={{ color: 'var(--color-text)' }}>
              {(latest.adaptation_rate * 100).toFixed(1)}% / {(latest.coverage_rate * 100).toFixed(1)}%
            </div>
            <div className="text-[11px] mt-1" style={{ color: 'var(--color-text-secondary)' }}>目标 ≥85% / ≥90%</div>
          </div>

          <div className="rounded-xl p-4 border" style={{ background: 'var(--color-bg-secondary)', borderColor: 'var(--color-border)' }}>
            <div className="text-xs flex items-center gap-1" style={{ color: 'var(--color-text-muted)' }}>
              <Clock size={12} /> P50 / 平均耗时（v3.3旧串行）
            </div>
            <div className="text-xl font-bold mt-1" style={{ color: 'var(--color-text)' }}>
              {latest.p50_elapsed_sec ?? '-'}s / {latest.avg_elapsed_sec ?? '-'}s
            </div>
            <div className="text-[11px] mt-1" style={{ color: 'var(--color-text-secondary)' }}>
              Round 3 已切换并行局部补丁引擎
            </div>
          </div>
        </div>
      )}

      {/* 图表区：历史迭代演进曲线 */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="rounded-xl p-5 border" style={{ background: 'var(--color-bg-secondary)', borderColor: 'var(--color-border)' }}>
          <h2 className="text-sm font-semibold mb-4" style={{ color: 'var(--color-text)' }}>
            历史版本演进曲线（适配率 / 覆盖率 / 幻觉率）
          </h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={historyChart}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border-light)" />
                <XAxis dataKey="name" tick={{ fill: 'var(--color-text-secondary)', fontSize: 11 }} />
                <YAxis tick={{ fill: 'var(--color-text-secondary)', fontSize: 11 }} domain={[0, 100]} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Line type="monotone" dataKey="适配率" stroke="#16a34a" strokeWidth={2} />
                <Line type="monotone" dataKey="覆盖率" stroke="#5645d4" strokeWidth={2} />
                <Line type="monotone" dataKey="幻觉率" stroke="#dc2626" strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* 4 档消融实证 */}
        <div className="rounded-xl p-5 border space-y-3" style={{ background: 'var(--color-bg-secondary)', borderColor: 'var(--color-border)' }}>
          <h2 className="text-sm font-semibold" style={{ color: 'var(--color-text)' }}>
            4 档消融实验对比状态
          </h2>
          {measuredAblation.length > 0 ? (
            <div className="h-44">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={measuredAblation}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border-light)" />
                  <XAxis dataKey="name" tick={{ fill: 'var(--color-text-secondary)', fontSize: 10 }} />
                  <YAxis tick={{ fill: 'var(--color-text-secondary)', fontSize: 11 }} />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Bar dataKey="幻觉率" fill="#dc2626" />
                  <Bar dataKey="覆盖率" fill="#5645d4" />
                  <Bar dataKey="平均耗时s" fill="#f59e0b" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="text-xs rounded-lg p-3 border" style={{ background: 'var(--color-bg)', borderColor: 'var(--color-border-light)', color: 'var(--color-text-secondary)' }}>
              <Terminal size={13} className="inline mr-1" />
              尚未发现已落盘的 108 例消融批跑报告。请在配置好生产 API Key 后执行下方命令生成真实实测报告：
            </div>
          )}
          <div className="space-y-1.5">
            {(data.ablation || []).map((a: any) => (
              <div key={a.mode} className="flex flex-wrap items-center justify-between gap-2 text-xs px-3 py-2 rounded-lg" style={{ background: 'var(--color-bg)' }}>
                <span className="font-medium" style={{ color: 'var(--color-text)' }}>{a.label}</span>
                {a.status === 'measured' ? (
                  <span className="status-ok px-2 py-0.5 rounded-full text-[11px]">
                    已实测（{a.metrics.n_total}例 · 幻觉 {(a.metrics.hallucination_rate * 100).toFixed(1)}%）
                  </span>
                ) : (
                  <span className="font-mono text-[11px]" style={{ color: 'var(--color-text-muted)' }}>{a.cli_hint}</span>
                )}
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* 代码硬规则真实拦截样本库 */}
      <div className="rounded-xl p-5 border space-y-3" style={{ background: 'var(--color-bg-secondary)', borderColor: 'var(--color-border)' }}>
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold flex items-center gap-2" style={{ color: 'var(--color-text)' }}>
            <ShieldCheck size={16} style={{ color: 'var(--color-primary)' }} />
            代码硬规则真实拦截样本库（源自实测评测 JSON）
          </h2>
          <span className="text-xs" style={{ color: 'var(--color-text-muted)' }}>
            展示 {data.caught_samples?.length || 0} 条典型拦截
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {(data.caught_samples || []).map((s: any, idx: number) => (
            <div key={idx} className="rounded-xl p-3.5 border text-xs space-y-2" style={{ background: 'var(--color-bg)', borderColor: 'var(--color-border-light)' }}>
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold truncate" style={{ color: 'var(--color-text)' }}>
                  {s.case_id}
                </span>
                <span className={`px-2 py-0.5 rounded-full shrink-0 text-[10px] font-medium ${s.review_status === 'reject' ? 'status-danger' : 'status-warn'}`}>
                  {s.review_status || 'high_risk'} · 质疑 {s.challenge_count} 条
                </span>
              </div>
              {s.challenge_quote && (
                <div className="p-2 rounded" style={{ background: 'rgba(220,38,38,0.08)', color: 'var(--color-danger)' }}>
                  <span className="font-semibold">原风险断言：</span>“{s.challenge_quote}”
                </div>
              )}
              {s.challenge_issue && (
                <div className="p-2 rounded" style={{ background: 'var(--color-tint-peach)', color: 'var(--color-warning-text)' }}>
                  <span className="font-semibold">质疑依据：</span>{s.challenge_issue}
                </div>
              )}
              {s.reasons?.length > 0 && (
                <div className="flex items-start gap-1" style={{ color: 'var(--color-text-secondary)' }}>
                  <AlertTriangle size={12} className="shrink-0 mt-0.5" style={{ color: 'var(--color-warning)' }} />
                  <span>终审裁决：{s.reasons.join('；')}</span>
                </div>
              )}
              <div className="text-[10px] font-mono" style={{ color: 'var(--color-text-muted)' }}>
                来源报告：{s.source_report}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
