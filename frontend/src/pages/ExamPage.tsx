import { useState, useRef, useEffect, Fragment } from 'react'
import { Radar, RadarChart, PolarGrid, PolarAngleAxis, PolarRadiusAxis, ResponsiveContainer } from 'recharts'
import { BookOpen, CheckCircle2, XCircle, ChevronRight, RotateCcw, ClipboardCheck, Trophy, AlertCircle, Camera, Sparkles, Loader2, Lightbulb, Zap, ListChecks } from 'lucide-react'
import allQuestions from '../data/exam-questions.json'
import { saveExamRecord } from '../utils/examHistory'
import { getCourseColor } from '../utils/courseColors'
import { useStore } from '../store/useStore'
import { POSTURE_PRIVACY_NOTE } from '../config'
import { browserPosture } from '../services/browserPosture'
import type { PostureResult } from '../services/postureGeometry'
import { examAPI, resourceAPI, learningAPI } from '../services/api'
import ResourceCard from '../components/Resources/ResourceCard'
import AgentPipeline from '../components/Chat/AgentPipeline'
import { gsap } from 'gsap'
import { useGSAP } from '@gsap/react'

interface AdaptiveDecision {
  topic: string
  mastery: number
  action: 'degrade' | 'consolidate' | 'advance'
  rationale: string
}

interface Question {
  id: string
  courseId: string
  courseName: string
  dimension: string
  type: 'choice' | 'truefalse' | 'shortanswer'
  difficulty: 'easy' | 'medium' | 'hard'
  question: string
  options?: string[]
  answer: number | boolean
  keywords?: string[]
  sampleAnswer?: string
}

const courseNames: Record<string, string> = {
  'ai-basics': 'AI 基础',
  'python-basics': 'Python 基础',
  'data-structures': '数据结构',
  'machine-learning': '机器学习',
  'deep-learning': '深度学习',
  'nlp': '自然语言处理',
  'computer-vision': '计算机视觉',
  'recommend-search': '推荐与搜索',
}

const difficultyConfig = {
  easy: { label: '简单', desc: '仅选择题', color: 'var(--color-success)', icon: '●' },
  medium: { label: '中等', desc: '选择 + 判断', color: 'var(--color-warning)', icon: '●●' },
  hard: { label: '困难', desc: '选择 + 判断 + 简答', color: 'var(--color-danger)', icon: '●●●' },
}

type Phase = 'difficulty' | 'select' | 'quiz' | 'result'

function isCorrect(q: Question, userAnswer: unknown): boolean {
  if (q.type === 'choice') return userAnswer === q.answer
  if (q.type === 'truefalse') return userAnswer === q.answer
  if (q.type === 'shortanswer' && q.keywords) {
    const text = ((userAnswer as string) || '').toLowerCase()
    return q.keywords.filter(k => text.includes(k.toLowerCase())).length >= Math.ceil(q.keywords.length * 0.4)
  }
  return false
}

