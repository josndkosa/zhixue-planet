import { useState, useEffect, useRef, useCallback } from 'react'
import { Users, BookOpen, HelpCircle, MessageSquare, TrendingUp, BarChart3, Activity, RefreshCw, Cpu, Database, ShieldCheck, Layers, Zap } from 'lucide-react'
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, PieChart, Pie, Cell, Legend, AreaChart, Area } from 'recharts'
import { adminAPI } from '../../services/api'
import { gsap } from 'gsap'
import { useGSAP } from '@gsap/react'

// 图表色板：相邻不同色系。超 5 类时用 i % 5 循环兜底——
// §1 禁止把语义色（success/warning/danger）当图表序列色，会被读成"正确/告警/错误"。
const COLORS = [
  'var(--color-chart-1)',
  'var(--color-chart-2)',
  'var(--color-chart-3)',
  'var(--color-chart-4)',
  'var(--color-chart-5)',
]

const STATUS_DOT: Record<string, { label: string; dot: string; bg: string; text: string }> = {
  healthy: { label: '正常', dot: '#22c55e', bg: 'var(--color-tint-mint)', text: 'var(--color-success)' },
  degraded: { label: '降级', dot: '#f59e0b', bg: 'var(--color-tint-peach)', text: 'var(--color-warning)' },
  unhealthy: { label: '异常', dot: '#ef4444', bg: 'var(--color-tint-rose)', text: 'var(--color-danger)' },
}

