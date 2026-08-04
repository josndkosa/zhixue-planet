import { useState, useEffect, useRef } from 'react'
import { Users, BookOpen, HelpCircle, MessageSquare, TrendingUp, BarChart3 } from 'lucide-react'
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, PieChart, Pie, Cell, Legend, AreaChart, Area } from 'recharts'
import { adminAPI } from '../../services/api'
import { gsap } from 'gsap'
import { ScrollTrigger } from 'gsap/ScrollTrigger'
import { useGSAP } from '@gsap/react'

gsap.registerPlugin(ScrollTrigger, useGSAP)

// 前 5 位用统一图表色板（相邻不同色系），第 6-8 位为超出色板时的补充色
const COLORS = [
  'var(--color-chart-1)',
  'var(--color-chart-2)',
  'var(--color-chart-3)',
  'var(--color-chart-4)',
  'var(--color-chart-5)',
  'var(--color-success)',
  'var(--color-warning)',
  'var(--color-danger)',
]

export default function DashboardPage() {
  const [overview, setOverview] = useState<any>(null)
  const [examStats, setExamStats] = useState<any>(null)
  const [trends, setTrends] = useState<any>(null)
  const [examDetail, setExamDetail] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const containerRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    Promise.all([
      adminAPI.getOverviewStats(),
      adminAPI.getExamStats(),
      adminAPI.getStatsTrends(),
      adminAPI.getStatsExamDetail(),
    ]).then(([ov, ex, tr, ed]) => {
      setOverview(ov.data)
      setExamStats(ex.data)
      setTrends(tr.data)
      setExamDetail(ed.data)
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
    // 原为 #3572A5 钢蓝，token 体系内无蓝色档，按 §5 色板循环取第 5 位（色相偏移，已在提交说明记录）
    { label: '对话会话', value: overview.total_chat_sessions, icon: MessageSquare, color: 'var(--color-chart-5)' },
  ] : []

  const courseData = examStats?.by_course ? Object.entries(examStats.by_course).map(([name, count]) => ({ name, count })) : []
  const difficultyData = examStats?.by_difficulty ? Object.entries(examStats.by_difficulty).map(([name, value]) => ({
    name: name === 'easy' ? '简单' : name === 'medium' ? '中等' : '困难',
    value,
  })) : []

  return (
    <div ref={containerRef} className="animate-fade-in">
      <div className="mb-6">
        <h1 className="text-2xl font-semibold" style={{ color: 'var(--color-text)' }}>数据统计</h1>
        <p className="text-sm mt-1" style={{ color: 'var(--color-text-secondary)' }}>系统运行概览</p>
      </div>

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
