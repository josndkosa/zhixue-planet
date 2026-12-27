import { useState, useEffect, useRef, useId } from 'react'
import mermaid from 'mermaid'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter'
import { oneLight, oneDark } from 'react-syntax-highlighter/dist/esm/styles/prism'
import { FileText, GitBranch, BookOpen, Video, Code, Lightbulb, ListChecks, GraduationCap, ChevronDown, ChevronUp, ExternalLink, CheckCircle2, XCircle, Loader2, Sparkles, ArrowDownCircle, ArrowUpCircle, RotateCcw } from 'lucide-react'
import { getBadgeText, getReviewBadge, getDebateBadge, getDifficultyBadge, type BadgeInfo } from './badgeLogic'
import { useStore } from '../../store/useStore'
import { learningAPI, resourceAPI } from '../../services/api'

mermaid.initialize({ startOnLoad: false, theme: 'default', securityLevel: 'strict' })

interface InteractiveQuestion {
  id: string
  type: 'choice' | 'truefalse'
  question: string
  options: string[]
  answer: number | boolean
  explanation?: string
  difficulty_tier?: 'easy' | 'medium' | 'hard'
  topic?: string
}

interface Resource {
  id?: string
  type: 'document' | 'mind_map' | 'exercises' | 'reading_material' | 'video_script' | 'code_case' | 'html_animation' | 'lab_guide' | 'quiz'
  title: string
  content: string
  metadata?: Record<string, any>
  // Batch 2.1：终审裁决 + 辩论记录（后端 chat.py 已附到 resource 对象）
  review?: { status?: string; reasons?: string[]; evidence?: any[] }
  debate?: { challenges?: { risk: string; quote: string; issue: string }[]; summary?: string }
  revisions?: any[]
}

interface ResourceCardProps {
  resource: Resource
  compact?: boolean
  initialExpanded?: boolean
  // Batch 2.1：允许从外层（MessageBubble）透传，避免依赖 resource 内嵌字段
  review?: any
  debate?: any
  domainId?: string
  onQuizComplete?: (scorePct: number, adaptiveAction: 'degrade' | 'consolidate' | 'advance') => void
}

const resourceIcons: Record<string, any> = {
  document: FileText,
  mind_map: GitBranch,
  exercises: BookOpen,
  reading_material: Lightbulb,
  video_script: Video,
  code_case: Code,
  html_animation: Video,
  lab_guide: ListChecks,
  quiz: GraduationCap,
}

// 色相与改造前逐类一致，仅从写死 hex 换成 token：
// color 走 ink 档（浅色主题深字、深色主题亮字），tint 随主题切换，
// 因此图标方块在暗色下不再是黑底上的浅色块。
const resourceColors: Record<string, { color: string; tint: string }> = {
  document: { color: 'var(--agent-resource-ink)', tint: 'var(--agent-resource-tint)' },
  mind_map: { color: 'var(--agent-orchestrator-ink)', tint: 'var(--agent-orchestrator-tint)' },
  exercises: { color: 'var(--agent-path-ink)', tint: 'var(--agent-path-tint)' },
  reading_material: { color: 'var(--agent-evaluate-ink)', tint: 'var(--color-tint-peach)' },
  video_script: { color: 'var(--agent-tutor-ink)', tint: 'var(--agent-tutor-tint)' },
  code_case: { color: 'var(--color-text-secondary)', tint: 'var(--color-tint-gray)' },
  html_animation: { color: 'var(--resource-html-ink)', tint: 'var(--resource-html-tint)' },
  lab_guide: { color: 'var(--agent-tutor-ink)', tint: 'var(--agent-tutor-tint)' },
  // Batch 1.2：quiz 与评估语义一致（评估/测验 → evaluate ink + peach tint）
  quiz: { color: 'var(--agent-evaluate-ink)', tint: 'var(--color-tint-peach)' },
}

const resourceTypeNames: Record<string, string> = {
  document: '学习文档',
  mind_map: '思维导图',
  exercises: '练习题目',
  reading_material: '拓展阅读',
  video_script: '视频脚本',
  code_case: '代码案例',
  html_animation: '教学动画',
  lab_guide: '实操指南',
  quiz: '分阶测试题',
}

function MermaidDiagram({ code }: { code: string }) {
  const id = useId().replace(/:/g, 'm')
  const ref = useRef<HTMLDivElement>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!ref.current) return
    let cancelled = false
    mermaid.render(id, code).then(({ svg }) => {
      if (!cancelled && ref.current) {
        ref.current.innerHTML = svg
        setError('')
      }
    }).catch((e) => {
      if (!cancelled) setError(e?.message || '渲染失败')
    })
    return () => { cancelled = true }
  }, [code, id])

  if (error) {
    return <pre className="text-xs p-3 rounded-lg" style={{ color: 'var(--color-danger)', background: 'var(--color-danger-tint)' }}>{error}</pre>
  }
  return <div ref={ref} className="flex justify-center overflow-x-auto py-2" />
}