export default function DashboardPage() {
  const [overview, setOverview] = useState<any>(null)
  const [examStats, setExamStats] = useState<any>(null)
  const [trends, setTrends] = useState<any>(null)
  const [examDetail, setExamDetail] = useState<any>(null)
  const [health, setHealth] = useState<any>(null)
  const [healthLoading, setHealthLoading] = useState(false)
  const [loading, setLoading] = useState(true)
  const containerRef = useRef<HTMLDivElement>(null)

  const fetchHealth = useCallback(async () => {
    setHealthLoading(true)
    try {
      const res = await adminAPI.getHealthFull()
      setHealth(res.data)
    } catch {
      setHealth(null)
    } finally {
      setHealthLoading(false)
    }
  }, [])

  useEffect(() => {
    Promise.all([
      adminAPI.getOverviewStats(),
      adminAPI.getExamStats(),
      adminAPI.getStatsTrends(),
      adminAPI.getStatsExamDetail(),
      adminAPI.getHealthFull().catch(() => ({ data: null })),
    ]).then(([ov, ex, tr, ed, hl]) => {
      setOverview(ov.data)
      setExamStats(ex.data)
      setTrends(tr.data)
      setExamDetail(ed.data)
      setHealth(hl.data)
    }).finally(() => setLoading(false))
  }, [])

  // 图表容器入场（fade + y 24，stagger 80ms）— §4.7 低风险
  useGSAP(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    if (!containerRef.current) return
    const items = containerRef.current.querySelectorAll('[data-animate="admin-chart"]')
    if (items.length === 0) return
    gsap.set(items, { opacity: 0, y: 24 })
    gsap.to(items, {
      opacity: 1,
      y: 0,
      duration: 0.5,
      ease: 'expo.out',
      stagger: 0.08,
      scrollTrigger: {
        trigger: items[0],
        start: 'top 85%',
        once: true,
      },
    })
  }, { scope: containerRef })

  if (loading) {
    return <div className="flex items-center justify-center h-64" style={{ color: 'var(--color-text-muted)' }}>加载中...</div>
  }

  const statCards = overview ? [
    { label: '总用户数', value: overview.total_users, icon: Users, color: 'var(--color-chart-1)' },
    { label: '活跃用户', value: overview.active_users, icon: TrendingUp, color: 'var(--color-success)' },
    { label: '本周新增', value: overview.new_users_week, icon: Users, color: 'var(--color-chart-2)' },
    { label: '题库数量', value: overview.total_questions, icon: HelpCircle, color: 'var(--color-warning)' },
    { label: '课程数量', value: overview.total_courses, icon: BookOpen, color: 'var(--color-chart-3)' },
    { label: '生成资源', value: overview.total_resources, icon: BarChart3, color: 'var(--color-chart-4)' },
    { label: '对话会话', value: overview.total_chat_sessions, icon: MessageSquare, color: 'var(--color-chart-5)' },
  ] : []

  const courseData = examStats?.by_course ? Object.entries(examStats.by_course).map(([name, count]) => ({ name, count })) : []
  const difficultyData = examStats?.by_difficulty ? Object.entries(examStats.by_difficulty).map(([name, value]) => ({
    name: name === 'easy' ? '简单' : name === 'medium' ? '中等' : '困难',
    value,
  })) : []

  const overallMeta = STATUS_DOT[health?.status || 'degraded'] || STATUS_DOT.degraded
  const checks = health?.checks || {}
  const telemetry = health?.telemetry || {}
  const llmTele = telemetry.llm || {}
  const patchTele = telemetry.surgical_patch || {}
  const sbTele = telemetry.sandbox || {}

  const healthItems = health ? [
    {
      key: 'database',
      title: '数据库引擎',
      icon: Database,
      status: checks.database?.status || 'degraded',
      summary: `${String(checks.database?.engine || 'sqlite').toUpperCase()} · ${checks.database?.latency_ms ?? '-'} ms`,
    },
    {
      key: 'knowledge_base',
      title: '知识库检索',
      icon: Layers,
      status: checks.knowledge_base?.status || 'degraded',
      summary: `${checks.knowledge_base?.published_domains ?? 0} 领域 · ${checks.knowledge_base?.total_chunks ?? 0} 切片 · ${checks.knowledge_base?.retrieval_mode === 'hybrid_rrf' ? 'RRF 混合' : 'BM25'}`,
    },
    {
      key: 'llm',
      title: '大小模型路由',
      icon: Cpu,
      status: checks.llm?.status || 'degraded',
      summary: `主: ${checks.llm?.main_model?.name || '-'} / 快: ${checks.llm?.fast_model?.name || '-'}`,
    },
    {
      key: 'code_sandbox',
      title: '隔离代码沙箱',
      icon: ShieldCheck,
      status: checks.code_sandbox?.status || 'degraded',
      summary: checks.code_sandbox?.available
        ? `容器就绪 (${checks.code_sandbox?.memory_limit || '512m'})`
        : '未启动（诚实降级）',
    },
    {
      key: 'mediapipe_assets',
      title: 'MediaPipe 资源',
      icon: Activity,
      status: checks.mediapipe_assets?.status || 'degraded',
      summary: `本地 ${checks.mediapipe_assets?.files_present ?? 0}/${checks.mediapipe_assets?.files_expected ?? 3} 就绪`,
    },
  ] : []

  return (
    <div ref={containerRef} className="animate-fade-in">
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold" style={{ color: 'var(--color-text)' }}>数据统计</h1>
          <p className="text-sm mt-1" style={{ color: 'var(--color-text-secondary)' }}>系统运行概览与生产健康度监控</p>
        </div>
        <button
          type="button"
          onClick={fetchHealth}
          disabled={healthLoading}
          className="inline-flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg border transition-opacity disabled:opacity-60"
          style={{ borderColor: 'var(--color-border)', background: 'var(--color-bg-secondary)', color: 'var(--color-text-secondary)' }}
        >
          <RefreshCw size={13} className={healthLoading ? 'animate-spin' : ''} />
          刷新健康探针
        </button>
      </div>

      {/* Round 7：系统运行健康度状态灯 + 多智能体性能与 Token 成本实时观测卡 */}
      {health && (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 mb-6">
          <div className="xl:col-span-7 rounded-xl border p-4" style={{ background: 'var(--color-bg-secondary)', borderColor: 'var(--color-border)' }}>
            <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
              <div className="flex items-center gap-2">
                <Activity size={16} style={{ color: 'var(--color-primary)' }} />
                <h2 className="text-sm font-semibold" style={{ color: 'var(--color-text)' }}>系统运行健康度状态灯</h2>
              </div>
              <span
                className="inline-flex items-center gap-1.5 text-xs font-medium px-2.5 py-0.5 rounded-full"
                style={{ background: overallMeta.bg, color: overallMeta.text }}
              >
                <span className="w-2 h-2 rounded-full" style={{ background: overallMeta.dot }} />
                整体：{overallMeta.label}
              </span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
              {healthItems.map((item) => {
                const st = STATUS_DOT[item.status] || STATUS_DOT.degraded
                return (
                  <div
                    key={item.key}
                    className="rounded-lg border p-3 flex flex-col gap-1"
                    style={{ background: 'var(--color-bg)', borderColor: 'var(--color-border-light)' }}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="inline-flex items-center gap-1.5 text-xs font-medium" style={{ color: 'var(--color-text)' }}>
                        <item.icon size={13} style={{ color: st.dot }} />
                        {item.title}
                      </span>
                      <span className="w-2.5 h-2.5 rounded-full shrink-0" style={{ background: st.dot }} title={st.label} />
                    </div>
                    <p className="text-[11px] truncate" style={{ color: 'var(--color-text-muted)' }} title={item.summary}>
                      {item.summary}
                    </p>
                  </div>
                )
              })}
            </div>
          </div>

          <div className="xl:col-span-5 rounded-xl border p-4" style={{ background: 'var(--color-bg-secondary)', borderColor: 'var(--color-border)' }}>
            <div className="flex items-center justify-between gap-2 mb-3">
              <div className="flex items-center gap-2">
                <Zap size={16} style={{ color: 'var(--color-warning)' }} />
                <h2 className="text-sm font-semibold" style={{ color: 'var(--color-text)' }}>多智能体性能与 Token 观测</h2>
              </div>
              <span className="text-[11px]" style={{ color: 'var(--color-text-muted)' }}>进程实时环形账本</span>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 xl:grid-cols-2 gap-2.5 text-xs">
              <div className="rounded-lg p-2.5 border" style={{ background: 'var(--color-bg)', borderColor: 'var(--color-border-light)' }}>
                <p className="text-[11px]" style={{ color: 'var(--color-text-muted)' }}>LLM 总调用 / 错误率</p>
                <p className="text-base font-bold mt-0.5" style={{ color: 'var(--color-text)' }}>
                  {llmTele.total_calls ?? 0}
                  <span className="text-xs font-normal ml-1" style={{ color: 'var(--color-text-muted)' }}>
                    ({llmTele.error_rate_pct ?? 0}%)
                  </span>
                </p>
              </div>
              <div className="rounded-lg p-2.5 border" style={{ background: 'var(--color-bg)', borderColor: 'var(--color-border-light)' }}>
                <p className="text-[11px]" style={{ color: 'var(--color-text-muted)' }}>Token 总消耗</p>
                <p className="text-base font-bold mt-0.5" style={{ color: 'var(--color-primary)' }}>
                  {(llmTele.total_tokens ?? 0).toLocaleString()}
                </p>
              </div>
              <div className="rounded-lg p-2.5 border" style={{ background: 'var(--color-bg)', borderColor: 'var(--color-border-light)' }}>
                <p className="text-[11px]" style={{ color: 'var(--color-text-muted)' }}>延迟 P50 / P95</p>
                <p className="text-sm font-bold mt-1" style={{ color: 'var(--color-text)' }}>
                  {llmTele.p50_ms ?? 0} / {llmTele.p95_ms ?? 0} ms
                </p>
              </div>
              <div className="rounded-lg p-2.5 border" style={{ background: 'var(--color-bg)', borderColor: 'var(--color-border-light)' }}>
                <p className="text-[11px]" style={{ color: 'var(--color-text-muted)' }}>局部补丁命中率 / 沙箱</p>
                <p className="text-sm font-bold mt-1" style={{ color: 'var(--color-success)' }}>
                  {patchTele.hit_rate_pct !== null && patchTele.hit_rate_pct !== undefined ? `${patchTele.hit_rate_pct}%` : '—'}
                  <span className="text-xs font-normal ml-1.5" style={{ color: 'var(--color-text-muted)' }}>
                    沙箱 {sbTele.total ?? 0} 次
                  </span>
                </p>
              </div>
            </div>
            <div className="mt-2.5 flex flex-wrap gap-x-4 gap-y-1 text-[11px]" style={{ color: 'var(--color-text-muted)' }}>
              <span>主模型：{llmTele.tiers?.main?.call_count ?? 0} 次 · {(llmTele.tiers?.main?.total_tokens ?? 0).toLocaleString()} tok</span>
              <span>快模型：{llmTele.tiers?.fast?.call_count ?? 0} 次 · {(llmTele.tiers?.fast?.total_tokens ?? 0).toLocaleString()} tok</span>
            </div>
          </div>
        </div>
      )}

      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3 mb-8">
        {statCards.map((card) => (
          <div key={card.label} className="rounded-xl border p-4" style={{ background: 'var(--color-bg-secondary)', borderColor: 'var(--color-border)' }}>
            <div className="flex items-center gap-2 mb-2">
              <card.icon size={16} style={{ color: card.color }} />
              <span className="text-xs" style={{ color: 'var(--color-text-muted)' }}>{card.label}</span>
            </div>
            <p className="text-2xl font-bold" style={{ color: card.color }}>{card.value}</p>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {courseData.length > 0 && (
          <div data-animate="admin-chart" className="rounded-xl border p-6" style={{ background: 'var(--color-bg-secondary)', borderColor: 'var(--color-border)' }}>
            <h3 className="text-base font-semibold mb-4" style={{ color: 'var(--color-text)' }}>题目分布（按课程）</h3>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={courseData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
                  <XAxis dataKey="name" tick={{ fill: 'var(--color-text-muted)', fontSize: 11 }} />
                  <YAxis tick={{ fill: 'var(--color-text-muted)', fontSize: 11 }} />
                  <Tooltip contentStyle={{ background: 'var(--color-bg)', border: '1px solid var(--color-border)', borderRadius: 8, fontSize: 12 }} />
                  <Bar dataKey="count" fill="var(--color-chart-1)" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}

        {difficultyData.length > 0 && (
          <div data-animate="admin-chart" className="rounded-xl border p-6" style={{ background: 'var(--color-bg-secondary)', borderColor: 'var(--color-border)' }}>
            <h3 className="text-base font-semibold mb-4" style={{ color: 'var(--color-text)' }}>题目分布（按难度）</h3>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={difficultyData} cx="50%" cy="50%" outerRadius={80} dataKey="value" label={({ name, percent }) => `${name} ${(percent * 100).toFixed(0)}%`}>
                    {difficultyData.map((_, i) => (
                      <Cell key={i} fill={COLORS[i % COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip contentStyle={{ background: 'var(--color-bg)', border: '1px solid var(--color-border)', borderRadius: 8, fontSize: 12 }} />
                  <Legend />
                </PieChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}
      </div>

      {/* Trend charts */}
      {trends?.trend && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mt-6">
          <div data-animate="admin-chart" className="rounded-xl border p-6" style={{ background: 'var(--color-bg-secondary)', borderColor: 'var(--color-border)' }}>
            <h3 className="text-base font-semibold mb-4" style={{ color: 'var(--color-text)' }}>近 30 天用户活跃趋势</h3>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={trends.trend}>
                  <defs>
                    <linearGradient id="gradUsers" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="var(--color-chart-1)" stopOpacity={0.2} />
                      <stop offset="95%" stopColor="var(--color-chart-1)" stopOpacity={0} />
                    </linearGradient>
                    <linearGradient id="gradSessions" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="var(--color-chart-2)" stopOpacity={0.2} />
                      <stop offset="95%" stopColor="var(--color-chart-2)" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
                  <XAxis dataKey="date" tick={{ fill: 'var(--color-text-muted)', fontSize: 10 }} tickFormatter={(v: string) => v.slice(5)} />
                  <YAxis tick={{ fill: 'var(--color-text-muted)', fontSize: 10 }} />
                  <Tooltip contentStyle={{ background: 'var(--color-bg)', border: '1px solid var(--color-border)', borderRadius: 8, fontSize: 12 }} />
                  <Area type="monotone" dataKey="new_users" name="新增用户" stroke="var(--color-chart-1)" fill="url(#gradUsers)" strokeWidth={2} />
                  <Area type="monotone" dataKey="chat_sessions" name="对话数" stroke="var(--color-chart-2)" fill="url(#gradSessions)" strokeWidth={2} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </div>

          {examDetail?.by_course?.length > 0 && (
            <div data-animate="admin-chart" className="rounded-xl border p-6" style={{ background: 'var(--color-bg-secondary)', borderColor: 'var(--color-border)' }}>
              <h3 className="text-base font-semibold mb-4" style={{ color: 'var(--color-text)' }}>
                考试成绩统计（按课程）
                <span className="text-xs font-normal ml-2" style={{ color: 'var(--color-text-muted)' }}>
                  平均分 {examDetail.total.avg_score} · 及格率 {examDetail.total.pass_rate}%
                </span>
              </h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={examDetail.by_course}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
                    <XAxis dataKey="course" tick={{ fill: 'var(--color-text-muted)', fontSize: 10 }} />
                    <YAxis domain={[0, 100]} tick={{ fill: 'var(--color-text-muted)', fontSize: 10 }} />
                    <Tooltip contentStyle={{ background: 'var(--color-bg)', border: '1px solid var(--color-border)', borderRadius: 8, fontSize: 12 }} />
                    <Bar dataKey="avg_score" name="平均分" fill="var(--color-chart-1)" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="pass_rate" name="及格率%" fill="var(--color-chart-2)" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
