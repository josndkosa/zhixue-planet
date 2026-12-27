import { useState, useEffect } from 'react'
import { Link } from 'react-router-dom'
import {
  SplitSquareHorizontal, Play, Loader2, Clock, Sparkles, CheckCircle2, Archive, SlidersHorizontal, ArrowLeft,
} from 'lucide-react'
import { arenaAPI, learningAPI } from '../services/api'
import { useStore } from '../store/useStore'
import AgentPipeline from '../components/Chat/AgentPipeline'
import ResourceCard from '../components/Resources/ResourceCard'

interface ProfilePreset {
  label: string
  summary: string
  dimensions: Record<string, string>
  difficulty?: string
  adapt_mode?: string | null
}

const DEFAULT_PRESETS: Record<string, ProfilePreset> = {
  P1: {
    label: 'P1 科班就业进阶型',
    summary: '计算机本科大三，熟悉 Python/线性代数，偏好代码实现与边界分析。',
    dimensions: { knowledge_level: '中级偏高', learning_preference: '代码实操与底层推导', learning_pace: '快速', interest_areas: '机器学习工程' },
    difficulty: 'hard',
    adapt_mode: 'advance',
  },
  P2: {
    label: 'P2 零基础跨专业入门型',
    summary: '非 CS 背景零编程基础，易对公式畏难，偏好通俗类比与分步示例。',
    dimensions: { knowledge_level: '入门零基础', learning_preference: '通俗类比与分步图示', learning_pace: '慢速循序', interest_areas: 'AI 入门认知' },
    difficulty: 'easy',
    adapt_mode: 'degrade',
  },
  P3: {
    label: 'P3 在职转岗架构型',
    summary: '3 年后端经验转岗 AI 工程，关注选型对比、上线排错与可靠性。',
    dimensions: { knowledge_level: '工程中级', learning_preference: '工程架构与排错清单', learning_pace: '适中偏快', interest_areas: 'RAG 与部署' },
    difficulty: 'medium',
    adapt_mode: null,
  },
}

const TOPIC_CAPSULES = [
  { topic: '梯度下降与学习率调度', domain: 'ai_intro' },
  { topic: 'RAG 检索增强与幻觉抑制', domain: 'ai_engineering' },
  { topic: 'Modbus TCP 与边缘断网续传', domain: 'industrial_iot' },
  { topic: '滚动轴承早期故障与包络解调', domain: 'industrial_iot' },
]

