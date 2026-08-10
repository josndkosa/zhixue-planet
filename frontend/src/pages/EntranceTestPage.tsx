import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowRight, ArrowLeft, Check, BookOpen, GraduationCap } from 'lucide-react'
import { useStore } from '../store/useStore'
import { profileAPI } from '../services/api'

interface StaticQuestion {
  id: string
  chapter: string
  topic: string
  stem: string
  options: string[]
}

export default function EntranceTestPage() {
  const navigate = useNavigate()
  const userId = useStore((s) => s.userId)

  const [loading, setLoading] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const [questions, setQuestions] = useState<StaticQuestion[]>([])
  const [answers, setAnswers] = useState<Record<string, string>>({})
  const [result, setResult] = useState<{
    score: number
    total: number
    prior_knowledge: Record<string, string>
  } | null>(null)

  useEffect(() => {
    if (!userId) {
      navigate('/login', { replace: true })
      return
    }
    (async () => {
      try {
        const res = await profileAPI.getEntranceQuestions(userId)
        setQuestions(res.data.static_questions || [])
      } catch (e: any) {
        setError(e.response?.data?.detail || '加载测评题失败')
      } finally {
        setLoading(false)
      }
    })()
  }, [userId, navigate])

  const handleSubmit = async () => {
    if (!userId) return
    if (Object.keys(answers).length < questions.length) {
      setError(`请答完所有 ${questions.length} 道题（已答 ${Object.keys(answers).length}）`)
      return
    }
    setError('')
    setSubmitting(true)
    try {
      const staticAnswers = Object.entries(answers).map(([question_id, answer]) => ({
        question_id,
        answer,
      }))
      const res = await profileAPI.submitEntranceTest(userId, staticAnswers, [])
      setResult({
        score: res.data.score,
        total: res.data.total,
        prior_knowledge: res.data.prior_knowledge,
      })
    } catch (e: any) {
      setError(e.response?.data?.detail || '提交失败，请重试')
    } finally {
      setSubmitting(false)
    }
  }

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center" style={{ background: 'var(--color-bg-secondary)' }}>
        <div className="text-sm" style={{ color: 'var(--color-text-muted)' }}>测评题加载中...</div>
      </div>
    )
  }

  // 结果展示
  if (result) {
    return (
      <div className="min-h-screen flex items-center justify-center px-4 py-8" style={{ background: 'var(--color-bg-secondary)' }}>
        <div className="w-full max-w-xl bg-white rounded-xl border border-[var(--color-border)] p-8">
          <div className="flex items-center gap-2 mb-6">
            <Check size={20} style={{ color: 'var(--color-success)' }} />
            <h1 className="text-xl font-semibold" style={{ color: 'var(--color-text)' }}>测评完成</h1>
          </div>
          <div className="mb-6 p-4 rounded-lg" style={{ background: 'var(--color-tint-mint)' }}>
            <div className="text-2xl font-semibold" style={{ color: 'var(--color-success)' }}>
              {result.score} / {result.total}
            </div>
            <div className="text-xs mt-1" style={{ color: 'var(--color-text-secondary)' }}>
              正确率 {(result.score / result.total * 100).toFixed(0)}%
            </div>
          </div>
          <h2 className="text-sm font-medium mb-3" style={{ color: 'var(--color-text-secondary)' }}>
            你的先验画像已写入：
          </h2>
          <div className="space-y-2 mb-6">
            {Object.entries(result.prior_knowledge).map(([k, v]) => (
              <div key={k} className="flex items-center justify-between px-3 py-2 rounded-lg" style={{ background: 'var(--color-bg-secondary)' }}>
                <span className="text-xs font-mono" style={{ color: 'var(--color-text-muted)' }}>{k}</span>
                <span className="text-sm font-medium" style={{ color: 'var(--color-text)' }}>{v}</span>
              </div>
            ))}
          </div>
          <button
            onClick={() => navigate('/chat')}
            className="btn-primary w-full py-3 flex items-center justify-center gap-2"
          >
            进入学习对话 <ArrowRight size={18} />
          </button>
        </div>
      </div>
    )
  }

  return (
    <div className="min-h-screen px-4 py-8" style={{ background: 'var(--color-bg-secondary)' }}>
      <div className="max-w-2xl mx-auto">
        <div className="flex items-center gap-2 mb-6">
          <GraduationCap size={20} style={{ color: 'var(--color-primary)' }} />
          <h1 className="text-xl font-semibold" style={{ color: 'var(--color-text)' }}>入学摸底测评</h1>
          <span className="ml-auto text-xs px-2 py-1 rounded-full" style={{ background: 'var(--color-tint-lavender)', color: 'var(--color-primary)' }}>
            6 题 · 约 3 分钟
          </span>
        </div>

        {error && (
          <div className="mb-4 px-4 py-3 rounded-lg text-sm" style={{ background: 'var(--color-danger-tint)', color: 'var(--color-danger-text)' }}>
            {error}
          </div>
        )}

        <div className="space-y-4">
          {questions.map((q, idx) => (
            <div key={q.id} className="bg-white rounded-xl border border-[var(--color-border)] p-6">
              <div className="flex items-start gap-2 mb-3">
                <BookOpen size={16} className="shrink-0 mt-0.5" style={{ color: 'var(--agent-resource)' }} />
                <div>
                  <div className="text-xs mb-1" style={{ color: 'var(--color-text-muted)' }}>
                    第 {idx + 1} 题 · {q.chapter} · {q.topic}
                  </div>
                  <div className="text-sm font-medium" style={{ color: 'var(--color-text)' }}>{q.stem}</div>
                </div>
              </div>
              <div className="space-y-2 mt-4">
                {q.options.map((opt, i) => {
                  const letter = String.fromCharCode(65 + i)  // A/B/C/D
                  const selected = answers[q.id] === letter
                  return (
                    <button
                      key={i}
                      type="button"
                      onClick={() => setAnswers({ ...answers, [q.id]: letter })}
                      className="w-full text-left px-4 py-2 rounded-lg text-sm transition-colors"
                      style={{
                        background: selected ? 'var(--color-tint-lavender)' : 'var(--color-bg-secondary)',
                        border: `1px solid ${selected ? 'var(--color-primary)' : 'var(--color-border)'}`,
                        color: 'var(--color-text)',
                      }}
                    >
                      <span className="font-mono mr-2" style={{ color: 'var(--color-primary)' }}>{letter}.</span>
                      {opt}
                    </button>
                  )
                })}
              </div>
            </div>
          ))}
        </div>

        <div className="mt-6 flex gap-3">
          <button
            onClick={() => navigate('/chat')}
            className="px-6 py-3 rounded-lg text-sm flex items-center gap-2"
            style={{ background: 'var(--color-bg-secondary)', color: 'var(--color-text-secondary)', border: '1px solid var(--color-border)' }}
          >
            <ArrowLeft size={16} /> 跳过
          </button>
          <button
            onClick={handleSubmit}
            disabled={submitting}
            className="btn-primary flex-1 py-3 flex items-center justify-center gap-2 disabled:opacity-50"
          >
            {submitting ? (
              <div className="w-5 h-5 border-2 border-white/30 border-t-white rounded-full animate-spin" />
            ) : (
              <>
                提交测评 <ArrowRight size={18} />
              </>
            )}
          </button>
        </div>
      </div>
    </div>
  )
}
