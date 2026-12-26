// AgentPipeline 组件——资源生成多智能体协同过程可视化 + 条目化修订溯源卡（Round 3 P0-1）
//
// 1. 生成期支持 live=true 默认展开实时泳道（呼吸闪烁当前节点 + 显示真实耗时 ms/s）；
// 2. 完成后支持展开「辩论修订溯源」条目化卡片（原风险表述 → 质疑依据/知识库出处 → 修正后定稿与要点），
//    严禁使用字符级全文红绿 Diff。
import { useState, useEffect } from 'react'

const AGENT_COLORS: Record<string, string> = {
  resource: 'var(--agent-resource)',
  challenge: 'var(--color-warning)',
  review: 'var(--agent-orchestrator)',
}

const AGENT_INITIALS: Record<string, string> = {
  resource: '生',
  challenge: '质',
  review: '审',
}

function formatDuration(ms?: number): string | null {
  if (typeof ms !== 'number' || !Number.isFinite(ms) || ms < 0) return null
  if (ms < 1000) return `${Math.round(ms)}ms`
  return `${(ms / 1000).toFixed(1)}s`
}

function nodeLabel(agent: string, action: string, count?: number): string {
  if (agent === 'resource' && action === 'generate') return '生成初稿'
  if (agent === 'resource' && action === 'patch') return '局部补丁修正'
  if (agent === 'resource' && action === 'rebut') return '全文修正'
  if (agent === 'resource' && action === 'retry') return '打回重写'
  if (agent === 'challenge' && action === 'critique') {
    return count ? `并行核查 ×${count}` : '并行核查'
  }
  if (agent === 'review' && action === 'verify') return '终审'
  return `${agent}.${action}`
}

export interface PipelineEvent {
  agent: string
  action: string
  status: string
  ts: string
  summary?: string
  duration_ms?: number
}

export interface RevisionItem {
  challenge_idx?: number
  risk?: string
  original_quote: string
  issue?: string
  kb_evidence?: string
  revised_span: string
  fix_summary?: string
}

export interface ChallengeItem {
  risk?: string
  quote?: string
  issue?: string
  kb_source?: string
}

interface AgentPipelineProps {
  pipeline: PipelineEvent[]
  review?: { status?: string; reasons?: string[]; mode?: string } | null
  revisions?: RevisionItem[]
  challenges?: ChallengeItem[]
  live?: boolean
  defaultExpanded?: boolean
}

const RISK_META: Record<string, { label: string; cls: string }> = {
  high: { label: '高风险', cls: 'status-danger' },
  medium: { label: '中风险', cls: 'status-warn' },
  low: { label: '低风险', cls: 'status-info' },
}