export default function ExamPage() {
  const userId = useStore((s) => s.userId)
  const [phase, setPhase] = useState<Phase>('difficulty')
  const [difficulty, setDifficulty] = useState<'easy' | 'medium' | 'hard'>('easy')
  const [selectedCourses, setSelectedCourses] = useState<string[]>([])
  const [questions, setQuestions] = useState<Question[]>([])
  const [currentIndex, setCurrentIndex] = useState(0)
  const [answers, setAnswers] = useState<Record<string, unknown>>({})
  const [showAnswer, setShowAnswer] = useState(false)
  const [shortAnswerInput, setShortAnswerInput] = useState('')
  const [postureScore, setPostureScore] = useState<number>(0)
  const [postureAvailable, setPostureAvailable] = useState(false)
  const [postureError, setPostureError] = useState<string | null>(null)
  const [postureStartFailed, setPostureStartFailed] = useState(false)
  const [postureStartError, setPostureStartError] = useState<string | null>(null)
  const [postureLive, setPostureLive] = useState<PostureResult | null>(null)
  const [showPosturePreview, setShowPosturePreview] = useState(false)
  const [fetchingPosture, setFetchingPosture] = useState(false)
  const posturePreviewRef = useRef<HTMLVideoElement | null>(null)
  type GeneratedAdaptResource = {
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
  const [availableCourses, setAvailableCourses] = useState<Array<{ id: string; title: string }>>(() =>
    Object.entries(courseNames).map(([id, title]) => ({ id, title }))
  )
  const [loadingQuestions, setLoadingQuestions] = useState(false)
  const [decisions, setDecisions] = useState<AdaptiveDecision[]>([])
  const [generating, setGenerating] = useState<string | null>(null)
  const [generated, setGenerated] = useState<Record<string, GeneratedAdaptResource>>({})
  const resultScoresRef = useRef<HTMLDivElement>(null)
  // 考试开始时间，用于 report 里"学习时长"统计
  const examStartRef = useRef<number>(0)

  // 离开考试页时释放浏览器摄像头资源
  useEffect(() => {
    return () => {
      browserPosture.stop()
    }
  }, [])

  // 预览开关变化时绑定或解绑本地 <video> 元素
  useEffect(() => {
    if (showPosturePreview && phase === 'quiz') {
      browserPosture.attachPreview(posturePreviewRef.current)
    } else {
      browserPosture.attachPreview(null)
    }
  }, [showPosturePreview, phase])

  // 优先从后端数据库加载课程列表，异常时回退内置静态映射
  useEffect(() => {
    let active = true
    learningAPI.getCourses()
      .then((res) => {
        if (!active) return
        const apiCourses = (res.data?.courses || []) as Array<{ id: string; title: string }>
        if (apiCourses.length > 0) {
          setAvailableCourses(apiCourses.map((c) => ({ id: c.id, title: c.title })))
        }
      })
      .catch(() => {})
    return () => { active = false }
  }, [])

  // Result 阶段 3 张大数字 count-up — §4.6（无 ScrollTrigger，phase 切换即触发）
  useGSAP(() => {
    if (phase !== 'result') return
    if (!resultScoresRef.current) return
    const counters = resultScoresRef.current.querySelectorAll('.count-num')
    counters.forEach((el) => {
      const target = Number((el as HTMLElement).dataset.target) || 0
      el.textContent = '0'
      const obj = { val: 0 }
      gsap.to(obj, {
        val: target,
        duration: 1.2,
        ease: 'expo.out',
        snap: { val: 1 },
        onUpdate: () => { el.textContent = String(Math.round(obj.val)) },
      })
    })
  }, { dependencies: [phase] })

  const toggleCourse = (id: string) => {
    setSelectedCourses(prev =>
      prev.includes(id) ? prev.filter(c => c !== id) : [...prev, id]
    )
  }

  const startExam = async () => {
    if (selectedCourses.length === 0 || loadingQuestions) return
    setLoadingQuestions(true)
    let sourceQuestions: Question[] = allQuestions as Question[]
    try {
      const res = await learningAPI.getExamQuestions({ course_ids: selectedCourses })
      const apiQs = res.data?.questions
      if (Array.isArray(apiQs) && apiQs.length > 0) {
        sourceQuestions = apiQs.map((q: any) => ({
          id: String(q.id),
          courseId: q.courseId || q.course_id,
          courseName: q.courseName || q.course_name,
          dimension: q.dimension,
          type: q.type,
          difficulty: q.difficulty,
          question: q.question,
          options: q.options || undefined,
          answer: q.answer,
          keywords: q.keywords || undefined,
          sampleAnswer: q.sampleAnswer ?? q.sample_answer ?? undefined,
        }))
      }
    } catch {
      // 网络异常时回退本地静态题库 JSON
      sourceQuestions = allQuestions as Question[]
    } finally {
      setLoadingQuestions(false)
    }

    const pool = sourceQuestions.filter(
      q => selectedCourses.includes(q.courseId) &&
        (difficulty === 'easy' ? q.difficulty === 'easy'
          : difficulty === 'medium' ? (q.difficulty === 'easy' || q.difficulty === 'medium')
            : true)
    )
    let selected: Question[] = []
    for (const courseId of selectedCourses) {
      const courseQs = pool.filter(q => q.courseId === courseId)
      let picked: Question[] = []
      if (difficulty === 'easy') {
        picked = courseQs.filter(q => q.type === 'choice').slice(0, 5)
      } else if (difficulty === 'medium') {
        const choices = courseQs.filter(q => q.type === 'choice').slice(0, 3)
        const tf = courseQs.filter(q => q.type === 'truefalse').slice(0, 2)
        picked = [...choices, ...tf]
      } else {
        const choices = courseQs.filter(q => q.type === 'choice').slice(0, 2)
        const tf = courseQs.filter(q => q.type === 'truefalse').slice(0, 2)
        const sa = courseQs.filter(q => q.type === 'shortanswer').slice(0, 1)
        picked = [...choices, ...tf, ...sa]
      }
      selected = [...selected, ...picked]
    }
    selected.sort(() => Math.random() - 0.5)
    setQuestions(selected)
    setCurrentIndex(0)
    setAnswers({})
    setShowAnswer(false)
    setShortAnswerInput('')
    examStartRef.current = Date.now()
    setPhase('quiz')
    // 启动纯浏览器本地 MediaPipe 坐姿检测（绝不请求后端 5050 或上传视频帧）
    setPostureStartFailed(false)
    setPostureStartError(null)
    setPostureLive(null)
    browserPosture
      .start({
        checkIntervalMs: 2500,
        onUpdate: (res) => setPostureLive(res),
        onError: (errCode) => {
          setPostureStartFailed(true)
          setPostureStartError(errCode)
        },
      })
      .then((res) => {
        if (!res.ok) {
          setPostureStartFailed(true)
          setPostureStartError(res.error || 'camera_open_failed')
        }
      })
      .catch(() => {
        setPostureStartFailed(true)
        setPostureStartError('camera_open_failed')
      })
  }

  const submitAnswer = (value: unknown) => {
    const q = questions[currentIndex]
    if (answers[q.id] !== undefined) return
    setAnswers(prev => ({ ...prev, [q.id]: value }))
    setShowAnswer(true)
  }

  const nextQuestion = () => {
    if (currentIndex < questions.length - 1) {
      setCurrentIndex(prev => prev + 1)
      setShowAnswer(false)
      setShortAnswerInput('')
    } else {
      finishExam()
    }
  }

  const finishExam = async () => {
    setFetchingPosture(true)
    const data = browserPosture.getScore()
    // 数据诚实原则：仅 available=true 且存在有效检测帧时计入综合分，绝不伪造默认分
    const available = data.available === true && typeof data.score === 'number'
    const pScore = available && data.score !== null ? data.score : 0
    const err = available ? null : (data.error || postureStartError || 'no_valid_posture_frames')

    browserPosture.stop()
    setShowPosturePreview(false)
    setPostureScore(pScore)
    setPostureAvailable(available)
    setPostureError(err)
    saveResult(pScore, available)
    setFetchingPosture(false)
    setPhase('result')
  }

  const saveResult = (pScore: number, postureAvailable: boolean) => {
    const dimScores: Record<string, { correct: number; total: number }> = {}
    questions.forEach(q => {
      if (!dimScores[q.dimension]) dimScores[q.dimension] = { correct: 0, total: 0 }
      dimScores[q.dimension].total++
      if (isCorrect(q, answers[q.id])) dimScores[q.dimension].correct++
    })
    const correctCount = Object.values(dimScores).reduce((s, d) => s + d.correct, 0)
    const examScore = questions.length > 0 ? Math.round((correctCount / questions.length) * 100) : 0
    // 坐姿不可用：综合分 = 考试分（不乘 70%+30%），记录 posture 记为 0（诚实，不写假分）
    const compositeScore = postureAvailable
      ? Math.round(examScore * 0.7 + pScore * 0.3)
      : examScore
    const recordedPosture = postureAvailable ? pScore : 0

    const recordId = Date.now().toString()
    const now = Date.now()

    saveExamRecord(userId, {
      id: recordId,
      timestamp: now,
      difficulty,
      courses: selectedCourses,
      totalQuestions: questions.length,
      correctCount,
      examScore,
      postureScore: recordedPosture,
      compositeScore,
      dimensionScores: dimScores,
    })

    // 同步一条 exam_completed 到后端 LearningRecord，让 ReportPage 的"考试次数"
    // 能正确累加；duration 是答题用时（秒）。
    const examDurationSec = examStartRef.current
      ? Math.max(0, Math.floor((now - examStartRef.current) / 1000))
      : 0
    if (userId) {
      learningAPI.recordExam({
        action: 'exam_completed',
        resource_type: 'exam',
        resource_id: recordId,
        duration: examDurationSec,
        details: {
          difficulty,
          courses: selectedCourses,
          exam_score: examScore,
          composite_score: compositeScore,
        },
      }).catch(() => {})
    }

    // 同步到后端
    examAPI.saveRecord({
      id: recordId,
      timestamp: now,
      difficulty,
      courses: selectedCourses,
      total_questions: questions.length,
      correct_count: correctCount,
      exam_score: examScore,
      posture_score: recordedPosture,
      composite_score: compositeScore,
      dimension_scores: dimScores,
    }).catch(() => {})

    // P0-5：拉取动态迭代决策
    learningAPI
      .adaptiveDecide(dimScores)
      .then((res) => setDecisions((res.data?.decisions || []) as AdaptiveDecision[]))
      .catch(() => setDecisions([]))
  }

  const handleGenerateAdapt = async (topic: string, action: 'degrade' | 'advance') => {
    if (!userId) return
    const key = `${topic}:${action}`
    setGenerating(key)
    try {
      const res = await resourceAPI.generateResource(
        userId,
        'document',
        topic,
        { adapt_mode: action }
      )
      const d = res.data
      if (d?.status === 'config_error') {
        setGenerated((prev) => ({
          ...prev,
          [key]: {
            type: 'document',
            title: `${action === 'degrade' ? '降维版' : '进阶任务'} · ${topic}`,
            content: d.message || 'LLM 服务未配置，请联系管理员',
            isError: true,
          },
        }))
      } else {
        setGenerated((prev) => ({
          ...prev,
          [key]: {
            id: d?.id != null ? String(d.id) : key,
            type: (d?.resource_type || 'document') as GeneratedAdaptResource['type'],
            title: d?.title || `${action === 'degrade' ? '降维版' : '进阶任务'} · ${topic}`,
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
          title: `${action === 'degrade' ? '降维版' : '进阶任务'} · ${topic}`,
          content: '生成失败，请稍后重试',
          isError: true,
        },
      }))
    } finally {
      setGenerating(null)
    }
  }

  const resetExam = () => {
    setPhase('difficulty')
    setDifficulty('easy')
    setSelectedCourses([])
    setQuestions([])
    setCurrentIndex(0)
    setAnswers({})
    setShowAnswer(false)
    setShortAnswerInput('')
    browserPosture.stop()
    setPostureStartFailed(false)
    setPostureStartError(null)
    setPostureLive(null)
    setShowPosturePreview(false)
  }

  // 计算结果
  const correctCount = questions.filter(q => isCorrect(q, answers[q.id])).length
  const examScore = questions.length > 0 ? Math.round((correctCount / questions.length) * 100) : 0
  // 坐姿不可用时综合分 = 考试分（不乘 70%+30%）
  const compositeScore = postureAvailable
    ? Math.round(examScore * 0.7 + postureScore * 0.3)
    : examScore

  const mapPostureError = (code: string | null) =>
    code === 'camera_permission_denied' ? '未授予摄像头权限'
    : code === 'camera_not_found' ? '未检测到摄像头设备'
    : code === 'camera_unsupported' ? '当前浏览器不支持摄像头采集'
    : code === 'model_load_failed' ? '坐姿模型加载失败'
    : code === 'no_valid_posture_frames' ? '未检测到有效坐姿帧'
    : code === 'camera_not_started' ? '摄像头未启动'
    : code === 'camera_open_failed' ? '摄像头打开失败'
    : (code || '坐姿检测不可用')

  const postureErrorText = mapPostureError(postureError)

  const dimensionScores: Record<string, { correct: number; total: number }> = {}
  questions.forEach(q => {
    if (!dimensionScores[q.dimension]) dimensionScores[q.dimension] = { correct: 0, total: 0 }
    dimensionScores[q.dimension].total++
    if (isCorrect(q, answers[q.id])) dimensionScores[q.dimension].correct++
  })
  const radarData = Object.entries(dimensionScores).map(([dim, { correct, total }]) => ({
    dimension: dim,
    score: total > 0 ? Math.round((correct / total) * 100) : 0,
    fullMark: 100,
  }))

  const currentQ = questions[currentIndex]

  return (
    <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
      {/* 选择难度 */}
      {phase === 'difficulty' && (
        <div className="animate-fade-in">
          <div className="mb-8">
            <span className="inline-block px-3 py-1 text-xs font-medium rounded-full mb-3 text-white" style={{ background: 'var(--color-primary)' }}>考试中心</span>
            <h1 className="text-3xl font-semibold mb-2" style={{ color: 'var(--color-text)', letterSpacing: '-0.5px' }}>选择考试难度</h1>
            <p style={{ color: 'var(--color-text-secondary)' }}>不同难度对应不同题型组合</p>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mb-8">
            {(Object.entries(difficultyConfig) as [typeof difficulty, typeof difficultyConfig.easy][]).map(([key, config]) => (
              <button
                key={key}
                onClick={() => { setDifficulty(key); setPhase('select') }}
                className="surface-card p-6 rounded-[18px] text-left transition-all duration-200 card-lift"
                style={{ background: 'var(--color-bg-secondary)' }}
              >
                <div className="flex items-center gap-2 mb-3">
                  <span className="text-2xl" style={{ color: config.color }}>{config.icon}</span>
                  <h3 className="text-lg font-semibold" style={{ color: 'var(--color-text)' }}>{config.label}</h3>
                </div>
                <p className="text-sm mb-3" style={{ color: 'var(--color-text-secondary)' }}>{config.desc}</p>
                <div className="text-xs" style={{ color: 'var(--color-text-muted)' }}>
                  {key === 'easy' && '每课程 5 道选择题'}
                  {key === 'medium' && '每课程 3 选择 + 2 判断'}
                  {key === 'hard' && '每课程 2 选择 + 2 判断 + 1 简答'}
                </div>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* 选择课程 */}
      {phase === 'select' && (
        <div className="animate-fade-in">
          <div className="mb-8">
            <div className="flex items-center gap-2 mb-3">
              <button onClick={() => setPhase('difficulty')} className="text-sm" style={{ color: 'var(--color-primary)' }}>← 返回</button>
              <span className="inline-block px-3 py-1 text-xs font-medium rounded-full text-white" style={{ background: difficultyConfig[difficulty].color }}>
                {difficultyConfig[difficulty].label}难度
              </span>
            </div>
            <h1 className="text-3xl font-semibold mb-2" style={{ color: 'var(--color-text)', letterSpacing: '-0.5px' }}>选择考试课程</h1>
            <p style={{ color: 'var(--color-text-secondary)' }}>可多选，系统会从对应知识点中出题</p>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 mb-8">
            {availableCourses.map(({ id, title: name }) => {
              const color = getCourseColor(id)
              const isSelected = selectedCourses.includes(id)
              return (
                <button
                  key={id}
                  onClick={() => toggleCourse(id)}
                  className="flex items-center gap-4 p-4 rounded-xl border text-left transition-all duration-200"
                  style={{
                    background: isSelected ? 'var(--color-tint-lavender)' : 'var(--color-bg-secondary)',
                    borderColor: isSelected ? 'var(--color-primary)' : 'var(--color-border)',
                  }}
                >
                  <div className="w-10 h-10 rounded-lg flex items-center justify-center shrink-0" style={{ background: `${color}15` }}>
                    <BookOpen size={20} style={{ color }} />
                  </div>
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-medium" style={{ color: 'var(--color-text)' }}>{name}</p>
                  </div>
                  {isSelected && (
                    <div className="w-6 h-6 rounded-full flex items-center justify-center" style={{ background: 'var(--color-primary)' }}>
                      <CheckCircle2 size={16} className="text-white" />
                    </div>
                  )}
                </button>
              )
            })}
          </div>
          <button
            onClick={startExam}
            disabled={selectedCourses.length === 0 || loadingQuestions}
            className="btn-primary w-full py-3 text-base disabled:opacity-40"
          >
            {loadingQuestions ? <Loader2 size={18} className="animate-spin" /> : <ClipboardCheck size={18} />}
            {loadingQuestions ? '加载题库中...' : '开始考试'}
          </button>
        </div>
      )}

      {/* 答题 */}
      {phase === 'quiz' && currentQ && (
        <div className="animate-fade-in">
          {/* 浏览器本地坐姿检测状态条（隐私声明 + 可选预览开关） */}
          {postureStartFailed ? (
            <div className="mb-4 p-3 rounded-lg flex items-center gap-3" style={{ background: 'var(--color-tint-peach)', border: '1px solid var(--color-border-light)' }}>
              <Camera size={18} style={{ color: 'var(--color-warning-text)' }} />
              <p className="text-xs" style={{ color: 'var(--color-warning-text)' }}>
                坐姿检测不可用（{mapPostureError(postureStartError)}），本次考试坐姿分将显示 N/A 且不计入综合分。
              </p>
            </div>
          ) : (
            <div className="mb-4 p-3 rounded-lg" style={{ background: 'var(--color-tint-sky)', border: '1px solid var(--color-border-light)' }}>
              <div className="flex items-center justify-between gap-3 flex-wrap">
                <div className="flex items-center gap-2.5 min-w-0">
                  <Camera size={18} style={{ color: 'var(--color-primary)' }} />
                  <div className="text-xs leading-relaxed" style={{ color: 'var(--color-text-secondary)' }}>
                    <span className="font-medium" style={{ color: 'var(--color-text)' }}>
                      {postureLive?.available && postureLive.score !== null
                        ? `本地坐姿实时分：${postureLive.score}（已采样 ${postureLive.checks} 帧）`
                        : '浏览器本地坐姿监测已就绪，答题中自动采样评分'}
                    </span>
                    <span className="ml-2 opacity-80">· {POSTURE_PRIVACY_NOTE}</span>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setShowPosturePreview((v) => !v)}
                  className="text-xs px-2.5 py-1 rounded-md shrink-0 font-medium"
                  style={{
                    background: 'var(--color-bg)',
                    color: 'var(--color-primary)',
                    border: '1px solid var(--color-border-light)',
                  }}
                >
                  {showPosturePreview ? '隐藏预览' : '显示本地预览'}
                </button>
              </div>
              {showPosturePreview && (
                <div className="mt-2 flex items-start gap-3">
                  <video
                    ref={posturePreviewRef}
                    muted
                    playsInline
                    autoPlay
                    className="w-40 h-28 object-cover rounded-lg border border-[var(--color-border)]"
                    style={{ transform: 'scaleX(-1)', background: '#0f172a' }}
                  />
                  <div className="text-[11px] space-y-1" style={{ color: 'var(--color-text-muted)' }}>
                    <p>{POSTURE_PRIVACY_NOTE}</p>
                    {postureLive?.latestIssues && postureLive.latestIssues.length > 0 && (
                      <p style={{ color: 'var(--color-warning-text)' }}>
                        当前提示：{postureLive.latestIssues.join('、')}
                      </p>
                    )}
                  </div>
                </div>
              )}
            </div>
          )}

          <div className="mb-6">
            <div className="flex items-center justify-between mb-2">
              <span className="text-sm font-medium" style={{ color: 'var(--color-text)' }}>
                第 {currentIndex + 1} / {questions.length} 题
              </span>
              <div className="flex items-center gap-2">
                <span className="text-xs px-2 py-0.5 rounded-full" style={{ background: 'var(--color-tint-lavender)', color: 'var(--color-primary)' }}>
                  {currentQ.courseName}
                </span>
                <span className="text-xs px-2 py-0.5 rounded-full font-medium" style={{
                  background: currentQ.type === 'choice' ? 'var(--color-tint-sky)' : currentQ.type === 'truefalse' ? 'var(--color-tint-peach)' : 'var(--color-tint-mint)',
                  color: currentQ.type === 'choice' ? 'var(--agent-resource-ink)' : currentQ.type === 'truefalse' ? 'var(--color-warning-text)' : 'var(--color-success-text)',
                }}>
                  {currentQ.type === 'choice' ? '选择题' : currentQ.type === 'truefalse' ? '判断题' : '简答题'}
                </span>
              </div>
            </div>
            <progress
              value={currentIndex + 1}
              max={questions.length}
              className="w-full h-2 rounded-full overflow-hidden appearance-none [&::-webkit-progress-bar]:rounded-full [&::-webkit-progress-bar]:bg-[var(--color-border)] [&::-webkit-progress-value]:rounded-full [&::-webkit-progress-value]:bg-[var(--color-primary)] [&::-moz-progress-bar]:rounded-full [&::-moz-progress-bar]:bg-[var(--color-primary)]"
            />
          </div>

          <div className="rounded-[18px] p-6 mb-6" style={{ background: 'var(--color-bg-secondary)' }}>
            <h2 className="text-lg font-medium mb-6" style={{ color: 'var(--color-text)' }}>{currentQ.question}</h2>

            {/* 选择题 */}
            {currentQ.type === 'choice' && (
              <div className="space-y-3">
                {currentQ.options!.map((option, i) => {
                  const selected = answers[currentQ.id]
                  const isCorrect = i === currentQ.answer
                  const isSelected = i === selected
                  let borderColor = 'var(--color-border)'
                  let bgColor = 'var(--color-bg)'
                  if (showAnswer) {
                    if (isCorrect) { borderColor = 'var(--color-success)'; bgColor = 'var(--color-tint-mint)' }
                    else if (isSelected && !isCorrect) { borderColor = 'var(--color-danger)'; bgColor = 'var(--color-tint-rose)' }
                  }
                  return (
                    <button key={i} onClick={() => submitAnswer(i)} disabled={showAnswer}
                      className="w-full flex items-center gap-3 p-4 rounded-xl border text-left transition-all"
                      style={{ background: bgColor, borderColor, cursor: showAnswer ? 'default' : 'pointer' }}>
                      <span className="w-7 h-7 rounded-full flex items-center justify-center text-xs font-medium shrink-0" style={{
                        background: showAnswer && isCorrect ? 'var(--color-success)' : showAnswer && isSelected ? 'var(--color-danger)' : 'var(--color-bg-elevated)',
                        color: showAnswer && (isCorrect || isSelected) ? '#fff' : 'var(--color-text-secondary)',
                      }}>{String.fromCharCode(65 + i)}</span>
                      <span className="text-sm" style={{ color: 'var(--color-text)' }}>{option}</span>
                      {showAnswer && isCorrect && <CheckCircle2 size={18} className="ml-auto shrink-0" style={{ color: 'var(--color-success)' }} />}
                      {showAnswer && isSelected && !isCorrect && <XCircle size={18} className="ml-auto shrink-0" style={{ color: 'var(--color-danger)' }} />}
                    </button>
                  )
                })}
              </div>
            )}

            {/* 判断题 */}
            {currentQ.type === 'truefalse' && (
              <div className="grid grid-cols-2 gap-3">
                {[true, false].map((value) => {
                  const selected = answers[currentQ.id]
                  const isCorrect = value === currentQ.answer
                  const isSelected = value === selected
                  let borderColor = 'var(--color-border)'
                  let bgColor = 'var(--color-bg)'
                  if (showAnswer) {
                    if (isCorrect) { borderColor = 'var(--color-success)'; bgColor = 'var(--color-tint-mint)' }
                    else if (isSelected && !isCorrect) { borderColor = 'var(--color-danger)'; bgColor = 'var(--color-tint-rose)' }
                  }
                  return (
                    <button key={String(value)} onClick={() => submitAnswer(value)} disabled={showAnswer}
                      className="flex items-center justify-center gap-2 p-4 rounded-xl border text-base font-medium transition-all"
                      style={{ background: bgColor, borderColor, cursor: showAnswer ? 'default' : 'pointer', color: 'var(--color-text)' }}>
                      {showAnswer && isCorrect && <CheckCircle2 size={18} style={{ color: 'var(--color-success)' }} />}
                      {showAnswer && isSelected && !isCorrect && <XCircle size={18} style={{ color: 'var(--color-danger)' }} />}
                      {value ? '✓ 正确' : '✗ 错误'}
                    </button>
                  )
                })}
              </div>
            )}

            {/* 简答题 */}
            {currentQ.type === 'shortanswer' && (
              <div>
                {!showAnswer ? (
                  <div>
                    <textarea
                      value={shortAnswerInput}
                      onChange={e => setShortAnswerInput(e.target.value)}
                      placeholder="请在此输入你的答案..."
                      rows={4}
                      className="input-primary resize-none"
                    />
                    <button onClick={() => submitAnswer(shortAnswerInput)} disabled={!shortAnswerInput.trim()}
                      className="btn-primary w-full py-2.5 mt-3 disabled:opacity-40">
                      提交答案
                    </button>
                  </div>
                ) : (
                  <div className="space-y-3">
                    <div className="p-4 rounded-lg" style={{ background: 'var(--color-bg)', border: '1px solid var(--color-border-light)' }}>
                      <p className="text-xs font-medium mb-1" style={{ color: 'var(--color-text-muted)' }}>你的答案：</p>
                      <p className="text-sm" style={{ color: 'var(--color-text)' }}>{String(answers[currentQ.id])}</p>
                    </div>
                    <div className="p-4 rounded-lg" style={{ background: 'var(--color-tint-mint)', border: '1px solid var(--color-success)' }}>
                      <p className="text-xs font-medium mb-1" style={{ color: 'var(--color-success)' }}>参考答案：</p>
                      <p className="text-sm" style={{ color: 'var(--color-text)' }}>{currentQ.sampleAnswer}</p>
                    </div>
                    <div className="flex items-center gap-2 text-xs" style={{ color: 'var(--color-text-muted)' }}>
                      <AlertCircle size={14} />
                      关键词匹配：{currentQ.keywords?.join('、')}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>

          {showAnswer && (
            <button onClick={nextQuestion} className="btn-primary w-full py-3 text-base" disabled={fetchingPosture}>
              {fetchingPosture ? (
                <>正在获取坐姿评分...</>
              ) : currentIndex < questions.length - 1 ? (
                <>下一题 <ChevronRight size={18} /></>
              ) : (
                <>查看结果 <Trophy size={18} /></>
              )}
            </button>
          )}
        </div>
      )}

      {/* 结果展示 */}
      {phase === 'result' && (
        <div className="animate-fade-in">
          <div className="text-center mb-8">
            <div className="w-20 h-20 rounded-2xl flex items-center justify-center mx-auto mb-4"
              style={{ background: compositeScore >= 60 ? 'var(--color-tint-mint)' : 'var(--color-tint-rose)' }}>
              <Trophy size={36} style={{ color: compositeScore >= 60 ? 'var(--color-success)' : 'var(--color-danger)' }} />
            </div>
            <h1 className="text-3xl font-bold mb-2" style={{ color: 'var(--color-text)' }}>综合得分：{compositeScore} 分</h1>
            <p style={{ color: 'var(--color-text-secondary)' }}>
              {postureAvailable ? (
                <>考试 {examScore} 分 × 70% + 坐姿 {postureScore} 分 × 30%</>
              ) : (
                <>考试 {examScore} 分（坐姿检测不可用，未计入综合分）</>
              )}
            </p>
          </div>

          <div ref={resultScoresRef} className="grid grid-cols-3 gap-3 mb-6">
            {[
              { label: '考试得分', value: examScore, color: 'var(--color-primary)' },
              { label: '坐姿得分', value: postureAvailable ? postureScore : null, color: 'var(--color-primary)' },
              { label: '综合得分', value: compositeScore, color: compositeScore >= 60 ? 'var(--color-success)' : 'var(--color-danger)' },
            ].map(s => (
              <div key={s.label} className="surface-card card-lift rounded-[18px] p-4 text-center" style={{ background: 'var(--color-bg-secondary)' }}>
                <p className="text-xs mb-1" style={{ color: 'var(--color-text-muted)' }}>{s.label}</p>
                {s.value === null ? (
                  <p className="text-2xl font-bold" style={{ color: 'var(--color-text-muted)' }}>N/A</p>
                ) : (
                  <p className="text-2xl font-bold count-num" style={{ color: s.color }} data-target={s.value}>{s.value}</p>
                )}
              </div>
            ))}
          </div>

          {!postureAvailable && (
            <div className="mb-6 p-3 rounded-lg flex items-center gap-2" style={{ background: 'var(--color-tint-peach)', border: '1px solid var(--color-border-light)' }}>
              <AlertCircle size={16} style={{ color: 'var(--color-warning-text)' }} />
              <p className="text-xs" style={{ color: 'var(--color-warning-text)' }}>
                坐姿检测不可用（{postureErrorText}），坐姿得分显示 N/A，未计入综合分。
              </p>
            </div>
          )}

          {radarData.length >= 3 && (
            <div className="rounded-[18px] p-6 mb-6" style={{ background: 'var(--color-bg-secondary)' }}>
              <h3 className="text-base font-semibold mb-4" style={{ color: 'var(--color-text)' }}>能力雷达图</h3>
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <RadarChart cx="50%" cy="50%" outerRadius="75%" data={radarData}>
                    <PolarGrid stroke="var(--color-border)" />
                    <PolarAngleAxis dataKey="dimension" tick={{ fill: 'var(--color-text-secondary)', fontSize: 12 }} />
                    <PolarRadiusAxis angle={30} domain={[0, 100]} tick={false} />
                    <Radar name="得分" dataKey="score" stroke="var(--color-primary)" fill="var(--color-primary)" fillOpacity={0.2} />
                  </RadarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          <div className="rounded-[18px] p-6 mb-6" style={{ background: 'var(--color-bg-secondary)' }}>
            <h3 className="text-base font-semibold mb-4" style={{ color: 'var(--color-text)' }}>各维度得分</h3>
            <div className="space-y-3">
              {radarData.map(item => (
                <div key={item.dimension} className="flex items-center gap-3">
                  <span className="text-sm w-24 shrink-0" style={{ color: 'var(--color-text-secondary)' }}>{item.dimension}</span>
                  <div className="flex-1 h-2 rounded-full" style={{ background: 'var(--color-border)' }}>
                    <div className="h-full rounded-full transition-all duration-500" style={{ width: `${item.score}%`, background: item.score >= 60 ? 'var(--color-success)' : 'var(--color-danger)' }} />
                  </div>
                  <span className="text-sm font-medium w-10 text-right" style={{ color: 'var(--color-text)' }}>{item.score}%</span>
                </div>
              ))}
            </div>
          </div>

          {questions.some(q => !isCorrect(q, answers[q.id])) && (
            <div className="rounded-[18px] p-6 mb-6" style={{ background: 'var(--color-bg-secondary)' }}>
              <h3 className="text-base font-semibold mb-4 flex items-center gap-2" style={{ color: 'var(--color-text)' }}>
                <Sparkles size={16} style={{ color: 'var(--color-primary)' }} />
                动态迭代建议（基于答题表现）
              </h3>
              {decisions.length === 0 ? (
                <p className="text-xs text-center py-3" style={{ color: 'var(--color-text-muted)' }}>
                  暂无需要调整的知识点
                </p>
              ) : (
                <div className="space-y-3">
                  {decisions.map((d) => {
                    const style =
                      d.action === 'degrade'
                        ? {
                            label: '建议降维',
                            icon: 'lightbulb',
                            bg: 'var(--color-tint-rose)',
                            border: 'var(--color-danger)',
                            fg: 'var(--color-danger-text)',
                            btnBg: 'var(--color-danger)',
                            btnFg: '#fff',
                          }
                        : d.action === 'advance'
                        ? {
                            label: '建议进阶',
                            icon: 'zap',
                            bg: 'var(--color-tint-mint)',
                            border: 'var(--color-success)',
                            fg: 'var(--color-success-text)',
                            btnBg: 'var(--color-success)',
                            btnFg: '#fff',
                          }
                        : {
                            label: '建议巩固',
                            icon: 'list',
                            bg: 'var(--color-tint-peach)',
                            border: 'var(--color-warning)',
                            fg: 'var(--color-warning-text)',
                            btnBg: 'var(--color-warning)',
                            btnFg: '#fff',
                          }
                    const IconComp =
                      style.icon === 'lightbulb' ? Lightbulb : style.icon === 'zap' ? Zap : ListChecks
                    const key = `${d.topic}:${d.action === 'advance' ? 'advance' : 'degrade'}`
                    const content = generated[key]
                    return (
                      <Fragment key={d.topic}>
                        <div
                          className="flex items-center gap-4 p-4 rounded-xl"
                          style={{ background: style.bg, border: '1px solid var(--color-border-light)' }}
                        >
                          <div
                            className="w-12 h-12 rounded-xl flex items-center justify-center shrink-0"
                            style={{ background: style.btnBg, color: style.btnFg }}
                          >
                            <IconComp size={22} />
                          </div>
                          <div className="flex-1 min-w-0">
                            <div className="flex items-center gap-2 mb-1 flex-wrap">
                              <span className="text-base font-semibold" style={{ color: 'var(--color-text)' }}>
                                {d.topic}
                              </span>
                              <span
                                className="text-xs px-2 py-0.5 rounded-full font-medium"
                                style={{ background: style.btnBg, color: style.btnFg }}
                              >
                                {style.label}
                              </span>
                              <span className="text-xs" style={{ color: 'var(--color-text-muted)' }}>
                                掌握度 {Math.round(d.mastery * 100)}%
                              </span>
                            </div>
                            <p className="text-xs" style={{ color: 'var(--color-text-secondary)' }}>
                              {d.rationale}
                            </p>
                          </div>
                          {d.action !== 'consolidate' && (
                            <button
                              onClick={() => handleGenerateAdapt(d.topic, d.action as 'degrade' | 'advance')}
                              disabled={generating === key}
                              className="text-xs px-3 py-2 rounded-lg flex items-center gap-1.5 shrink-0 disabled:opacity-40 font-medium"
                              style={{ background: style.btnBg, color: style.btnFg }}
                            >
                              {generating === key ? (
                                <Loader2 size={14} className="animate-spin" />
                              ) : (
                                <IconComp size={14} />
                              )}
                              {d.action === 'degrade' ? '生成降维版' : '生成进阶任务'}
                            </button>
                          )}
                        </div>
                        {content && (
                          content.isError ? (
                            <div className="mt-2 p-4 rounded-lg" style={{ background: 'var(--color-tint-rose)', border: '1px solid var(--color-danger)' }}>
                              <p className="text-xs font-medium mb-1" style={{ color: 'var(--color-danger-text)' }}>
                                {content.title}
                              </p>
                              <p className="text-sm" style={{ color: 'var(--color-danger-text)' }}>
                                {content.content}
                              </p>
                            </div>
                          ) : (
                            <div className="mt-2 space-y-2">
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
                          )
                        )}
                      </Fragment>
                    )
                  })}
                </div>
              )}
            </div>
          )}

          {questions.some(q => !isCorrect(q, answers[q.id])) && (
            <div className="rounded-[18px] p-6 mb-6" style={{ background: 'var(--color-bg-secondary)' }}>
              <h3 className="text-base font-semibold mb-4" style={{ color: 'var(--color-text)' }}>错题回顾</h3>
              <div className="space-y-4">
                {questions.filter(q => !isCorrect(q, answers[q.id])).map((q, i) => (
                  <div key={q.id} className="p-4 rounded-lg" style={{ background: 'var(--color-bg)', border: '1px solid var(--color-border-light)' }}>
                    <p className="text-sm font-medium mb-2" style={{ color: 'var(--color-text)' }}>{i + 1}. {q.question}</p>
                    {q.type === 'choice' && (
                      <>
                        <p className="text-xs mb-1" style={{ color: 'var(--color-danger)' }}>你的答案：{q.options![answers[q.id] as number] ?? '未作答'}</p>
                        <p className="text-xs" style={{ color: 'var(--color-success)' }}>正确答案：{q.options![q.answer as number]}</p>
                      </>
                    )}
                    {q.type === 'truefalse' && (
                      <>
                        <p className="text-xs mb-1" style={{ color: 'var(--color-danger)' }}>你的答案：{answers[q.id] === true ? '正确' : answers[q.id] === false ? '错误' : '未作答'}</p>
                        <p className="text-xs" style={{ color: 'var(--color-success)' }}>正确答案：{q.answer ? '正确' : '错误'}</p>
                      </>
                    )}
                    {q.type === 'shortanswer' && (
                      <>
                        <p className="text-xs mb-1" style={{ color: 'var(--color-text-secondary)' }}>你的答案：{(answers[q.id] as string) || '未作答'}</p>
                        <p className="text-xs" style={{ color: 'var(--color-success)' }}>参考答案：{q.sampleAnswer}</p>
                      </>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          <button onClick={resetExam} className="btn-primary w-full py-3 text-base">
            <RotateCcw size={18} /> 再考一次
          </button>
        </div>
      )}
    </div>
  )
}