function extractMermaidBlocks(content: string): string[] {
  const regex = /```mermaid\s*\n([\s\S]*?)```/g
  const blocks: string[] = []
  let match
  while ((match = regex.exec(content)) !== null) {
    blocks.push(match[1].trim())
  }
  return blocks
}

function extractHtmlContent(raw: string): string {
  // 大模型可能包裹 ```html ... ``` 围栏，取实际 HTML
  const doctypeIdx = raw.indexOf('<!DOCTYPE')
  if (doctypeIdx !== -1) {
    const htmlCloseIdx = raw.lastIndexOf('</html>')
    if (htmlCloseIdx !== -1) return raw.slice(doctypeIdx, htmlCloseIdx + 7)
    return raw.slice(doctypeIdx)
  }
  // 无 <!DOCTYPE：尝试剥开 markdown 围栏
  const stripped = raw.replace(/^```html?\s*\n?/i, '').replace(/\n?```\s*$/, '')
  if (stripped !== raw) return stripped
  return raw
}

function resourceBlob(resource: Resource): { blob: Blob; ext: string } {
  const isHtml = resource.type === 'html_animation'
  const body = isHtml ? extractHtmlContent(resource.content) : resource.content
  return {
    blob: new Blob([body], { type: isHtml ? 'text/html;charset=utf-8' : 'text/markdown;charset=utf-8' }),
    ext: isHtml ? 'html' : 'md',
  }
}

function openInNewWindow(resource: Resource) {
  const { blob } = resourceBlob(resource)
  const url = URL.createObjectURL(blob)
  window.open(url, '_blank')
  // 新窗口加载完才能回收，延迟释放
  setTimeout(() => URL.revokeObjectURL(url), 60000)
}

function downloadResource(resource: Resource) {
  const { blob, ext } = resourceBlob(resource)
  const url = URL.createObjectURL(blob)
  const name = (resource.title || resourceTypeNames[resource.type] || 'resource').replace(/[\\/:*?"<>|]/g, '_')
  const a = document.createElement('a')
  a.href = url
  a.download = `${name}.${ext}`
  a.click()
  URL.revokeObjectURL(url)
}

function MarkdownContent({ content, darkMode, maxHeightClass = 'max-h-96' }: { content: string; darkMode: boolean; maxHeightClass?: string }) {
  return (
    <div
      className={`${maxHeightClass} overflow-y-auto pr-1 text-sm leading-relaxed`}
      style={{ color: 'var(--color-text-secondary)' }}
    >
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          h1: ({ children, ...props }) => (
            <h1 className="text-lg font-bold mt-4 mb-2 pb-1 border-b border-[var(--color-border-light)]" style={{ color: 'var(--color-text)' }} {...props}>{children}</h1>
          ),
          h2: ({ children, ...props }) => (
            <h2 className="text-base font-semibold mt-4 mb-2 pb-1 border-b border-[var(--color-border-light)]" style={{ color: 'var(--color-text)' }} {...props}>{children}</h2>
          ),
          h3: ({ children, ...props }) => (
            <h3 className="text-sm font-semibold mt-3 mb-1.5" style={{ color: 'var(--color-text)' }} {...props}>{children}</h3>
          ),
          h4: ({ children, ...props }) => (
            <h4 className="text-sm font-medium mt-2.5 mb-1" style={{ color: 'var(--color-text)' }} {...props}>{children}</h4>
          ),
          p: ({ children, ...props }) => (
            <p className="mb-2.5 leading-relaxed" style={{ color: 'var(--color-text-secondary)' }} {...props}>{children}</p>
          ),
          ul: ({ children, ...props }) => (
            <ul className="list-disc pl-5 mb-2.5 space-y-1" style={{ color: 'var(--color-text-secondary)' }} {...props}>{children}</ul>
          ),
          ol: ({ children, ...props }) => (
            <ol className="list-decimal pl-5 mb-2.5 space-y-1" style={{ color: 'var(--color-text-secondary)' }} {...props}>{children}</ol>
          ),
          li: ({ children, ...props }) => (
            <li className="leading-relaxed" {...props}>{children}</li>
          ),
          strong: ({ children, ...props }) => (
            <strong className="font-semibold" style={{ color: 'var(--color-text)' }} {...props}>{children}</strong>
          ),
          a: ({ children, href, ...props }) => (
            <a href={href} target="_blank" rel="noopener noreferrer" className="underline underline-offset-2" style={{ color: 'var(--color-link)' }} {...props}>{children}</a>
          ),
          blockquote: ({ children, ...props }) => (
            <blockquote
              className="border-l-4 pl-3 py-1.5 my-2.5 rounded-r-lg text-xs sm:text-sm"
              style={{ background: 'var(--color-bg)', borderColor: 'var(--color-primary)', color: 'var(--color-text-secondary)' }}
              {...props}
            >
              {children}
            </blockquote>
          ),
          hr: () => <hr className="my-4 border-[var(--color-border-light)]" />,
          table: ({ children }) => (
            <div className="overflow-x-auto my-3 rounded-lg border border-[var(--color-border)]">
              <table className="w-full text-xs sm:text-sm border-collapse">{children}</table>
            </div>
          ),
          th: ({ children }) => (
            <th className="px-3 py-2 text-left font-semibold border-b border-[var(--color-border)]" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }}>{children}</th>
          ),
          td: ({ children }) => (
            <td className="px-3 py-2 border-t border-[var(--color-border-light)]" style={{ color: 'var(--color-text-secondary)' }}>{children}</td>
          ),
          pre: ({ children }) => <>{children}</>,
          code: ({ className, children, ...props }: any) => {
            const match = /language-([\w-]+)/.exec(className || '')
            const rawCode = String(children).replace(/\n$/, '')
            const isBlock = Boolean(match) || rawCode.includes('\n')
            if (!isBlock) {
              return (
                <code
                  className="px-1.5 py-0.5 rounded text-xs"
                  style={{ background: 'var(--color-tint-lavender)', color: 'var(--color-primary)', fontFamily: 'JetBrains Mono, Consolas, monospace' }}
                  {...props}
                >
                  {children}
                </code>
              )
            }
            const language = match ? match[1] : 'text'
            return (
              <div className="my-3 rounded-xl overflow-hidden border border-[var(--color-border)]">
                <div
                  className="flex items-center justify-between px-3 py-1 text-[11px] border-b border-[var(--color-border)]"
                  style={{ background: darkMode ? '#1e1e26' : 'var(--color-bg)', color: 'var(--color-text-muted)' }}
                >
                  <span className="uppercase tracking-wide font-mono">{language}</span>
                </div>
                <SyntaxHighlighter
                  style={darkMode ? oneDark : oneLight}
                  language={language}
                  PreTag="div"
                  customStyle={{
                    margin: 0,
                    borderRadius: 0,
                    fontSize: '0.82rem',
                    lineHeight: 1.55,
                    background: darkMode ? '#18181f' : '#fafafa',
                  }}
                >
                  {rawCode}
                </SyntaxHighlighter>
              </div>
            )
          },
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  )
}