export default function AgentPipeline({
  pipeline,
  review,
  revisions,
  challenges,
  live = false,
  defaultExpanded = false,
}: AgentPipelineProps) {
  const [expanded, setExpanded] = useState(live || defaultExpanded)
  const [showRevisions, setShowRevisions] = useState(false)

  useEffect(() => {
    if (live) setExpanded(true)
  }, [live])

  if (!pipeline || pipeline.length === 0) return null

  const critiqueEvent = pipeline.find(
    (e) => e.agent === 'challenge' && e.action === 'critique'
  )
  const challengeCount = critiqueEvent
    ? parseInt((critiqueEvent.summary || '').match(/(\d+)/)?.[1] || '0', 10)
    : 0

  const totalMs = pipeline.reduce(
    (sum, e) => sum + (typeof e.duration_ms === 'number' ? e.duration_ms : 0),
    0
  )
  const totalLabel = totalMs > 0 ? formatDuration(totalMs) : null

  const reviewStatus = review?.status
  const reviewBadge = reviewStatus === 'pass'
    ? 'status-ok'
    : reviewStatus === 'reject'
      ? 'status-danger'
      : reviewStatus === 'degrade'
        ? 'status-warn'
        : null

  const hasRevisions = Array.isArray(revisions) && revisions.length > 0
  const hasChallenges = Array.isArray(challenges) && challenges.length > 0
  const revisionCount = hasRevisions ? revisions!.length : (hasChallenges ? challenges!.length : 0)

  return (
    <div
      className="mt-3 rounded-xl border p-3"
      style={{ background: 'var(--color-bg-secondary)', borderColor: 'var(--color-border)' }}
    >
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <button
          type="button"
          onClick={() => setExpanded((v) => !v)}
          className="flex items-center gap-2 text-sm text-left"
          style={{ color: 'var(--color-text-secondary)' }}
        >
          {live && (
            <span
              className="w-2 h-2 rounded-full animate-pulse shrink-0"
              style={{ background: 'var(--color-primary)' }}
            />
          )}
          <span>
            {live ? '正在执行多智能体协同…' : `多智能体协同过程 · ${pipeline.length} 个节点`}
            {totalLabel && !live ? ` · 共 ${totalLabel}` : ''}
            {review?.mode === 'deterministic_hard_rules' && !live ? ' · 硬规则放行' : ''}
          </span>
          <span style={{ color: 'var(--color-text-muted)' }}>
            {expanded ? '收起' : '展开'} ▾
          </span>
        </button>

        {revisionCount > 0 && !live && (
          <button
            type="button"
            onClick={() => setShowRevisions((v) => !v)}
            className="text-xs px-2.5 py-1 rounded-full font-medium transition-colors"
            style={{
              background: showRevisions ? 'var(--color-tint-lavender)' : 'transparent',
              color: 'var(--color-primary)',
              border: '1px solid var(--color-border)',
            }}
            aria-expanded={showRevisions}
          >
            {showRevisions
              ? '收起修订溯源'
              : hasRevisions
                ? `修正 ${revisionCount} 处 · 查看溯源`
                : `${revisionCount} 条质疑 · 查看应对`}
          </button>
        )}
      </div>

      {expanded && (
        <div className="mt-3 flex items-center gap-2 flex-wrap">
          {pipeline.map((evt, i) => {
            const isLast = i === pipeline.length - 1
            const color = AGENT_COLORS[evt.agent] || 'var(--color-text-muted)'
            const label = nodeLabel(evt.agent, evt.action, challengeCount)
            const initials = AGENT_INITIALS[evt.agent] || '?'
            const dur = formatDuration(evt.duration_ms)
            return (
              <div key={i} className="flex items-center gap-2">
                <PipelineNode
                  index={i}
                  color={color}
                  initials={initials}
                  label={label}
                  durationLabel={dur}
                  summary={evt.summary}
                  reviewBadge={isLast && !live ? reviewBadge : null}
                  pulsing={live && isLast}
                  expanded={expanded}
                />
                {!isLast && (
                  <span style={{ color: 'var(--color-text-muted)' }}>→</span>
                )}
              </div>
            )
          })}
        </div>
      )}

      {showRevisions && revisionCount > 0 && (
        <div className="mt-3 pt-3 border-t border-[var(--color-border-light)] space-y-2.5">
          <p className="text-xs font-medium" style={{ color: 'var(--color-text-secondary)' }}>
            {hasRevisions
              ? `辩论修订溯源（共局部修正 ${revisions!.length} 处）`
              : `辩论质疑与全文重写记录（共 ${challenges!.length} 条）`}
          </p>

          {hasRevisions
            ? revisions!.map((rev, i) => {
                const risk = RISK_META[String(rev.risk || 'medium').toLowerCase()] || RISK_META.medium
                return (
                  <div
                    key={i}
                    className="rounded-xl p-3 space-y-2"
                    style={{
                      background: 'var(--color-bg)',
                      border: '1px solid var(--color-border-light)',
                    }}
                  >
                    <div className="flex items-center gap-2">
                      <span className={`text-[11px] px-1.5 py-0.5 rounded-full font-medium ${risk.cls}`}>
                        {risk.label}
                      </span>
                      <span className="text-xs font-medium" style={{ color: 'var(--color-text)' }}>
                        修订 #{rev.challenge_idx ?? i + 1}
                      </span>
                    </div>

                    <div
                      className="rounded-lg px-3 py-2 text-xs leading-relaxed"
                      style={{ background: 'var(--color-tint-rose)', color: 'var(--color-text)' }}
                    >
                      <span className="font-semibold mr-1.5" style={{ color: 'var(--color-danger-text)' }}>
                        原风险表述
                      </span>
                      “{rev.original_quote}”
                    </div>

                    {(rev.issue || rev.kb_evidence) && (
                      <div
                        className="rounded-lg px-3 py-2 text-xs leading-relaxed space-y-0.5"
                        style={{ background: 'var(--color-tint-sky)', color: 'var(--color-text-secondary)' }}
                      >
                        {rev.issue && (
                          <p>
                            <span className="font-semibold mr-1.5" style={{ color: 'var(--color-warning-text)' }}>
                              质疑依据
                            </span>
                            {rev.issue}
                          </p>
                        )}
                        {rev.kb_evidence && (
                          <p>
                            <span className="font-semibold mr-1.5" style={{ color: 'var(--color-primary)' }}>
                              知识库出处
                            </span>
                            {rev.kb_evidence}
                          </p>
                        )}
                      </div>
                    )}

                    <div
                      className="rounded-lg px-3 py-2 text-xs leading-relaxed space-y-0.5"
                      style={{ background: 'var(--color-tint-mint)', color: 'var(--color-text)' }}
                    >
                      <p>
                        <span className="font-semibold mr-1.5" style={{ color: 'var(--color-success-text)' }}>
                          修正后定稿
                        </span>
                        {rev.revised_span}
                      </p>
                      {rev.fix_summary && (
                        <p className="text-[11px]" style={{ color: 'var(--color-text-secondary)' }}>
                          修改要点：{rev.fix_summary}
                        </p>
                      )}
                    </div>
                  </div>
                )
              })
            : challenges!.map((ch, i) => {
                const risk = RISK_META[String(ch.risk || 'medium').toLowerCase()] || RISK_META.medium
                return (
                  <div
                    key={i}
                    className="rounded-xl p-3 space-y-1.5"
                    style={{
                      background: 'var(--color-bg)',
                      border: '1px solid var(--color-border-light)',
                    }}
                  >
                    <div className="flex items-center gap-2">
                      <span className={`text-[11px] px-1.5 py-0.5 rounded-full font-medium ${risk.cls}`}>
                        {risk.label}
                      </span>
                      <span className="text-xs font-medium" style={{ color: 'var(--color-text)' }}>
                        质疑 #{i + 1}
                      </span>
                    </div>
                    {ch.quote && (
                      <div
                        className="rounded-lg px-3 py-1.5 text-xs"
                        style={{ background: 'var(--color-tint-rose)', color: 'var(--color-text)' }}
                      >
                        <span className="font-semibold mr-1" style={{ color: 'var(--color-danger-text)' }}>原文</span>
                        “{ch.quote}”
                      </div>
                    )}
                    <div
                      className="rounded-lg px-3 py-1.5 text-xs"
                      style={{ background: 'var(--color-tint-sky)', color: 'var(--color-text-secondary)' }}
                    >
                      <span className="font-semibold mr-1" style={{ color: 'var(--color-warning-text)' }}>问题</span>
                      {ch.issue}
                      {ch.kb_source ? `（参考：${ch.kb_source}）` : ''}
                    </div>
                  </div>
                )
              })}
        </div>
      )}
    </div>
  )
}