export default function ArenaPage() {
  const isLoggedIn = useStore((s) => s.isLoggedIn)
  const [presets, setPresets] = useState<Record<string, ProfilePreset>>(DEFAULT_PRESETS)
  const [gallery, setGallery] = useState<any[]>([])
  const [domains, setDomains] = useState<Array<{ domain_id: string; course_name: string }>>([])

  const [topic, setTopic] = useState('梯度下降与学习率调度')
  const [domainId, setDomainId] = useState('ai_intro')
  const [resourceType, setResourceType] = useState('document')
  const [leftKey, setLeftKey] = useState('P1')
  const [rightKey, setRightKey] = useState('P2')
  const [leftCustom, setLeftCustom] = useState<ProfilePreset>(DEFAULT_PRESETS.P1)
  const [rightCustom, setRightCustom] = useState<ProfilePreset>(DEFAULT_PRESETS.P2)
  const [showCustomize, setShowCustomize] = useState(false)

  const [running, setRunning] = useState(false)
  const [error, setError] = useState('')
  const [leftSteps, setLeftSteps] = useState<any[]>([])
  const [rightSteps, setRightSteps] = useState<any[]>([])
  const [leftResult, setLeftResult] = useState<{ duration_ms: number; data: any } | null>(null)
  const [rightResult, setRightResult] = useState<{ duration_ms: number; data: any } | null>(null)
  const [leftErr, setLeftErr] = useState('')
  const [rightErr, setRightErr] = useState('')

  useEffect(() => {
    arenaAPI.getGallery()
      .then((res) => {
        if (res.data?.presets) setPresets(res.data.presets)
        if (Array.isArray(res.data?.gallery)) setGallery(res.data.gallery)
      })
      .catch(() => { /* keep defaults */ })
    learningAPI.getDomains()
      .then((res) => setDomains(res.data?.items || []))
      .catch(() => { /* ignore */ })
  }, [])

  const selectLeftPreset = (key: string) => {
    setLeftKey(key)
    setLeftCustom(presets[key] || DEFAULT_PRESETS[key])
  }
  const selectRightPreset = (key: string) => {
    setRightKey(key)
    setRightCustom(presets[key] || DEFAULT_PRESETS[key])
  }

  const handleRunCompare = async () => {
    if (!topic.trim() || running) return
    if (!isLoggedIn) {
      setError('启动实时双路并发推理需要先登录账号（下方公开基准实测归档可直接免登查阅）。')
      return
    }
    setRunning(true)
    setError('')
    setLeftSteps([])
    setRightSteps([])
    setLeftResult(null)
    setRightResult(null)
    setLeftErr('')
    setRightErr('')

    try {
      for await (const ev of arenaAPI.compareStream({
        topic: topic.trim(),
        domain_id: domainId || undefined,
        resource_type: resourceType,
        left_profile: leftCustom,
        right_profile: rightCustom,
      })) {
        if (ev.type === 'pipeline_step') {
          if (ev.lane === 'left') setLeftSteps((prev) => [...prev, ev.step])
          if (ev.lane === 'right') setRightSteps((prev) => [...prev, ev.step])
        } else if (ev.type === 'result') {
          if (ev.lane === 'left') setLeftResult({ duration_ms: ev.duration_ms, data: ev.data })
          if (ev.lane === 'right') setRightResult({ duration_ms: ev.duration_ms, data: ev.data })
        } else if (ev.type === 'error') {
          if (ev.lane === 'left') setLeftErr(ev.message || '左侧通道失败')
          if (ev.lane === 'right') setRightErr(ev.message || '右侧通道失败')
        }
      }
    } catch (e: any) {
      setError(e?.message || '双路并发对比请求失败，请检查网络或配额')
    } finally {
      setRunning(false)
    }
  }

  const renderLane = (
    title: string,
    profileCfg: ProfilePreset,
    steps: any[],
    result: { duration_ms: number; data: any } | null,
    laneErr: string,
    accentVar: string,
  ) => {
    const resData = result?.data
    return (
      <div className="rounded-2xl border p-4 space-y-3" style={{ background: 'var(--color-bg-secondary)', borderColor: 'var(--color-border)' }}>
        <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b" style={{ borderColor: 'var(--color-border-light)' }}>
          <div>
            <div className="flex items-center gap-2">
              <span className="w-2.5 h-2.5 rounded-full" style={{ background: accentVar }} />
              <h3 className="text-sm font-semibold" style={{ color: 'var(--color-text)' }}>{title}：{profileCfg.label}</h3>
            </div>
            <p className="text-xs mt-1" style={{ color: 'var(--color-text-muted)' }}>
              {profileCfg.dimensions.knowledge_level || '通用'} · {profileCfg.dimensions.learning_preference || '均衡'} · 难度 {profileCfg.difficulty || 'medium'}
            </p>
          </div>
          {result && (
            <span className="inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded-full font-mono" style={{ background: 'var(--color-bg)', color: 'var(--color-primary)' }}>
              <Clock size={12} /> {(result.duration_ms / 1000).toFixed(1)}s
            </span>
          )}
        </div>

        {(steps.length > 0 || running) && (
          <AgentPipeline
            pipeline={steps}
            review={resData?.review}
            live={running && !result && !laneErr}
            revisions={resData?.revisions}
            challenges={resData?.debate?.challenges}
          />
        )}

        {laneErr && (
          <div className="text-xs p-3 rounded-lg" style={{ background: 'var(--color-tint-rose)', color: 'var(--color-danger)' }}>
            {laneErr}
          </div>
        )}

        {resData?.status === 'config_error' && (
          <div className="text-xs p-3 rounded-lg" style={{ background: 'var(--color-tint-peach)', color: 'var(--color-warning-text)' }}>
            {resData.message || 'LLM 服务未配置，请联系管理员'}
          </div>
        )}

        {resData?.content && (
          <ResourceCard
            resource={{
              type: resData.resource_type || resourceType,
              title: resData.title || topic,
              content: resData.content,
              metadata: resData.metadata,
              review: resData.review,
              debate: resData.debate,
              revisions: resData.revisions,
            }}
            initialExpanded
            review={resData.review}
            debate={resData.debate}
            domainId={domainId}
          />
        )}

        {!running && !result && !laneErr && (
          <div className="py-12 text-center text-xs" style={{ color: 'var(--color-text-muted)' }}>
            点击上方「启动实时双路并发推理」同步观察多智能体轨迹与差异化产物
          </div>
        )}
      </div>
    )
  }

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-8">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 mb-1">
            {!isLoggedIn && (
              <Link to="/" className="inline-flex items-center gap-1 text-xs px-2.5 py-1 rounded-full border mr-2" style={{ borderColor: 'var(--color-border)', color: 'var(--color-text-secondary)' }}>
                <ArrowLeft size={12} /> 返回首页
              </Link>
            )}
            <span className="inline-flex items-center gap-1 text-[11px] px-2.5 py-0.5 rounded-full font-medium" style={{ background: 'var(--color-tint-lavender)', color: 'var(--color-primary)' }}>
              <Sparkles size={11} /> 实时双路并发推理 · 零伪造预录
            </span>
          </div>
          <h1 className="text-2xl font-semibold flex items-center gap-2" style={{ color: 'var(--color-text)' }}>
            <SplitSquareHorizontal size={22} style={{ color: 'var(--color-primary)' }} />
            双画像同题对比实验室（Arena）
          </h1>
          <p className="text-sm mt-1" style={{ color: 'var(--color-text-secondary)' }}>
            同一知识课题并发启动两条独立 `trace_scope` 受控多智能体链路，同屏实测「一人一策」与并行补丁修订溯源。
          </p>
        </div>
        {!isLoggedIn && (
          <Link to="/login" className="btn-primary text-xs px-4 py-2 rounded-lg">登录体验实时并发</Link>
        )}
      </div>

      {/* Control panel */}
      <div className="card p-5 space-y-4">
        {/* Preset topic pills */}
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-medium" style={{ color: 'var(--color-text-muted)' }}>跨领域命题：</span>
          {TOPIC_CAPSULES.map((c) => (
            <button
              key={c.topic}
              type="button"
              onClick={() => { setTopic(c.topic); setDomainId(c.domain) }}
              className="text-xs px-3 py-1 rounded-full border transition-colors"
              style={{
                background: topic === c.topic ? 'var(--color-tint-lavender)' : 'var(--color-bg)',
                borderColor: topic === c.topic ? 'var(--color-primary)' : 'var(--color-border)',
                color: topic === c.topic ? 'var(--color-primary)' : 'var(--color-text-secondary)',
              }}
            >
              {c.topic}
            </button>
          ))}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-12 gap-3">
          <input
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            placeholder="输入任意自定义课题..."
            className="input md:col-span-5 text-sm"
            style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }}
          />
          <select value={domainId} onChange={(e) => setDomainId(e.target.value)} className="input md:col-span-3 text-xs" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }}>
            <option value="">全部已发布领域</option>
            {domains.map((d) => <option key={d.domain_id} value={d.domain_id}>{d.course_name}</option>)}
          </select>
          <select value={resourceType} onChange={(e) => setResourceType(e.target.value)} className="input md:col-span-2 text-xs" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }}>
            <option value="document">学习文档</option>
            <option value="lab_guide">实操指南</option>
            <option value="code_case">代码案例</option>
            <option value="quiz">分阶测试题</option>
          </select>
          <button
            type="button"
            disabled={running || !topic.trim()}
            onClick={handleRunCompare}
            className="btn-primary md:col-span-2 text-xs px-4 py-2.5 flex items-center justify-center gap-1.5 disabled:opacity-40"
          >
            {running ? <Loader2 size={14} className="animate-spin" /> : <Play size={14} />}
            {running ? '并发推理中...' : '实时双路对比'}
          </button>
        </div>

        {/* Left / Right profile selectors */}
        <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t" style={{ borderColor: 'var(--color-border-light)' }}>
          <div className="flex flex-wrap items-center gap-4 text-xs">
            <label className="flex items-center gap-1.5">
              <span className="font-medium" style={{ color: 'var(--color-primary)' }}>左路画像：</span>
              <select value={leftKey} onChange={(e) => selectLeftPreset(e.target.value)} className="input py-1 px-2 text-xs" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }}>
                {Object.entries(presets).map(([k, p]) => <option key={k} value={k}>{p.label}</option>)}
              </select>
            </label>
            <label className="flex items-center gap-1.5">
              <span className="font-medium" style={{ color: 'var(--color-success)' }}>右路画像：</span>
              <select value={rightKey} onChange={(e) => selectRightPreset(e.target.value)} className="input py-1 px-2 text-xs" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }}>
                {Object.entries(presets).map(([k, p]) => <option key={k} value={k}>{p.label}</option>)}
              </select>
            </label>
          </div>
          <button
            type="button"
            onClick={() => setShowCustomize((v) => !v)}
            className="inline-flex items-center gap-1 text-xs px-2.5 py-1 rounded-lg border"
            style={{ borderColor: 'var(--color-border)', color: 'var(--color-text-secondary)' }}
          >
            <SlidersHorizontal size={12} /> {showCustomize ? '收起微调参数' : '自定义微调画像'}
          </button>
        </div>

        {showCustomize && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2 text-xs">
            <div className="p-3 rounded-xl border space-y-2" style={{ borderColor: 'var(--color-border)', background: 'var(--color-bg)' }}>
              <p className="font-semibold" style={{ color: 'var(--color-primary)' }}>左路自定义摘要</p>
              <input value={leftCustom.summary} onChange={(e) => setLeftCustom({ ...leftCustom, summary: e.target.value })} className="input w-full text-xs py-1.5" style={{ background: 'var(--color-bg-secondary)', color: 'var(--color-text)' }} />
              <div className="grid grid-cols-2 gap-2">
                <input value={leftCustom.dimensions.knowledge_level || ''} onChange={(e) => setLeftCustom({ ...leftCustom, dimensions: { ...leftCustom.dimensions, knowledge_level: e.target.value } })} placeholder="知识水平" className="input text-xs py-1" style={{ background: 'var(--color-bg-secondary)', color: 'var(--color-text)' }} />
                <input value={leftCustom.dimensions.learning_preference || ''} onChange={(e) => setLeftCustom({ ...leftCustom, dimensions: { ...leftCustom.dimensions, learning_preference: e.target.value } })} placeholder="学习偏好" className="input text-xs py-1" style={{ background: 'var(--color-bg-secondary)', color: 'var(--color-text)' }} />
              </div>
            </div>
            <div className="p-3 rounded-xl border space-y-2" style={{ borderColor: 'var(--color-border)', background: 'var(--color-bg)' }}>
              <p className="font-semibold" style={{ color: 'var(--color-success)' }}>右路自定义摘要</p>
              <input value={rightCustom.summary} onChange={(e) => setRightCustom({ ...rightCustom, summary: e.target.value })} className="input w-full text-xs py-1.5" style={{ background: 'var(--color-bg-secondary)', color: 'var(--color-text)' }} />
              <div className="grid grid-cols-2 gap-2">
                <input value={rightCustom.dimensions.knowledge_level || ''} onChange={(e) => setRightCustom({ ...rightCustom, dimensions: { ...rightCustom.dimensions, knowledge_level: e.target.value } })} placeholder="知识水平" className="input text-xs py-1" style={{ background: 'var(--color-bg-secondary)', color: 'var(--color-text)' }} />
                <input value={rightCustom.dimensions.learning_preference || ''} onChange={(e) => setRightCustom({ ...rightCustom, dimensions: { ...rightCustom.dimensions, learning_preference: e.target.value } })} placeholder="学习偏好" className="input text-xs py-1" style={{ background: 'var(--color-bg-secondary)', color: 'var(--color-text)' }} />
              </div>
            </div>
          </div>
        )}

        {error && (
          <div className="text-xs px-3 py-2 rounded-lg" style={{ background: 'var(--color-tint-peach)', color: 'var(--color-warning-text)' }}>
            {error}
          </div>
        )}
      </div>

      {/* Live Dual Lanes */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {renderLane('左路', leftCustom, leftSteps, leftResult, leftErr, 'var(--color-primary)')}
        {renderLane('右路', rightCustom, rightSteps, rightResult, rightErr, 'var(--color-success)')}
      </div>

      {/* Public Benchmark Gallery */}
      {gallery.length > 0 && (
        <section className="space-y-4 pt-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-lg font-semibold flex items-center gap-2" style={{ color: 'var(--color-text)' }}>
                <Archive size={18} style={{ color: 'var(--color-text-secondary)' }} />
                公开基准对比归档（Benchmark Gallery）
              </h2>
              <p className="text-xs mt-0.5" style={{ color: 'var(--color-text-muted)' }}>
                以下样本为历史基准实测归档，带真实时间戳与模型签名，仅供访客速览或离线环境参考（主对比推荐上方实时双路并发推理）。
              </p>
            </div>
          </div>

          <div className="space-y-4">
            {gallery.map((item) => (
              <div key={item.id} className="card p-5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <h3 className="text-sm font-semibold" style={{ color: 'var(--color-text)' }}>{item.title}</h3>
                    <span className="text-[11px] px-2 py-0.5 rounded-full" style={{ background: 'var(--color-bg-secondary)', color: 'var(--color-text-muted)' }}>
                      {item.source_tag || '历史基准实测归档'}
                    </span>
                  </div>
                  <div className="text-[11px] font-mono" style={{ color: 'var(--color-text-muted)' }}>
                    {item.generated_at} · {item.model_signature}
                  </div>
                </div>
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                  {[item.left, item.right].map((side: any, i: number) => (
                    <div key={i} className="rounded-xl p-4 border space-y-2" style={{ background: 'var(--color-bg)', borderColor: 'var(--color-border-light)' }}>
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-semibold" style={{ color: i === 0 ? 'var(--color-primary)' : 'var(--color-success)' }}>{side.label}</span>
                        <span className="inline-flex items-center gap-1 text-[11px] status-ok px-2 py-0.5 rounded-full">
                          <CheckCircle2 size={11} /> {(side.duration_ms / 1000).toFixed(1)}s · 硬规则放行
                        </span>
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {(side.highlights || []).map((h: string, idx: number) => (
                          <span key={idx} className="text-[11px] px-2 py-0.5 rounded-md" style={{ background: 'var(--color-bg-secondary)', color: 'var(--color-text-secondary)' }}>
                            {h}
                          </span>
                        ))}
                      </div>
                      <pre className="text-xs whitespace-pre-wrap leading-relaxed font-sans pt-1" style={{ color: 'var(--color-text-secondary)' }}>
                        {side.excerpt}
                      </pre>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  )
}