function renderContent(resource: Resource, darkMode: boolean) {
  if (resource.type === 'html_animation') {
    return (
      <iframe
        sandbox="allow-scripts"
        srcDoc={extractHtmlContent(resource.content)}
        className="w-full rounded-lg border border-[var(--color-border)]"
        style={{ minHeight: 420, background: '#fff' }}
      />
    )
  }

  const mermaidBlocks = extractMermaidBlocks(resource.content)

  if (mermaidBlocks.length > 0) {
    // 提取 mermaid 块之外的文本
    const textParts = resource.content.split(/```mermaid\s*\n[\s\S]*?```/).filter(s => s.trim())
    return (
      <div className="space-y-4">
        {mermaidBlocks.map((code, i) => (
          <MermaidDiagram key={i} code={code} />
        ))}
        {textParts.length > 0 && (
          <MarkdownContent content={textParts.join('\n\n').trim()} darkMode={darkMode} maxHeightClass="max-h-72" />
        )}
      </div>
    )
  }

  return <MarkdownContent content={resource.content} darkMode={darkMode} maxHeightClass="max-h-96" />
}

// Batch 2.1：终审/辩论溯源徽章（Batch 2.3 起移入统一徽章行，仅展开时显示）。
// 终审通过 → 绿「✓ 通过终审」；终审打回 → 红「✗ 打回修改」；
// 存在质疑记录 → 橙「经 X 轮交叉验证 · 修正 Y 处」。
// 2026-08-22：D 方案修订后，SourceBadge 退回为只读信息徽章——质疑详情入口
// 改由徽章行右侧「N 条质疑」按钮承担（见 ResourceCard 渲染处）。
function SourceBadge({
  review,
  debate,
}: {
  review: any
  debate: any
}) {
  const badges: BadgeInfo[] = []
  const reviewBadge = getReviewBadge(review)
  if (reviewBadge) badges.push(reviewBadge)
  const debateBadge = getDebateBadge(debate)
  if (debateBadge) badges.push(debateBadge)
  if (badges.length === 0) return null

  const badgeClass: Record<string, string> = {
    success: 'status-ok',
    danger: 'status-danger',
    debate: 'status-warn',
  }

  return (
    <div className="flex items-center gap-1.5 flex-wrap">
      {badges.map((badge, i) => (
        <span
          key={i}
          className={`text-[12px] px-2 py-0.5 rounded-full font-medium whitespace-nowrap ${badgeClass[badge.color] || 'status-info'}`}
        >
          {badge.text}
        </span>
      ))}
    </div>
  )
}