function PipelineNode({
  index,
  color,
  initials,
  label,
  durationLabel,
  summary,
  reviewBadge,
  pulsing,
  expanded,
}: {
  index: number
  color: string
  initials: string
  label: string
  durationLabel: string | null
  summary?: string
  reviewBadge: string | null
  pulsing: boolean
  expanded: boolean
}) {
  const [lit, setLit] = useState(pulsing)
  useEffect(() => {
    if (!expanded) return
    if (pulsing) {
      setLit(true)
      return
    }
    const reduceMotion = typeof window !== 'undefined' &&
      window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    const t = setTimeout(() => setLit(true), reduceMotion ? 0 : 120 * (index + 1))
    return () => clearTimeout(t)
  }, [expanded, index, pulsing])

  return (
    <div className="flex items-center gap-1.5" title={summary || label}>
      <div
        className={`w-7 h-7 rounded-full flex items-center justify-center text-xs font-semibold text-white agent-node ${lit ? 'active' : ''} ${pulsing ? 'animate-pulse' : ''}`}
        style={{ background: lit ? color : 'var(--color-border)' }}
      >
        {initials}
      </div>
      <div className="flex flex-col leading-tight">
        <span className="text-xs font-medium" style={{ color: 'var(--color-text)' }}>
          {label}
        </span>
        {durationLabel && (
          <span className="text-[10px] tabular" style={{ color: 'var(--color-text-muted)' }}>
            {durationLabel}
          </span>
        )}
      </div>
      {reviewBadge && (
        <span className={`text-[10px] px-1.5 py-0.5 rounded-full ${reviewBadge}`}>
          {reviewBadge === 'status-ok' ? '通过' : reviewBadge === 'status-danger' ? '打回' : '降级'}
        </span>
      )}
    </div>
  )
}
