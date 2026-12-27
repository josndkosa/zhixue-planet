import { useState, useEffect, useCallback } from 'react'
import { Map, Plus, ChevronDown, ChevronRight, Check, Clock, Target, BookOpen, Trash2, Sparkles, Loader2, ExternalLink } from 'lucide-react'
import { Link } from 'react-router-dom'
import { learningAPI, resourceAPI } from '../services/api'
import { useStore } from '../store/useStore'
import ResourceCard from '../components/Resources/ResourceCard'
import AgentPipeline from '../components/Chat/AgentPipeline'

interface PathStep {
  id: string
  title: string
  description?: string
  estimatedTime?: string
  completed: boolean
}

interface LearningPathItem {
  id: number
  title: string
  description: string
  steps: PathStep[]
  progress: number
  status: string
  created_at: string
}

interface ReportData {
  total_paths: number
  completed_paths: number
  total_resources: number
  total_time: number
}

export default function PlanPage() {
  const userId = useStore((s) => s.userId)

  const [paths, setPaths] = useState<LearningPathItem[]>([])
  const [report, setReport] = useState<ReportData | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const [goal, setGoal] = useState('')
  const [level, setLevel] = useState('')
  const [generating, setGenerating] = useState(false)

  const [expandedPath, setExpandedPath] = useState<number | null>(null)
  const [userResources, setUserResources] = useState<any[]>([])
  const [stepGenKey, setStepGenKey] = useState<string>('')
  const [stepGenModal, setStepGenModal] = useState<any | null>(null)

  const loadData = useCallback(async () => {
    if (!userId) return
    setLoading(true)
    try {
      const [pathRes, reportRes, resListRes] = await Promise.all([
        learningAPI.getPath(userId),
        learningAPI.getReport(userId),
        resourceAPI.getResources(userId).catch(() => ({ data: { resources: [] } })),
      ])
      setPaths(pathRes.data.paths || [])
      setReport(reportRes.data.report || null)
      setUserResources(resListRes.data?.resources || [])
    } catch {
      setError('加载学习规划失败，请刷新重试')
    } finally {
      setLoading(false)
    }
  }, [userId])

  const handleGenerateStepResource = async (step: PathStep, rType: 'document' | 'lab_guide' | 'quiz') => {
    if (!userId || stepGenKey) return
    const key = `${step.id}:${rType}`
    setStepGenKey(key)
    setError('')
    try {
      const res = await resourceAPI.generateResource(userId, rType, step.title, {
        chapter: step.title,
      })
      const data = res.data || {}
      if (data.status === 'config_error' || !data.content) {
        setError(data.message || '资源生成失败，请检查模型配置')
        return
      }
      setStepGenModal(data)
      setUserResources((prev) => [{
        id: data.id,
        resource_type: data.resource_type,
        title: data.title,
        content: data.content,
        chapter: step.title,
        extra_data: data.extra_data || { review: data.review, debate: data.debate, revisions: data.revisions, pipeline: data.pipeline },
      }, ...prev])
    } catch (e: any) {
      setError(e?.response?.data?.detail || '生成本节资源失败，请稍后重试')
    } finally {
      setStepGenKey('')
    }
  }

  useEffect(() => { loadData() }, [loadData])

  const handleGenerate = async () => {
    if (!userId || !goal.trim()) return
    setGenerating(true)
    setError('')
    try {
      const res = await learningAPI.generatePath(userId, goal.trim(), level || undefined)
      setPaths((prev) => [res.data, ...prev])
      setGoal('')
      setLevel('')
      setExpandedPath(res.data.id)
      // refresh report
      const reportRes = await learningAPI.getReport(userId)
      setReport(reportRes.data.report || null)
    } catch {
      setError('生成学习规划失败，请检查网络后重试')
    } finally {
      setGenerating(false)
    }
  }

  const handleToggleStep = async (pathId: number, stepId: string, completed: boolean) => {
    try {
      const res = await learningAPI.updateProgress(pathId, stepId, !completed)
      // 后端可能级联取消后续步骤，用返回的 steps 同步本地状态
      setPaths((prev) =>
        prev.map((p) => {
          if (p.id !== pathId) return p
          const serverSteps = res.data.steps
          if (serverSteps) {
            return { ...p, steps: serverSteps, progress: res.data.progress, status: res.data.status }
          }
          const newSteps = p.steps.map((s) =>
            String(s.id) === String(stepId) ? { ...s, completed: !completed } : s
          )
          return { ...p, steps: newSteps, progress: res.data.progress, status: res.data.status }
        })
      )
    } catch (err: any) {
      const msg = err?.response?.data?.detail || '更新进度失败，请重试'
      setError(msg)
    }
  }

  const handleDeletePath = async (pathId: number) => {
    if (!confirm('确定要删除这条学习规划吗？')) return
    try {
      await learningAPI.deletePath(pathId)
      setPaths((prev) => prev.filter((p) => p.id !== pathId))
      if (expandedPath === pathId) setExpandedPath(null)
      // refresh report
      if (userId) {
        const reportRes = await learningAPI.getReport(userId)
        setReport(reportRes.data.report || null)
      }
    } catch {
      setError('删除失败，请重试')
    }
  }

  const activePaths = paths.filter((p) => p.status === 'active')
  const completedPaths = paths.filter((p) => p.status === 'completed')

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64" style={{ color: 'var(--color-text-muted)' }}>
        加载中...
      </div>
    )
  }

  return (
    <div className="animate-fade-in max-w-5xl mx-auto">
      {/* Header */}
      <div className="mb-6">
        <h1 className="text-2xl font-semibold" style={{ color: 'var(--color-text)' }}>学习规划</h1>
        <p className="text-sm mt-1" style={{ color: 'var(--color-text-secondary)' }}>
          AI 为你量身定制学习路径，一步步达成目标
        </p>
      </div>

      {/* Error */}
      {error && (
        <div
          className="mb-4 px-4 py-3 rounded-lg text-sm"
          style={{ background: 'var(--color-tint-rose)', color: 'var(--color-danger)' }}
        >
          {error}
          <button onClick={() => setError('')} className="ml-3 underline">关闭</button>
        </div>
      )}

      {/* Stats */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-6">
        {[
          { label: '总规划数', value: report?.total_paths ?? 0, icon: Map, tint: 'var(--color-tint-lavender)' },
          { label: '已完成', value: completedPaths.length, icon: Check, tint: 'var(--color-tint-mint)' },
          { label: '进行中', value: activePaths.length, icon: Target, tint: 'var(--color-tint-peach)' },
          { label: '学习资源', value: report?.total_resources ?? 0, icon: BookOpen, tint: 'var(--color-tint-sky)' },
        ].map((s) => (
          <div
            key={s.label}
            className="rounded-[18px] p-4 flex items-center gap-3"
            style={{ background: 'var(--color-bg)' }}
          >
            <div className="w-10 h-10 rounded-lg flex items-center justify-center" style={{ background: s.tint }}>
              <s.icon size={18} style={{ color: 'var(--color-primary)' }} />
            </div>
            <div>
              <p className="text-xl font-bold" style={{ color: 'var(--color-text)' }}>{s.value}</p>
              <p className="text-xs" style={{ color: 'var(--color-text-muted)' }}>{s.label}</p>
            </div>
          </div>
        ))}
      </div>

      {/* Generate form */}
      <div
        className="rounded-[18px] p-5 mb-6"
        style={{ background: 'var(--color-bg)' }}
      >
        <h3 className="text-sm font-semibold mb-3" style={{ color: 'var(--color-text)' }}>
          生成新的学习规划
        </h3>
        <div className="flex flex-col sm:flex-row gap-3">
          <input
            type="text"
            value={goal}
            onChange={(e) => setGoal(e.target.value)}
            placeholder="输入你的学习目标，如：掌握 Python 数据分析"
            className="input flex-1"
            style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }}
            onKeyDown={(e) => e.key === 'Enter' && handleGenerate()}
          />
          <select
            value={level}
            onChange={(e) => setLevel(e.target.value)}
            className="input w-full sm:w-36"
            style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }}
          >
            <option value="">当前水平</option>
            <option value="beginner">入门</option>
            <option value="intermediate">中级</option>
            <option value="advanced">高级</option>
          </select>
          <button
            onClick={handleGenerate}
            disabled={!goal.trim() || generating}
            className="btn-primary px-5 py-2.5 flex items-center justify-center gap-2 disabled:opacity-40 whitespace-nowrap"
          >
            <Plus size={16} />
            {generating ? '生成中...' : '生成规划'}
          </button>
        </div>
      </div>

      {/* Paths list */}
      {paths.length === 0 ? (
        <div className="text-center py-16">
          <Map size={48} className="mx-auto mb-4 opacity-20" style={{ color: 'var(--color-text-muted)' }} />
          <p className="text-sm" style={{ color: 'var(--color-text-secondary)' }}>
            还没有学习规划，输入目标开始生成
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {paths.map((path) => {
            const isExpanded = expandedPath === path.id
            const completedSteps = path.steps.filter((s) => s.completed).length
            const totalSteps = path.steps.length

            return (
              <div
                key={path.id}
                className="rounded-[18px] overflow-hidden"
                style={{ background: 'var(--color-bg)' }}
              >
                {/* Path header */}
                <button
                  onClick={() => setExpandedPath(isExpanded ? null : path.id)}
                  className="w-full p-4 flex items-center gap-4 text-left transition-colors hover:opacity-80"
                >
                  <div
                    className="w-10 h-10 rounded-lg flex items-center justify-center shrink-0"
                    style={{
                      background: path.status === 'completed'
                        ? 'var(--color-tint-mint)'
                        : 'var(--color-tint-lavender)',
                    }}
                  >
                    {path.status === 'completed' ? (
                      <Check size={18} style={{ color: 'var(--color-success)' }} />
                    ) : (
                      <Target size={18} style={{ color: 'var(--color-primary)' }} />
                    )}
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 mb-1">
                      <div className="flex items-center gap-2 flex-1 min-w-0">
                        <h3 className="text-sm font-semibold truncate" style={{ color: 'var(--color-text)' }}>
                          {path.title}
                        </h3>
                        {totalSteps > 0 && completedSteps === totalSteps && (
                          <span
                            className="text-xs px-2 py-0.5 rounded-full font-medium shrink-0"
                            style={{ background: 'var(--color-tint-mint)', color: 'var(--color-success)' }}
                          >
                            已完成 ✓
                          </span>
                        )}
                        {totalSteps > 0 && completedSteps > 0 && completedSteps < totalSteps && (
                          <span
                            className="text-xs px-2 py-0.5 rounded-full font-bold shrink-0"
                            style={{ background: 'var(--color-tint-mint)', color: 'var(--color-success)', minWidth: '44px', textAlign: 'center' }}
                            title={`已完成 ${completedSteps} / ${totalSteps} 步`}
                          >
                            ✓ {completedSteps}/{totalSteps}
                          </span>
                        )}
                      </div>
                      <span
                        className="text-xs px-2 py-0.5 rounded-full shrink-0"
                        style={{
                          background: path.status === 'completed'
                            ? 'var(--color-tint-mint)'
                            : path.status === 'paused'
                              ? 'var(--color-tint-yellow)'
                              : 'var(--color-tint-lavender)',
                          color: path.status === 'completed'
                            ? 'var(--color-success)'
                            : path.status === 'paused'
                              ? 'var(--color-warning)'
                              : 'var(--color-primary)',
                        }}
                      >
                        {path.status === 'completed' ? '已完成' : path.status === 'paused' ? '已暂停' : '进行中'}
                      </span>
                    </div>
                    {path.description && (
                      <p className="text-xs truncate" style={{ color: 'var(--color-text-muted)' }}>
                        {path.description}
                      </p>
                    )}
                    {/* Progress bar */}
                    <div className="flex items-center gap-2 mt-2">
                      <div className="flex-1 h-1.5 rounded-full" style={{ background: 'var(--color-border)' }}>
                        <div
                          className="h-full rounded-full transition-all duration-500"
                          style={{
                            width: `${path.progress}%`,
                            background: path.progress >= 100
                              ? 'var(--color-success)'
                              : 'var(--color-primary)',
                          }}
                        />
                      </div>
                      <span className="text-xs font-medium shrink-0" style={{ color: 'var(--color-text-secondary)' }}>
                        {completedSteps}/{totalSteps}
                      </span>
                    </div>
                  </div>
                  <div className="shrink-0 flex items-center gap-1">
                    <button
                      onClick={(e) => { e.stopPropagation(); handleDeletePath(path.id) }}
                      className="p-1.5 rounded-lg transition-colors hover:bg-[var(--color-tint-rose)]"
                      style={{ color: 'var(--color-text-muted)' }}
                      title="删除规划"
                    >
                      <Trash2 size={15} />
                    </button>
                    <div style={{ color: 'var(--color-text-muted)' }}>
                      {isExpanded ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
                    </div>
                  </div>
                </button>

                {/* Steps list */}
                {isExpanded && (
                  <div className="px-4 pb-4 space-y-2">
                    <div className="h-px mb-3" style={{ background: 'var(--color-border)' }} />
                    {path.steps.map((step, idx) => {
                      const prevDone = idx === 0 || path.steps[idx - 1].completed
                      const canClick = step.completed || prevDone
                      const linkedRes = userResources.filter((r) =>
                        (r.chapter && r.chapter.includes(step.title)) || (r.title && r.title.includes(step.title))
                      ).slice(0, 2)
                      return (
                      <div
                        key={step.id}
                        className="p-3 rounded-lg transition-colors space-y-2"
                        style={{
                          background: step.completed ? 'var(--color-tint-mint)' : 'transparent',
                          border: '1px solid var(--color-border)',
                          opacity: canClick ? 1 : 0.6,
                        }}
                      >
                        <div className="flex items-start gap-3">
                          <button
                            type="button"
                            onClick={() => canClick && handleToggleStep(path.id, step.id, step.completed)}
                            disabled={!canClick}
                            className="w-5 h-5 rounded-md flex items-center justify-center shrink-0 mt-0.5 disabled:cursor-not-allowed"
                            style={{
                              background: step.completed ? 'var(--color-success)' : 'transparent',
                              border: step.completed ? 'none' : '1.5px solid var(--color-border)',
                            }}
                            aria-label={step.completed ? '取消完成' : '标记完成'}
                          >
                            {step.completed && <Check size={12} color="#fff" />}
                          </button>
                          <div className="flex-1 min-w-0">
                            <div className="flex items-center gap-2">
                              <span className="text-xs font-medium" style={{ color: 'var(--color-text-muted)' }}>
                                {idx + 1}.
                              </span>
                              <span
                                className="text-sm font-medium"
                                style={{
                                  color: 'var(--color-text)',
                                  textDecoration: step.completed ? 'line-through' : 'none',
                                  opacity: step.completed ? 0.6 : 1,
                                }}
                              >
                                {step.title}
                              </span>
                            </div>
                            {step.description && (
                              <p
                                className="text-xs mt-1"
                                style={{
                                  color: 'var(--color-text-muted)',
                                  opacity: step.completed ? 0.5 : 1,
                                }}
                              >
                                {step.description}
                              </p>
                            )}
                          </div>
                          {step.estimatedTime && (
                            <span
                              className="text-xs flex items-center gap-1 shrink-0"
                              style={{ color: 'var(--color-text-muted)' }}
                            >
                              <Clock size={12} />
                              {step.estimatedTime}
                            </span>
                          )}
                        </div>
                        {/* 步骤挂接：一键生成定制资源 + 已关联资源直达 */}
                        <div className="flex flex-wrap items-center gap-2 pl-8">
                          {([
                            { type: 'document' as const, label: '生成讲义' },
                            { type: 'lab_guide' as const, label: '生成实操' },
                            { type: 'quiz' as const, label: '生成微测' },
                          ]).map((btn) => {
                            const busy = stepGenKey === `${step.id}:${btn.type}`
                            return (
                              <button
                                key={btn.type}
                                type="button"
                                disabled={!!stepGenKey}
                                onClick={() => handleGenerateStepResource(step, btn.type)}
                                className="inline-flex items-center gap-1 text-[11px] px-2.5 py-1 rounded-full transition-colors disabled:opacity-40"
                                style={{ background: 'var(--color-tint-lavender)', color: 'var(--color-primary)' }}
                              >
                                {busy ? <Loader2 size={11} className="animate-spin" /> : <Sparkles size={11} />}
                                {btn.label}
                              </button>
                            )
                          })}
                          {linkedRes.map((r) => (
                            <Link
                              key={r.id}
                              to="/resources"
                              className="inline-flex items-center gap-1 text-[11px] px-2.5 py-1 rounded-full border"
                              style={{ borderColor: 'var(--color-border)', color: 'var(--color-text-secondary)' }}
                            >
                              <ExternalLink size={10} />
                              已生成：{r.title.slice(0, 14)}
                            </Link>
                          ))}
                        </div>
                      </div>
                    )})}
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}

      {/* 本节生成资源预览弹窗 */}
      {stepGenModal && (
        <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4" onClick={() => setStepGenModal(null)}>
          <div
            className="w-full max-w-3xl max-h-[88vh] overflow-y-auto rounded-2xl p-5 border space-y-4"
            style={{ background: 'var(--color-bg)', borderColor: 'var(--color-border)' }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between">
              <h3 className="text-base font-semibold" style={{ color: 'var(--color-text)' }}>
                本节定制学习资源（已沉淀至资源中心）
              </h3>
              <button onClick={() => setStepGenModal(null)} className="text-xs underline" style={{ color: 'var(--color-text-muted)' }}>关闭</button>
            </div>
            <ResourceCard
              resource={{
                id: stepGenModal.id ? String(stepGenModal.id) : undefined,
                type: stepGenModal.resource_type,
                title: stepGenModal.title,
                content: stepGenModal.content,
                metadata: stepGenModal.metadata,
                review: stepGenModal.review,
                debate: stepGenModal.debate,
                revisions: stepGenModal.revisions,
              }}
              initialExpanded
              review={stepGenModal.review}
              debate={stepGenModal.debate}
            />
            {(stepGenModal.pipeline?.length > 0 || stepGenModal.revisions?.length > 0) && (
              <AgentPipeline
                pipeline={stepGenModal.pipeline || []}
                review={stepGenModal.review}
                revisions={stepGenModal.revisions}
                challenges={stepGenModal.debate?.challenges}
              />
            )}
          </div>
        </div>
      )}
    </div>
  )
}