// 2026-08-22 D 方案修订：质疑详情面板去除嵌套折叠结构，直接渲染 ChallengeDetails。
// 入口（徽章行右侧「N 条质疑」按钮）由 ResourceCard 渲染处承担。
// 保留 ChallengeDetails 作为质疑卡片的纯渲染组件，可复用。

// Batch 2.1：质疑/挑战详情（点击徽章展开后、正文渲染前展示），每条一行紧凑卡片
function ChallengeDetails({ challenges }: { challenges: { risk: string; quote: string; issue: string }[] }) {
  const riskLabel: Record<string, { text: string; cls: string }> = {
    high: { text: '高风险', cls: 'status-danger' },
    medium: { text: '中风险', cls: 'status-warn' },
    low: { text: '低风险', cls: 'status-info' },
  }

  return (
    <div className="mt-4 space-y-2">
      <p className="text-sm font-medium" style={{ color: 'var(--color-text-secondary)' }}>
        辩论质疑详情（{challenges.length} 条）
      </p>
      {challenges.map((challenge, i) => {
        const tag = riskLabel[challenge.risk] || { text: challenge.risk || '未知', cls: 'status-info' }
        return (
          <div
            key={i}
            className="rounded-lg px-3 py-2"
            style={{ background: 'var(--color-bg-secondary)', border: '1px solid var(--color-border)' }}
          >
            <div className="flex items-center gap-2 mb-1">
              <span className={`text-[12px] px-1.5 py-0.5 rounded-full font-medium ${tag.cls}`}>{tag.text}</span>
              <span className="text-sm font-medium" style={{ color: 'var(--color-text)' }}>质疑 {i + 1}</span>
            </div>
            <p className="text-sm leading-relaxed" style={{ color: 'var(--color-text-secondary)' }}>
              <span className="font-medium" style={{ color: 'var(--color-text-muted)' }}>原文：</span>
              “{challenge.quote}”
            </p>
            <p className="text-sm leading-relaxed mt-1" style={{ color: 'var(--color-text-secondary)' }}>
              <span className="font-medium" style={{ color: 'var(--color-text-muted)' }}>问题：</span>
              {challenge.issue}
            </p>
          </div>
        )
      })}
    </div>
  )
}

// Batch 1.2：quiz 分阶测试题三档徽章（初级/中级/高级）。
// Batch 2.3 起改放统一徽章行（仅展开时显示），与 SourceBadge / DifficultyIndicator 并列。
function QuizDifficultyBadges() {
  const tiers = [
    { label: '初级', cls: 'status-ok' },
    { label: '中级', cls: 'status-warn' },
    { label: '高级', cls: 'status-danger' },
  ]
  return (
    <div className="flex items-center gap-1" aria-label="分阶测试题难度档：初级、中级、高级">
      {tiers.map((tier) => (
        <span
          key={tier.label}
          className={`text-[12px] px-1.5 py-0.5 rounded-full font-medium whitespace-nowrap ${tier.cls}`}
        >
          {tier.label}
        </span>
      ))}
    </div>
  )
}

// Batch 2.3：统一难度档位徽章（读 resource.metadata.difficulty，缺失/未知不显示）。
// easy → 绿「● 入门」；medium → 黄「●● 中级」；hard → 红「●●● 进阶」。
// 颜色复用 status-ok / status-warn / status-danger（success/warning/danger 对应 tint 内聚在 CSS 类）。
function DifficultyIndicator({ difficulty }: { difficulty: 'easy' | 'medium' | 'hard' }) {
  const badge = getDifficultyBadge(difficulty)
  if (!badge) return null
  const badgeClass: Record<string, string> = {
    success: 'status-ok',
    warning: 'status-warn',
    danger: 'status-danger',
  }
  return (
    <span
      className={`text-[12px] px-2 py-0.5 rounded-full font-medium whitespace-nowrap ${badgeClass[badge.color] || 'status-info'}`}
    >
      难度：{badge.text}
    </span>
  )
}

