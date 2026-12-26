import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Brain, Target, Route, Loader2, BookOpen, Layers, Clock, CheckCircle2, Sparkles, Lightbulb, Zap, ListChecks, Circle, Wand2, ChevronDown, ChevronRight, X, Download } from 'lucide-react'
import BlindspotRadar from '../components/Report/BlindspotRadar'
import DifficultyMatchChart, {
  type DifficultyRecord,
} from '../components/Report/DifficultyMatchChart'
import PathGraph, { type PathData } from '../components/Report/PathGraph'
import ResourceCard from '../components/Resources/ResourceCard'
import AgentPipeline from '../components/Chat/AgentPipeline'
import { useStore } from '../store/useStore'
import { learningAPI, resourceAPI } from '../services/api'
import { getExamHistory, mapApiExamRecord, replaceExamHistoryCache, type ExamRecord } from '../utils/examHistory'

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

  // 学习路径知识点 AI 资源生成（保存完整审核/辩论/轨迹元数据，复用 ResourceCard）
  type GeneratedEntry = {
    id?: string
    type: 'document' | 'mind_map' | 'exercises' | 'reading_material' | 'video_script' | 'code_case' | 'html_animation' | 'lab_guide' | 'quiz'
    title: string
    content: string
    metadata?: Record<string, any>
    review?: any
    debate?: any
    pipeline?: any[]
    revisions?: any[]
    isError?: boolean
  }
  const [generating, setGenerating] = useState<string | null>(null)
  const [generated, setGenerated] = useState<Record<string, GeneratedEntry>>({})
  const [expandedPaths, setExpandedPaths] = useState<Set<number>>(new Set())

  useEffect(() => {
    if (!userId) {
      setLoading(false)
      return
    }
    Promise.all([
      learningAPI.getPath(userId).catch(() => ({ data: { paths: [] } })),
      learningAPI.getReport(userId).catch(() => ({ data: { report: {} } })),
      learningAPI.getExamRecords().catch(() => null),
    ])
      .then(([pathRes, reportRes, examRes]) => {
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
        if (examRes?.data?.records) {
          const mapped = (examRes.data.records as any[]).map(mapApiExamRecord)
          setExamHistory(mapped)
          replaceExamHistoryCache(userId, mapped)
        } else {
          setExamHistory(getExamHistory(userId))
        }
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

  // B5：下一步建议（数据驱动）
  type Suggestion = {
    icon: typeof Sparkles
    tint: string
    iconColor: string
    title: string
    text: string
  }
  const suggestions: Suggestion[] = []
  // 盲区维度（mastery < 60%）
  const blindspots = Object.entries(dimensionScores)
    .map(([dim, s]) => ({ dim, mastery: s.total > 0 ? s.correct / s.total : 0 }))
    .filter((d) => d.mastery < 0.6)
    .sort((a, b) => a.mastery - b.mastery)
  if (blindspots.length > 0) {
    const top = blindspots[0]
    suggestions.push({
      icon: Lightbulb,
      tint: 'var(--color-tint-rose)',
      iconColor: 'var(--color-danger)',
      title: '优先巩固薄弱维度',
      text: `「${top.dim}」掌握度仅 ${Math.round(top.mastery * 100)}%，建议先复习再做相关练习。`,
    })
  }
  // 未完成路径（progress < 100%）
  const unfinished = paths.filter((p) => (p.progress || 0) < 100)
  if (unfinished.length > 0) {
    const next = unfinished[0]
    const nextStep = (next.steps || []).find((s) => !s.completed)
    suggestions.push({
      icon: ListChecks,
      tint: 'var(--color-tint-lavender)',
      iconColor: 'var(--color-primary)',
      title: '继续当前学习路径',
      text: nextStep
        ? `「${next.title}」进度 ${Math.round(next.progress || 0)}%，下一步：${nextStep.title}`
        : `「${next.title}」进度 ${Math.round(next.progress || 0)}%`,
    })
  }
  // 掌握度高（mastery >= 85%）— 建议进阶
  const strong = Object.entries(dimensionScores)
    .map(([dim, s]) => ({ dim, mastery: s.total > 0 ? s.correct / s.total : 0 }))
    .filter((d) => d.mastery >= 0.85)
    .sort((a, b) => b.mastery - a.mastery)
  if (strong.length > 0) {
    const top = strong[0]
    suggestions.push({
      icon: Zap,
      tint: 'var(--color-tint-mint)',
      iconColor: 'var(--color-success)',
      title: '可挑战更高难度',
      text: `「${top.dim}」掌握度 ${Math.round(top.mastery * 100)}%，可生成进阶任务或学习新章节。`,
    })
  }
  // 资源未生成但有路径
  if (paths.length > 0 && stats.total_resources === 0) {
    suggestions.push({
      icon: BookOpen,
      tint: 'var(--color-tint-sky)',
      iconColor: 'var(--agent-resource-ink, var(--color-primary))',
      title: '开始第一次资源生成',
      text: '你已有学习路径，回到对话中按路径生成配套学习文档。',
    })
  }
  // 限制 3-5 条
  const finalSuggestions = suggestions.slice(0, 5)

  const handleGenerateResource = async (pathId: number, stepId: string, topic: string) => {
    if (!userId) return
    const key = `${pathId}:${stepId}`
    setGenerating(key)
    try {
      const res = await resourceAPI.generateResource(userId, 'document', topic)
      const d = res.data
      if (d?.status === 'config_error') {
        setGenerated((prev) => ({
          ...prev,
          [key]: {
            type: 'document',
            title: topic,
            content: d.message || 'LLM 服务未配置，请联系管理员',
            isError: true,
          },
        }))
      } else {
        setGenerated((prev) => ({
          ...prev,
          [key]: {
            id: d?.id != null ? String(d.id) : key,
            type: (d?.resource_type || 'document') as GeneratedEntry['type'],
            title: d?.title || topic,
            content: d?.content || '',
            metadata: d?.metadata || d?.extra_data || {},
            review: d?.review ?? d?.extra_data?.review,
            debate: d?.debate ?? d?.extra_data?.debate,
            pipeline: d?.pipeline ?? d?.extra_data?.pipeline,
            revisions: d?.revisions ?? d?.extra_data?.revisions,
          },
        }))
      }
    } catch {
      setGenerated((prev) => ({
        ...prev,
        [key]: {
          type: 'document',
          title: topic,
          content: '生成失败，请稍后重试',
          isError: true,
        },
      }))
    } finally {
      setGenerating(null)
    }
  }

  const handleDownloadMarkdown = (key: string, stepTitle: string) => {
    const entry = generated[key]
    if (!entry || entry.isError || !entry.content) return
    const safe = (stepTitle || 'AI 资源').replace(/[\\/:*?"<>|\n\r\t]/g, '_').trim().slice(0, 50) || 'AI 资源'
    const blob = new Blob([entry.content], { type: 'text/markdown;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${safe}.md`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
  }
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
              className="surface-card card-lift rounded-[18px] p-4"
              style={{ background: 'var(--color-bg-secondary)' }}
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

      {/* 学习路径知识点 — AI 资源生成 */}
      <div className="card p-6 mt-6">
        <h3 className="text-base font-semibold mb-3 flex items-center gap-2" style={{ color: 'var(--color-text)' }}>
          <Wand2 size={16} style={{ color: 'var(--color-primary)' }} />
          学习路径知识点
        </h3>

        {paths.length === 0 ? (
          <div className="text-center py-6">
            <Route size={36} className="mx-auto mb-3 opacity-30" style={{ color: 'var(--color-text-muted)' }} />
            <p className="text-sm mb-1" style={{ color: 'var(--color-text-secondary)' }}>
              还没有学习路径
            </p>
            <p className="text-xs mb-4" style={{ color: 'var(--color-text-muted)' }}>
              到「学习规划」页面生成一条，系统会按路径拆解知识点并提供 AI 资源生成
            </p>
            <Link
              to="/plan"
              className="btn-primary inline-flex items-center gap-1.5 px-4 py-2 text-sm"
            >
              前往学习规划
              <ChevronRight size={14} />
            </Link>
          </div>
        ) : (
          <div className="space-y-2">
            {paths.map((path) => {
              const isExpanded = expandedPaths.has(path.id)
              const completedSteps = (path.steps || []).filter((s) => s.completed).length
              const totalSteps = (path.steps || []).length
              return (
                <div
                  key={path.id}
                  className="rounded-lg overflow-hidden"
                  style={{ background: 'var(--color-bg)', border: '1px solid var(--color-border-light)' }}
                >
                  <button
                    onClick={() => {
                      setExpandedPaths((prev) => {
                        const next = new Set(prev)
                        if (next.has(path.id)) next.delete(path.id)
                        else next.add(path.id)
                        return next
                      })
                    }}
                    aria-expanded={isExpanded}
                    className="w-full p-3 flex items-center gap-3 text-left hover:opacity-80"
                  >
                    {isExpanded ? (
                      <ChevronDown size={16} style={{ color: 'var(--color-text-muted)' }} />
                    ) : (
                      <ChevronRight size={16} style={{ color: 'var(--color-text-muted)' }} />
                    )}
                    <span className="flex-1 text-sm font-medium truncate" style={{ color: 'var(--color-text)' }}>
                      {path.title}
                    </span>
                    <span
                      className="text-xs px-2 py-0.5 rounded-full shrink-0"
                      style={{ background: 'var(--color-tint-lavender)', color: 'var(--color-primary)' }}
                      title={`已完成 ${completedSteps} / ${totalSteps} 步`}
                    >
                      ✓ {completedSteps}/{totalSteps}
                    </span>
                  </button>
                  {isExpanded && (
                    <div className="px-3 pb-3 space-y-2">
                      {(path.steps || []).map((step, idx) => {
                        const stepId = step.id || String(idx)
                        const key = `${path.id}:${stepId}`
                        const isLoading = generating === key
                        const content = generated[key]
                        const hasContent = content !== undefined
                        return (
                          <div
                            key={stepId}
                            className="rounded-lg"
                            style={{ background: 'var(--color-bg-secondary)', border: '1px solid var(--color-border-light)' }}
                          >
                            <div className="flex items-center gap-2 p-2.5">
                              {step.completed ? (
                                <CheckCircle2 size={16} className="shrink-0" style={{ color: 'var(--color-success)' }} />
                              ) : (
                                <Circle size={16} className="shrink-0" style={{ color: 'var(--color-text-muted)' }} />
                              )}
                              <span
                                className="flex-1 text-sm"
                                style={{
                                  color: 'var(--color-text)',
                                  textDecoration: step.completed ? 'line-through' : 'none',
                                  opacity: step.completed ? 0.6 : 1,
                                }}
                              >
                                {step.title}
                              </span>
                              <button
                                onClick={() => handleGenerateResource(path.id, stepId, step.title)}
                                disabled={isLoading || hasContent}
                                aria-busy={isLoading}
                                className="text-xs px-2.5 py-1 rounded-md flex items-center gap-1 shrink-0 disabled:opacity-40"
                                style={{
                                  background: hasContent ? 'var(--color-tint-mint)' : 'var(--color-bg)',
                                  color: hasContent ? 'var(--color-success)' : 'var(--color-primary)',
                                  border: '1px solid var(--color-border-light)',
                                }}
                              >
                                {isLoading ? (
                                  <>
                                    <Loader2 size={12} className="animate-spin" />
                                    生成中
                                  </>
                                ) : hasContent ? (
                                  <>
                                    <CheckCircle2 size={12} />
                                    已生成
                                  </>
                                ) : (
                                  <>
                                    <Wand2 size={12} />
                                    AI 生成资源
                                  </>
                                )}
                              </button>
                            </div>
                            {hasContent && (
                              <div className="px-3 pb-3 pt-1">
                                <div className="flex items-center justify-between mb-1">
                                  <p className="text-xs font-medium" style={{ color: 'var(--color-text-muted)' }}>
                                    AI 生成内容
                                  </p>
                                  <div className="flex items-center gap-3">
                                    {!content.isError && (
                                      <button
                                        onClick={() => handleDownloadMarkdown(key, step.title)}
                                        className="text-xs flex items-center gap-1 hover:opacity-80 transition-opacity"
                                        style={{ color: 'var(--color-text-muted)' }}
                                        title="下载为 Markdown 文件"
                                      >
                                        <Download size={12} />
                                        下载
                                      </button>
                                    )}
                                    <button
                                      onClick={() =>
                                        setGenerated((prev) => {
                                          const next = { ...prev }
                                          delete next[key]
                                          return next
                                        })
                                      }
                                      className="text-xs flex items-center gap-1"
                                      style={{ color: 'var(--color-text-muted)' }}
                                    >
                                      <X size={12} />
                                      收起
                                    </button>
                                  </div>
                                </div>
                                {content.isError ? (
                                  <div
                                    role="alert"
                                    className="rounded-md p-3 text-sm"
                                    style={{
                                      background: 'var(--color-tint-rose)',
                                      border: '1px solid var(--color-danger)',
                                      color: 'var(--color-danger-text)',
                                    }}
                                  >
                                    {content.content}
                                  </div>
                                ) : (
                                  <div role="region" aria-live="polite" className="space-y-2">
                                    <ResourceCard
                                      resource={content}
                                      initialExpanded={true}
                                      review={content.review}
                                      debate={content.debate}
                                    />
                                    {content.pipeline && content.pipeline.length > 0 && (
                                      <AgentPipeline
                                        pipeline={content.pipeline}
                                        review={content.review ?? null}
                                        revisions={content.revisions ?? content.metadata?.revisions}
                                        challenges={content.debate?.challenges}
                                      />
                                    )}
                                  </div>
                                )}
                              </div>
                            )}
                          </div>
                        )
                      })}
                    </div>
                  )}
                </div>
              )
            })}
          </div>
        )}
      </div>

      {/* B5：下一步建议（数据驱动，3-5 条） */}
      <div className="card p-6 mt-6">
        <h3 className="text-base font-semibold mb-3 flex items-center gap-2" style={{ color: 'var(--color-text)' }}>
          <Sparkles size={16} style={{ color: 'var(--color-chart-1)' }} />
          下一步建议
        </h3>
        {finalSuggestions.length === 0 ? (
          <p className="text-sm text-center py-4" style={{ color: 'var(--color-text-muted)' }}>
            完成更多学习后，这里会出现数据驱动的下一步建议
          </p>
        ) : (
          <div className="space-y-2">
            {finalSuggestions.map((s, i) => {
              const Icon = s.icon
              return (
                <div
                  key={i}
                  className="flex items-start gap-3 p-3 rounded-lg"
                  style={{ background: s.tint }}
                >
                  <div
                    className="w-7 h-7 rounded-lg flex items-center justify-center shrink-0"
                    style={{ background: 'var(--color-bg)' }}
                  >
                    <Icon size={14} style={{ color: s.iconColor }} />
                  </div>
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-medium" style={{ color: 'var(--color-text)' }}>
                      {s.title}
                    </p>
                    <p className="text-xs mt-0.5" style={{ color: 'var(--color-text-secondary)' }}>
                      {s.text}
                    </p>
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </div>
    </div>
  )
}