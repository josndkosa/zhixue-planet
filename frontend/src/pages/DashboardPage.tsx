import { useState, useEffect, useLayoutEffect, useRef } from 'react'
import {
  Radar, RadarChart, PolarGrid, PolarAngleAxis, PolarRadiusAxis, ResponsiveContainer,
  AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip,
} from 'recharts'
import {
  Clock, GraduationCap, Calendar, BookOpen, ClipboardCheck, Trophy,
  Brain, Loader2, TrendingUp, ChevronRight,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { useStore } from '../store/useStore'
import { learningAPI, profileAPI } from '../services/api'
import { getTotalLearningTime, formatLearningTime, getLearnedCoursesCount, getLearningDays, getLearningHistory, mapApiLearningHistory, replaceLearningHistoryCache, type LearningRecord, type ActivitySummary } from '../utils/learningTime'
import { getExamHistory, mapApiExamRecord, replaceExamHistoryCache, type ExamRecord } from '../utils/examHistory'
import { formatRelativeTime } from '../utils/time'
import { gsap } from 'gsap'
import { useGSAP } from '@gsap/react'

const profileDimensionLabels: Record<string, string> = {
  knowledge_level: '知识水平',
  cognitive_style: '认知风格',
  learning_preference: '学习偏好',
  error_patterns: '错误模式',
  learning_pace: '学习节奏',
  interest_areas: '兴趣领域',
  strength_weakness: '优劣势',
  motivation_type: '动机类型',
}

interface Evaluation {
  overall_score?: number
  knowledge_mastery?: Record<string, number | string>
  strengths?: string[]
  weaknesses?: string[]
  efficiency?: string
  trend?: string
  recommendations?: string[]
}

export default function DashboardPage() {
  const { username, userId, evaluationByUser, setEvaluation: storeEvaluation } = useStore()
  const evaluationSnapshot = userId ? evaluationByUser[userId] : undefined
  const [loading, setLoading] = useState(true)
  const [report, setReport] = useState<{ total_resources?: number; total_records?: number } | null>(null)
  const [totalTime, setTotalTime] = useState(0)
  const [coursesCount, setCoursesCount] = useState(0)
  const [learningDays, setLearningDays] = useState(0)
  const [history, setHistory] = useState<LearningRecord[]>([])
  const [examHistory, setExamHistory] = useState<ExamRecord[]>([])
  const [weeklyActivity, setWeeklyActivity] = useState<ActivitySummary['weekly_activity'] | null>(null)
  const [profileDimensions, setProfileDimensions] = useState<Array<{ dimension_type: string; value: string; confidence: number }>>([])
  const [paths, setPaths] = useState<any[]>([])
  const [evaluating, setEvaluating] = useState(false)

  const containerRef = useRef<HTMLDivElement>(null)
  const statsGridRef = useRef<HTMLDivElement>(null)

  const evaluation = evaluationSnapshot?.data as Evaluation | undefined
  const evalMessage = evaluationSnapshot?.message || ''
  const evalScale = evaluationSnapshot?.scale

  const runEvaluation = async () => {
    if (!userId) return
    setEvaluating(true)
    try {
      const { data } = await learningAPI.evaluate()
      if (data?.status === 'empty') {
        storeEvaluation(userId, {
          status: 'empty',
          message: data.message,
          updatedAt: Date.now(),
        })
        return
      }
      const result: Evaluation = data?.evaluation || {}
      if (Object.keys(result).length === 0) {
        storeEvaluation(userId, {
          status: 'error',
          message: '评估结果解析失败，请稍后重试。',
          updatedAt: Date.now(),
        })
        return
      }
      storeEvaluation(userId, {
        status: 'success',
        data: result as Record<string, unknown>,
        scale: data?.data_scale,
        updatedAt: Date.now(),
      })
    } catch {
      storeEvaluation(userId, {
        status: 'error',
        message: '评估失败，请检查后端服务与模型配置。',
        updatedAt: Date.now(),
      })
    } finally {
      setEvaluating(false)
    }
  }

  useEffect(() => {
    if (!userId) { setLoading(false); return }

    const load = async () => {
      try {
        const [reportRes, dimsRes, pathsRes, examRes, summaryRes] = await Promise.all([
          learningAPI.getReport(userId).catch(() => null),
          profileAPI.getDimensions(userId).catch(() => null),
          learningAPI.getPath(userId).catch(() => null),
          learningAPI.getExamRecords().catch(() => null),
          learningAPI.getActivitySummary().catch(() => null),
        ])

        if (reportRes) setReport(reportRes.data?.report)
        if (dimsRes) setProfileDimensions(dimsRes.data?.dimensions || [])
        if (pathsRes) setPaths(pathsRes.data?.paths || [])

        // 优先使用后端数据库单源；仅请求失败时回退 localStorage 离线快照
        if (examRes?.data?.records) {
          const mappedExams = (examRes.data.records as any[]).map(mapApiExamRecord)
          setExamHistory(mappedExams)
          replaceExamHistoryCache(userId, mappedExams)
        } else {
          setExamHistory(getExamHistory(userId))
        }

        if (summaryRes?.data) {
          const sum = summaryRes.data as ActivitySummary
          setTotalTime(Number(sum.total_time || 0))
          setCoursesCount(Number(sum.courses_count || 0))
          setLearningDays(Number(sum.learning_days || 0))
          const mappedHistory = mapApiLearningHistory(sum.recent_history)
          setHistory(mappedHistory)
          replaceLearningHistoryCache(userId, mappedHistory)
          setWeeklyActivity(Array.isArray(sum.weekly_activity) ? sum.weekly_activity : null)
        } else {
          setTotalTime(getTotalLearningTime(userId))
          setCoursesCount(getLearnedCoursesCount(userId))
          setLearningDays(getLearningDays(userId))
          setHistory([...getLearningHistory(userId)].sort((a, b) => b.timestamp - a.timestamp))
          setWeeklyActivity(null)
        }
      } catch {
        setTotalTime(getTotalLearningTime(userId))
        setCoursesCount(getLearnedCoursesCount(userId))
        setLearningDays(getLearningDays(userId))
        setHistory([...getLearningHistory(userId)].sort((a, b) => b.timestamp - a.timestamp))
        setExamHistory(getExamHistory(userId))
      } finally {
        setLoading(false)
      }
    }
    load()
  }, [userId])

  // Stat + chart entrance (fade + y 30, stagger 80ms) — §4.3
  // 依赖 loading：loading=true 时页面是 spinner、stats grid 还没渲染，
  // 第一次跑 query 拿到空节点；loading=false 后 useGSAP 重跑才是有效 setup。
  useGSAP(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    if (!statsGridRef.current) return
    const items = containerRef.current?.querySelectorAll('[data-animate="dashboard-item"]')
    if (!items || items.length === 0) return
    gsap.set(items, { opacity: 0, y: 30 })
    gsap.to(items, {
      opacity: 1,
      y: 0,
      duration: 0.5,
      ease: 'expo.out',
      stagger: 0.08,
      scrollTrigger: {
        trigger: statsGridRef.current,
        start: 'top 80%',
        once: true,
      },
    })
  }, { scope: containerRef, dependencies: [loading] })

  // Stat numeric count-up (3 pure-numeric cards) — §4.3
  // 不依赖 ScrollTrigger：stats grid 在页面顶部、首屏必在视口，不需要滚动触发；
  // ScrollTrigger.create() 对已满足 start 的 trigger 会同步触发 onEnter，
  // tween 跟着在 commit 前被创建，React 调和 + GSAP lazy: true 双重作用会让
  // textContent 被 JSX 的 "0" 写回，用户看到的就是"数字直接弹出"。
  // 改为 useLayoutEffect：loading=false 且 DOM 就绪后立即启动 tween，
  // 并直接改 textContent（不走 React children），避开调和覆盖。
  // target === 0 时跳过 tween：0→0 跑 1.2s 但 textContent 始终 "0"，
  // 用户会以为这张卡坏了（"动画不跑"）；直接显示 "0" 更清晰。
  useLayoutEffect(() => {
    if (loading) return
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    if (!statsGridRef.current) return
    const counters = statsGridRef.current.querySelectorAll('.count-num')
    if (counters.length === 0) return
    counters.forEach((el) => {
      const target = Number((el as HTMLElement).dataset.target) || 0
      el.textContent = '0'
      if (target === 0) return
      const obj = { val: 0 }
      gsap.to(obj, {
        val: target,
        duration: 1.2,
        ease: 'expo.out',
        snap: { val: 1 },
        onUpdate: () => { el.textContent = String(Math.round(obj.val)) },
      })
    })
  }, [loading])

  // Exam trend data: last 10 exams reversed (oldest → newest)
  const examTrend = examHistory.slice(0, 10).reverse().map((e, i) => ({
    name: `#${i + 1}`,
    score: e.compositeScore,
    exam: e.examScore,
    posture: e.postureScore,
  }))

  // Learning activity by day (last 7 days) — 优先使用数据库聚合
  const activityByDay = weeklyActivity ?? (() => {
    const days: { label: string; count: number }[] = []
    for (let i = 6; i >= 0; i--) {
      const d = new Date()
      d.setDate(d.getDate() - i)
      const key = d.toDateString()
      const label = `${d.getMonth() + 1}/${d.getDate()}`
      const lessonCount = history.filter(r => new Date(r.timestamp).toDateString() === key).length
      const examCount = examHistory.filter(r => new Date(r.timestamp).toDateString() === key).length
      const count = lessonCount + examCount
      days.push({ label, count })
    }
    return days
  })()

  // Active paths
  const activePaths = paths.filter(p => p.status === 'active')

  // 规范 §4.3：仅对 3 张纯数字卡（考试次数/学习资源/学习天数）做 count-up；
  // 总学习时长（"1h 23m"）、已学课程（"X 节"）、最新成绩（"X 分"/"—"）保持静态。
  const statCards = [
    { icon: Clock, label: '总学习时长', value: formatLearningTime(totalTime), color: 'var(--color-chart-1)', tint: 'var(--color-tint-lavender)', numericValue: null as number | null, numericUnit: '' },
    { icon: GraduationCap, label: '已学课程', value: `${coursesCount} 节`, color: 'var(--color-chart-5)', tint: 'var(--color-tint-peach)', numericValue: null, numericUnit: '' },
    { icon: Calendar, label: '学习天数', value: `${learningDays} 天`, color: 'var(--color-chart-2)', tint: 'var(--color-tint-sky)', numericValue: learningDays, numericUnit: ' 天' },
    { icon: ClipboardCheck, label: '考试次数', value: `${examHistory.length} 次`, color: 'var(--color-success)', tint: 'var(--color-tint-mint)', numericValue: examHistory.length, numericUnit: ' 次' },
    { icon: BookOpen, label: '学习资源', value: String(report?.total_resources || 0), color: 'var(--color-warning)', tint: 'var(--color-tint-peach)', numericValue: report?.total_resources || 0, numericUnit: '' },
    { icon: Trophy, label: '最新成绩', value: examHistory.length > 0 ? `${examHistory[0].compositeScore} 分` : '—', color: 'var(--color-danger)', tint: 'var(--color-tint-rose)', numericValue: null, numericUnit: '' },
  ]

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <Loader2 size={24} className="animate-spin" style={{ color: 'var(--color-primary)' }} />
      </div>
    )
  }

  return (
    <div ref={containerRef} className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
      <div className="mb-8">
        <h1 className="text-2xl font-semibold" style={{ color: 'var(--color-text)', letterSpacing: '-0.02em' }}>
          {username ? `${username} 的学习仪表盘` : '学习仪表盘'}
        </h1>
        <p className="text-sm mt-1" style={{ color: 'var(--color-text-secondary)' }}>
          综合数据概览，掌握你的学习进度
        </p>
      </div>

      {/* Stats grid */}
      <div ref={statsGridRef} className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 mb-8">
        {statCards.map((stat, i) => {
          const Icon = stat.icon
          return (
            <div key={i} data-animate="dashboard-item" className="card card-lift p-4 flex flex-col items-center text-center gap-2">
              <div className="w-10 h-10 rounded-lg flex items-center justify-center" style={{ background: stat.tint }}>
                <Icon size={18} style={{ color: stat.color }} />
              </div>
              {stat.numericValue !== null ? (
                <p className="text-lg font-bold tabular" style={{ color: 'var(--color-text)' }}>
                  <span className="count-num" data-target={stat.numericValue}>0</span>
                  <span>{stat.numericUnit}</span>
                </p>
              ) : (
                <p className="text-lg font-bold tabular" style={{ color: 'var(--color-text)' }}>{stat.value}</p>
              )}
              <p className="text-xs" style={{ color: 'var(--color-text-muted)' }}>{stat.label}</p>
            </div>
          )
        })}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Exam trend chart */}
        <div data-animate="dashboard-item" className="card lg:col-span-2 p-6">
          <h3 className="text-lg font-semibold mb-4 flex items-center gap-2" style={{ color: 'var(--color-text)' }}>
            <TrendingUp size={18} style={{ color: 'var(--color-primary)' }} />
            成绩趋势
          </h3>
          {examTrend.length > 1 ? (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={examTrend}>
                  <defs>
                    <linearGradient id="gradScore" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="var(--color-primary)" stopOpacity={0.25} />
                      <stop offset="100%" stopColor="var(--color-primary)" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border-light)" vertical={false} />
                  <XAxis dataKey="name" tick={{ fill: 'var(--color-text-muted)', fontSize: 11 }} />
                  <YAxis domain={[0, 100]} tick={{ fill: 'var(--color-text-muted)', fontSize: 11 }} />
                  <Tooltip
                    contentStyle={{ background: 'var(--color-bg-elevated)', border: '1px solid var(--color-border-light)', borderRadius: 12, fontSize: 12, boxShadow: 'var(--shadow-card-hover)' }}
                    labelStyle={{ color: 'var(--color-text)' }}
                  />
                  <Area type="monotone" dataKey="score" name="综合分" stroke="var(--color-primary)" fill="url(#gradScore)" strokeWidth={2} />
                  <Area type="monotone" dataKey="exam" name="考试分" stroke="var(--color-success)" fill="none" strokeWidth={1.5} strokeDasharray="4 4" />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="text-center py-12">
              <TrendingUp size={40} className="mx-auto mb-3 opacity-20" style={{ color: 'var(--color-text-muted)' }} />
              <p className="text-sm" style={{ color: 'var(--color-text-secondary)' }}>至少需要 2 次考试才能显示趋势</p>
            </div>
          )}
        </div>

        {/* Profile radar */}
        <div data-animate="dashboard-item" className="card p-6">
          <h3 className="text-lg font-semibold mb-4 flex items-center gap-2" style={{ color: 'var(--color-text)' }}>
            <Brain size={18} style={{ color: 'var(--color-chart-1)' }} />
            学习画像
          </h3>
          {profileDimensions.length > 0 ? (
            <div className="h-52">
              <ResponsiveContainer width="100%" height="100%">
                <RadarChart cx="50%" cy="50%" outerRadius="70%" data={
                  Object.entries(profileDimensionLabels).map(([key, label]) => {
                    const dim = profileDimensions.find(d => d.dimension_type === key)
                    return { dimension: label, score: dim ? Math.round(dim.confidence * 100) : 0 }
                  })
                }>
                  <PolarGrid stroke="var(--color-border-light)" />
                  <PolarAngleAxis dataKey="dimension" tick={{ fill: 'var(--color-text-secondary)', fontSize: 10 }} />
                  <PolarRadiusAxis angle={30} domain={[0, 100]} tick={false} />
                  <Radar dataKey="score" stroke="var(--color-chart-1)" fill="var(--color-chart-1)" fillOpacity={0.15} />
                </RadarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="text-center py-12">
              <Brain size={32} className="mx-auto mb-2 opacity-20" style={{ color: 'var(--color-text-muted)' }} />
              <p className="text-sm" style={{ color: 'var(--color-text-secondary)' }}>暂无画像数据</p>
            </div>
          )}
          <Link to="/profile" className="flex items-center justify-center gap-1 text-xs font-medium mt-3 transition-colors" style={{ color: 'var(--color-link)' }}>
            查看详情 <ChevronRight size={12} />
          </Link>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mt-6">
        {/* Weekly activity */}
        <div className="card p-6">
          <h3 className="text-lg font-semibold mb-4 flex items-center gap-2" style={{ color: 'var(--color-text)' }}>
            <Calendar size={18} style={{ color: 'var(--color-chart-2)' }} />
            近 7 天学习活动
          </h3>
          <div className="flex items-end justify-between gap-2 h-32">
            {activityByDay.map((day, i) => {
              const max = Math.max(...activityByDay.map(d => d.count), 1)
              // 列高 128px，扣掉 count 文字 + label + 2 个 gap ≈ 36px，给 bar
              // 留 92px 的可视区；bar 高度用像素而非 %，避免父级无定义高度时
              // 百分比塌缩为 0、所有 bar 都被 minHeight 顶到 4px 的问题。
              const BAR_AREA_PX = 92
              const h = day.count > 0 ? Math.max(12, (day.count / max) * BAR_AREA_PX) : 4
              return (
                <div key={i} className="flex-1 flex flex-col items-center justify-end h-32 gap-1">
                  <span className="text-xs font-medium" style={{ color: 'var(--color-text)' }}>{day.count}</span>
                  <div
                    className="w-full rounded-t-md transition-all duration-500"
                    style={{ height: `${h}px`, background: day.count > 0 ? 'var(--color-chart-2)' : 'var(--color-border-light)', minHeight: 4 }}
                  />
                  <span className="text-[10px]" style={{ color: 'var(--color-text-muted)' }}>{day.label}</span>
                </div>
              )
            })}
          </div>
        </div>

        {/* Recent activity + active paths */}
        <div className="card p-6">
          <h3 className="text-lg font-semibold mb-4 flex items-center gap-2" style={{ color: 'var(--color-text)' }}>
            <BookOpen size={18} style={{ color: 'var(--color-chart-5)' }} />
            最近动态
          </h3>
          <div className="space-y-2 max-h-48 overflow-y-auto">
            {history.slice(0, 8).map((record, i) => (
              <Link
                key={i}
                to={`/learning/${record.courseId}/${record.lessonId}`}
                className="flex items-center justify-between p-2.5 rounded-lg transition-colors hover:bg-[var(--color-bg)]"
              >
                <div className="min-w-0">
                  <p className="text-sm truncate" style={{ color: 'var(--color-text)' }}>{record.title}</p>
                  <p className="text-xs" style={{ color: 'var(--color-text-muted)' }}>{record.courseName}</p>
                </div>
                <span className="text-xs shrink-0 ml-2" style={{ color: 'var(--color-text-muted)' }}>{formatRelativeTime(record.timestamp)}</span>
              </Link>
            ))}
            {history.length === 0 && (
              <p className="text-sm text-center py-6" style={{ color: 'var(--color-text-muted)' }}>暂无学习记录</p>
            )}
          </div>
          {activePaths.length > 0 && (
            <div className="mt-4 pt-4 border-t border-[var(--color-border-light)]">
              <Link to="/plan" className="flex items-center justify-between text-sm font-medium" style={{ color: 'var(--color-link)' }}>
                <span>进行中的学习路径: {activePaths.length} 个</span>
                <ChevronRight size={14} />
              </Link>
            </div>
          )}
        </div>
      </div>
      {/* 学习效果评估 */}
      <div className="card mt-6 p-6">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-semibold flex items-center gap-2" style={{ color: 'var(--color-text)' }}>
            <ClipboardCheck size={18} style={{ color: 'var(--color-success)' }} />
            学习效果评估
          </h3>
          <button className="btn-primary text-xs px-3 py-1.5" onClick={runEvaluation} disabled={evaluating}>
            {evaluating ? (
              <><Loader2 size={14} className="animate-spin" /> 评估中...</>
            ) : (
              <>{evaluation ? '重新评估' : '生成评估报告'}</>
            )}
          </button>
        </div>

        {!evaluation && !evalMessage && (
          <p className="text-sm" style={{ color: 'var(--color-text-muted)' }}>
            由评估智能体基于你的学习记录与测验成绩分析知识掌握度、薄弱环节与改进建议。
          </p>
        )}

        {evalMessage && (
          <p className="text-sm" style={{ color: 'var(--color-text-secondary)' }}>{evalMessage}</p>
        )}

        {evaluation && (
          <div className="space-y-5">
            <div className="flex items-baseline gap-3">
              <span className="text-3xl font-bold" style={{ color: 'var(--color-primary)' }}>
                {evaluation.overall_score ?? '—'}
              </span>
              <span className="text-sm" style={{ color: 'var(--color-text-muted)' }}>
                综合评分
                {evaluation.efficiency ? ` · 学习效率 ${evaluation.efficiency}` : ''}
                {evaluation.trend ? ` · 趋势 ${evaluation.trend}` : ''}
              </span>
            </div>

            {evaluation.knowledge_mastery && Object.keys(evaluation.knowledge_mastery).length > 0 && (
              <div>
                <p className="text-sm font-medium mb-2" style={{ color: 'var(--color-text)' }}>知识掌握度</p>
                <div className="space-y-2">
                  {Object.entries(evaluation.knowledge_mastery).map(([topic, score]) => {
                    const pct = Math.max(0, Math.min(100, Number(score) || 0))
                    return (
                      <div key={topic}>
                        <div className="flex justify-between text-xs mb-1">
                          <span style={{ color: 'var(--color-text-secondary)' }}>{topic}</span>
                          <span style={{ color: 'var(--color-text-muted)' }}>{String(score)}</span>
                        </div>
                        <div className="h-1.5 rounded-full overflow-hidden" style={{ background: 'var(--color-border-light)' }}>
                          <div
                            className="h-full rounded-full transition-all duration-700"
                            style={{ width: `${pct}%`, background: pct >= 60 ? 'var(--color-success)' : 'var(--color-danger)' }}
                          />
                        </div>
                      </div>
                    )
                  })}
                </div>
              </div>
            )}

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              {([
                ['优势', evaluation.strengths, 'var(--color-success-text)'],
                ['薄弱点', evaluation.weaknesses, 'var(--color-danger-text)'],
                ['改进建议', evaluation.recommendations, 'var(--color-info-text)'],
              ] as const).map(([label, items, color]) => (
                (items && items.length > 0) ? (
                  <div key={label}>
                    <p className="text-sm font-medium mb-2" style={{ color }}>{label}</p>
                    <ul className="space-y-1">
                      {items.map((item, i) => (
                        <li key={i} className="text-xs leading-relaxed" style={{ color: 'var(--color-text-secondary)' }}>· {item}</li>
                      ))}
                    </ul>
                  </div>
                ) : null
              ))}
            </div>

            {evalScale && (
              <p className="text-xs pt-2 border-t border-[var(--color-border-light)]" style={{ color: 'var(--color-text-muted)' }}>
                分析依据：{evalScale.records} 条学习记录、{evalScale.quiz} 项测验数据
              </p>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