function extractInteractiveQuestions(resource: Resource): InteractiveQuestion[] {
  const metaQs = resource.metadata?.interactive_questions
  if (Array.isArray(metaQs) && metaQs.length > 0) {
    return metaQs.filter((q: any) => q && q.question && Array.isArray(q.options) && q.options.length >= 2)
  }
  if (resource.type !== 'quiz' && resource.type !== 'exercises') return []
  // 兜底：从嵌入的 ```json 代码块提取
  const jsonMatch = resource.content.match(/```json\s*\n([\s\S]*?)```/i)
  if (jsonMatch) {
    try {
      const parsed = JSON.parse(jsonMatch[1].trim())
      const arr = Array.isArray(parsed) ? parsed : parsed?.questions
      if (Array.isArray(arr)) {
        const cleaned = arr
          .map((q: any, idx: number): InteractiveQuestion | null => {
            if (!q?.question) return null
            const opts = Array.isArray(q.options) ? q.options.map(String) : ['正确', '错误']
            const isTf = String(q.type || '').toLowerCase().includes('true') || String(q.type || '').includes('判断')
            return {
              id: String(q.id || `q-${idx + 1}`),
              type: isTf ? 'truefalse' : 'choice',
              question: String(q.question),
              options: isTf ? ['正确', '错误'] : opts,
              answer: isTf ? Boolean(q.answer === true || String(q.answer).includes('对') || String(q.answer).includes('正确')) : Number(q.answer),
              explanation: q.explanation ? String(q.explanation) : '',
              difficulty_tier: q.difficulty_tier || 'medium',
              topic: q.topic ? String(q.topic) : resource.title,
            }
          })
          .filter((x): x is InteractiveQuestion => x !== null && !Number.isNaN(x.answer))
        if (cleaned.length > 0) return cleaned
      }
    } catch { /* fallback to empty */ }
  }
  return []
}

function InteractiveQuizPanel({
  resource,
  questions,
  domainId,
  onQuizComplete,
}: {
  resource: Resource
  questions: InteractiveQuestion[]
  domainId?: string
  onQuizComplete?: (scorePct: number, adaptiveAction: 'degrade' | 'consolidate' | 'advance') => void
}) {
  const userId = useStore((s) => s.userId)
  const [answers, setAnswers] = useState<Record<string, number | boolean>>({})
  const [submitted, setSubmitted] = useState(false)
  const [reported, setReported] = useState(false)
  const [startTs] = useState(() => Date.now())
  const [followupLoading, setFollowupLoading] = useState(false)
  const [followupRes, setFollowupRes] = useState<Resource | null>(null)
  const [followupErr, setFollowupErr] = useState('')

  const answeredCount = Object.keys(answers).length
  const isCorrect = (q: InteractiveQuestion) => answers[q.id] === q.answer
  const correctCount = submitted ? questions.filter(isCorrect).length : 0
  const scorePct = submitted && questions.length > 0 ? Math.round((correctCount / questions.length) * 100) : 0
  const adaptiveAction: 'degrade' | 'consolidate' | 'advance' =
    scorePct < 60 ? 'degrade' : scorePct >= 85 ? 'advance' : 'consolidate'

  const handleSubmit = async () => {
    if (answeredCount === 0) return
    setSubmitted(true)
    const finalCorrect = questions.filter((q) => answers[q.id] === q.answer).length
    const finalPct = Math.round((finalCorrect / questions.length) * 100)
    const action: 'degrade' | 'consolidate' | 'advance' =
      finalPct < 60 ? 'degrade' : finalPct >= 85 ? 'advance' : 'consolidate'
    onQuizComplete?.(finalPct, action)

    // 自动上报微测验记录回流掌握度
    const durationSec = Math.max(5, Math.round((Date.now() - startTs) / 1000))
    try {
      await learningAPI.recordExam({
        action: 'exam_completed',
        resource_type: resource.type,
        resource_id: String(resource.id || resource.title).slice(0, 64),
        duration: durationSec,
        details: {
          mode: 'interactive_card_quiz',
          topic: resource.metadata?.topic || resource.title,
          score_pct: finalPct,
          correct_count: finalCorrect,
          total_count: questions.length,
          adaptive_action: action,
        },
      })
      setReported(true)
    } catch { /* 静默 */ }
  }

  const handleTriggerAdaptive = async (mode: 'degrade' | 'advance') => {
    if (!userId || followupLoading) return
    setFollowupLoading(true)
    setFollowupErr('')
    try {
      const topic = String(resource.metadata?.topic || resource.title || '当前知识点')
      const res = await resourceAPI.generateResource(
        userId,
        mode === 'degrade' ? 'document' : 'lab_guide',
        mode === 'degrade' ? `${topic}（通俗降维重讲）` : `${topic}（进阶工程挑战）`,
        {
          difficulty: mode === 'degrade' ? 'easy' : 'hard',
          adapt_mode: mode,
          ...(domainId || resource.metadata?.domain_id ? { domain_id: domainId || resource.metadata?.domain_id } : {}),
        },
      )
      const data = res.data || {}
      if (data.status === 'config_error' || !data.content) {
        setFollowupErr(data.message || '生成失败，请检查模型配置')
        return
      }
      setFollowupRes({
        id: data.id ? String(data.id) : undefined,
        type: data.resource_type || (mode === 'degrade' ? 'document' : 'lab_guide'),
        title: data.title || topic,
        content: data.content,
        metadata: data.metadata,
        review: data.review,
        debate: data.debate,
        revisions: data.revisions,
      })
    } catch (e: any) {
      setFollowupErr(e?.response?.data?.detail || '自适应资源生成失败，请稍后重试')
    } finally {
      setFollowupLoading(false)
    }
  }

  const tierLabel = (tier?: string) =>
    tier === 'easy' ? { text: '初级', cls: 'status-ok' } : tier === 'hard' ? { text: '高级', cls: 'status-danger' } : { text: '中级', cls: 'status-warn' }

  return (
    <div className="space-y-3">
      {questions.map((q, idx) => {
        const picked = answers[q.id]
        const right = submitted && picked === q.answer
        const wrong = submitted && picked !== undefined && picked !== q.answer
        const tier = tierLabel(q.difficulty_tier)
        return (
          <div
            key={q.id}
            className="rounded-xl p-3.5 border transition-colors"
            style={{
              background: 'var(--color-bg)',
              borderColor: submitted ? (right ? 'var(--color-success)' : wrong ? 'var(--color-danger)' : 'var(--color-border)') : 'var(--color-border)',
            }}
          >
            <div className="flex items-start justify-between gap-2 mb-2.5">
              <p className="text-sm font-medium leading-relaxed" style={{ color: 'var(--color-text)' }}>
                {idx + 1}. {q.question}
              </p>
              <span className={`text-[11px] px-2 py-0.5 rounded-full shrink-0 ${tier.cls}`}>{tier.text}</span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              {q.options.map((opt, optIdx) => {
                const optionValue = q.type === 'truefalse' ? (optIdx === 0) : optIdx
                const isSelected = picked === optionValue
                const isRightOpt = submitted && optionValue === q.answer
                const isWrongPick = submitted && isSelected && optionValue !== q.answer
                let bg = 'var(--color-bg-secondary)'
                let border = 'var(--color-border-light)'
                let color = 'var(--color-text-secondary)'
                if (isRightOpt) {
                  bg = 'var(--color-tint-mint)'; border = 'var(--color-success)'; color = 'var(--color-success)'
                } else if (isWrongPick) {
                  bg = 'var(--color-tint-rose)'; border = 'var(--color-danger)'; color = 'var(--color-danger)'
                } else if (isSelected) {
                  bg = 'var(--color-tint-lavender)'; border = 'var(--color-primary)'; color = 'var(--color-primary)'
                }
                return (
                  <button
                    key={optIdx}
                    type="button"
                    disabled={submitted}
                    onClick={() => setAnswers((prev) => ({ ...prev, [q.id]: optionValue }))}
                    className="text-left text-xs sm:text-sm px-3 py-2 rounded-lg border transition-all flex items-center gap-2 disabled:cursor-default"
                    style={{ background: bg, borderColor: border, color }}
                  >
                    <span className="font-semibold shrink-0">
                      {q.type === 'truefalse' ? (optIdx === 0 ? '√' : '×') : String.fromCharCode(65 + optIdx)}.
                    </span>
                    <span className="flex-1">{opt}</span>
                    {isRightOpt && <CheckCircle2 size={14} className="shrink-0" />}
                    {isWrongPick && <XCircle size={14} className="shrink-0" />}
                  </button>
                )
              })}
            </div>
            {submitted && (q.explanation || wrong || picked === undefined) && (
              <div className="mt-2.5 text-xs px-3 py-2 rounded-lg leading-relaxed" style={{ background: 'var(--color-bg-secondary)', color: 'var(--color-text-secondary)' }}>
                <span className="font-semibold" style={{ color: right ? 'var(--color-success)' : 'var(--color-danger)' }}>
                  {right ? '回答正确！' : '参考解析：'}
                </span>
                {q.explanation || `正确答案为：${q.type === 'truefalse' ? (q.answer ? '正确' : '错误') : String.fromCharCode(65 + Number(q.answer))}`}
              </div>
            )}
          </div>
        )
      })}

      {/* 操作与判分反馈栏 */}
      {!submitted ? (
        <div className="flex items-center justify-between gap-3 pt-1">
          <span className="text-xs" style={{ color: 'var(--color-text-muted)' }}>
            已作答 {answeredCount} / {questions.length} 题
          </span>
          <button
            type="button"
            disabled={answeredCount === 0}
            onClick={handleSubmit}
            className="btn-primary px-4 py-2 text-xs rounded-lg disabled:opacity-40"
          >
            提交判分并更新掌握度
          </button>
        </div>
      ) : (
        <div
          className="rounded-xl p-4 border space-y-3"
          style={{
            background: adaptiveAction === 'degrade' ? 'var(--color-tint-peach)' : adaptiveAction === 'advance' ? 'var(--color-tint-mint)' : 'var(--color-tint-lavender)',
            borderColor: 'var(--color-border)',
          }}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="text-sm font-semibold" style={{ color: 'var(--color-text)' }}>
              本次微测得分：{correctCount} / {questions.length}（{scorePct}%）
              {reported && (
                <span className="ml-2 text-[11px] font-normal px-2 py-0.5 rounded-full" style={{ background: 'var(--color-bg)', color: 'var(--color-success)' }}>
                  已回流更新掌握度
                </span>
              )}
            </div>
            <button
              type="button"
              onClick={() => { setAnswers({}); setSubmitted(false); setFollowupRes(null); setFollowupErr('') }}
              className="inline-flex items-center gap-1 text-xs px-2.5 py-1 rounded-lg border"
              style={{ borderColor: 'var(--color-border)', color: 'var(--color-text-secondary)', background: 'var(--color-bg)' }}
            >
              <RotateCcw size={12} /> 重做
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {adaptiveAction === 'degrade' && (
              <button
                type="button"
                disabled={followupLoading}
                onClick={() => handleTriggerAdaptive('degrade')}
                className="inline-flex items-center gap-1.5 text-xs font-medium px-3.5 py-2 rounded-lg text-white disabled:opacity-50"
                style={{ background: 'var(--color-warning)' }}
              >
                {followupLoading ? <Loader2 size={14} className="animate-spin" /> : <ArrowDownCircle size={14} />}
                掌握度偏低：一键生成降维通俗重讲
              </button>
            )}
            {adaptiveAction === 'advance' && (
              <button
                type="button"
                disabled={followupLoading}
                onClick={() => handleTriggerAdaptive('advance')}
                className="inline-flex items-center gap-1.5 text-xs font-medium px-3.5 py-2 rounded-lg text-white disabled:opacity-50"
                style={{ background: 'var(--color-success)' }}
              >
                {followupLoading ? <Loader2 size={14} className="animate-spin" /> : <ArrowUpCircle size={14} />}
                掌握扎实：一键生成进阶工程挑战
              </button>
            )}
            {adaptiveAction === 'consolidate' && (
              <span className="inline-flex items-center gap-1.5 text-xs" style={{ color: 'var(--color-text-secondary)' }}>
                <Sparkles size={13} style={{ color: 'var(--color-primary)' }} />
                基础已掌握，可复盘解析后挑战更高难度题目。
              </span>
            )}
          </div>
          {followupErr && <p className="text-xs" style={{ color: 'var(--color-danger)' }}>{followupErr}</p>}
        </div>
      )}

      {followupRes && (
        <div className="pt-2">
          <p className="text-xs font-medium mb-2" style={{ color: 'var(--color-primary)' }}>
            已为你动态生成自适应配套资源（已通过受控网关与辩论终审）：
          </p>
          <ResourceCard resource={followupRes} initialExpanded domainId={domainId} />
        </div>
      )}
    </div>
  )
}

export default function ResourceCard({ resource, compact = false, initialExpanded = false, review, debate, domainId, onQuizComplete }: ResourceCardProps) {
  const darkMode = useStore((s) => s.darkMode)
  const [expanded, setExpanded] = useState(initialExpanded)
  // 2026-08-22：质疑详情改为徽章点击后展开的可折叠面板，与 ResourceCard 整体 expanded 解耦
  // 用户折叠 ResourceCard 再展开后，质疑面板状态保留
  const [showChallenges, setShowChallenges] = useState(false)
  const interactiveQuestions = extractInteractiveQuestions(resource)
  const hasInteractiveQuiz = interactiveQuestions.length > 0
  const [viewMode, setViewMode] = useState<'interactive' | 'raw'>(hasInteractiveQuiz ? 'interactive' : 'raw')
  const Icon = resourceIcons[resource.type] || FileText
  const { color, tint } = resourceColors[resource.type] || resourceColors.document
  // Batch 2.1：顶层 prop 优先，回落 resource 内嵌字段；低风险类型 debate 为 undefined → 无徽章
  const reviewData = review ?? resource.review
  const debateData = debate ?? resource.debate
  const challengeCount = Array.isArray(debateData?.challenges) ? debateData.challenges.length : 0
  const showBadges = getBadgeText(reviewData, debateData) !== null

  if (compact) {
    return (
      <div
        className="flex items-center gap-3 p-3 rounded-xl cursor-pointer transition-colors"
        style={{ background: 'var(--color-bg)', border: '1px solid var(--color-border)' }}
      >
        <div
          className="w-9 h-9 rounded-lg flex items-center justify-center shrink-0"
          style={{ background: tint }}
        >
          <Icon size={16} style={{ color }} />
        </div>
        <div className="flex-1 min-w-0">
          <p className="text-sm font-medium truncate" style={{ color: 'var(--color-text)' }}>{resource.title}</p>
          <p className="text-xs" style={{ color: 'var(--color-text-muted)' }}>{resourceTypeNames[resource.type]}</p>
        </div>
      </div>
    )
  }

  return (
    <div className="card card-lift overflow-hidden p-0">
      <div className="resource-cover-bar" />
      <div
        className="flex items-center justify-between p-4 cursor-pointer select-none"
        onClick={() => setExpanded(!expanded)}
      >
        <div className="flex items-center gap-3">
          <div
            className="w-10 h-10 rounded-lg flex items-center justify-center"
            style={{ background: tint }}
          >
            <Icon size={20} style={{ color }} />
          </div>
          <div>
            <h4 className="text-sm font-medium" style={{ color: 'var(--color-text)' }}>{resource.title}</h4>
            <p className="text-xs" style={{ color: 'var(--color-text-muted)' }}>{resourceTypeNames[resource.type]}</p>
          </div>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <div className="p-2 rounded-lg transition-colors" style={{ color: 'var(--color-text-muted)' }}>
            {expanded ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
          </div>
        </div>
      </div>

      {expanded && (
        <div className="px-4 pb-4 border-t border-[var(--color-border)]">
          {/* Batch 2.3 + 2026-08-22 D 方案：统一徽章行（仅展开时显示）——
              左侧徽章（辩论溯源 + quiz 三档 + 难度档位），右侧质疑入口胶囊按钮（仅 challengeCount>0 时出现） */}
          {(showBadges || resource.type === 'quiz' || resource.metadata?.difficulty) && (
            <div className="flex items-center justify-between gap-2 flex-wrap mt-3">
              <div className="flex items-center gap-2 flex-wrap">
                {showBadges && (
                  <SourceBadge review={reviewData} debate={debateData} />
                )}
                {resource.type === 'quiz' && <QuizDifficultyBadges />}
                {resource.metadata?.difficulty && <DifficultyIndicator difficulty={resource.metadata.difficulty} />}
              </div>
              {challengeCount > 0 && (
                <button
                  onClick={(e) => {
                    e.stopPropagation()
                    setShowChallenges(v => !v)
                  }}
                  className="flex items-center gap-1 text-sm font-medium px-2.5 py-1 rounded-full whitespace-nowrap transition-colors"
                  style={{
                    background: showChallenges ? 'var(--color-bg-secondary)' : 'transparent',
                    color: 'var(--color-text-secondary)',
                    border: '1px solid var(--color-border)',
                  }}
                  aria-expanded={showChallenges}
                  aria-label={`${showChallenges ? '收起' : '展开'} ${challengeCount} 条质疑详情`}
                >
                  {showChallenges ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
                  {showChallenges ? '收起质疑' : `${challengeCount} 条质疑`}
                </button>
              )}
            </div>
          )}
          {showChallenges && challengeCount > 0 && <ChallengeDetails challenges={debateData.challenges} />}
          {hasInteractiveQuiz && (
            <div className="flex items-center gap-2 mt-3">
              <button
                type="button"
                onClick={() => setViewMode('interactive')}
                className="text-xs px-3 py-1 rounded-full font-medium transition-colors"
                style={{
                  background: viewMode === 'interactive' ? 'var(--color-primary)' : 'var(--color-bg)',
                  color: viewMode === 'interactive' ? '#fff' : 'var(--color-text-secondary)',
                  border: '1px solid var(--color-border)',
                }}
              >
                互动答题模式（{interactiveQuestions.length} 题）
              </button>
              <button
                type="button"
                onClick={() => setViewMode('raw')}
                className="text-xs px-3 py-1 rounded-full font-medium transition-colors"
                style={{
                  background: viewMode === 'raw' ? 'var(--color-primary)' : 'var(--color-bg)',
                  color: viewMode === 'raw' ? '#fff' : 'var(--color-text-secondary)',
                  border: '1px solid var(--color-border)',
                }}
              >
                查看完整原文
              </button>
            </div>
          )}
          <div className="mt-4">
            {hasInteractiveQuiz && viewMode === 'interactive' ? (
              <InteractiveQuizPanel
                resource={resource}
                questions={interactiveQuestions}
                domainId={domainId}
                onQuizComplete={onQuizComplete}
              />
            ) : (
              renderContent(resource, darkMode)
            )}
          </div>
          <div className="mt-4 flex items-center gap-2">
            <button className="btn-ghost text-xs" onClick={() => openInNewWindow(resource)}>
              <ExternalLink size={14} />
              新窗口打开
            </button>
            <button className="btn-ghost text-xs" onClick={() => downloadResource(resource)}>
              <FileText size={14} />
              下载
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
