import { useParams, Link } from 'react-router-dom'
import { useEffect, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter'
import { oneLight } from 'react-syntax-highlighter/dist/esm/styles/prism'
import { ArrowLeft, Globe, Clock, FileText, Video, ChevronLeft, ChevronRight, Loader2 } from 'lucide-react'
import { getLesson, type Course, type Lesson } from '../data/learning'
import { addLearningTime, addLearningRecord } from '../utils/learningTime'
import { learningAPI } from '../services/api'
import { useStore } from '../store/useStore'

const levelBadgeColors: Record<string, { bg: string; text: string }> = {
  '入门': { bg: 'var(--color-tint-mint)', text: 'var(--color-success-text)' },
  '中级': { bg: 'var(--color-tint-yellow)', text: 'var(--color-warning-text)' },
  '高级': { bg: 'var(--color-tint-rose)', text: 'var(--color-danger-text)' },
}

export default function LessonDetail() {
  const userId = useStore((s) => s.userId)
  const { courseId, lessonId } = useParams<{ courseId: string; lessonId: string }>()
  const [data, setData] = useState<{ course: Course; lesson: Lesson } | null>(null)
  const [loading, setLoading] = useState(true)

  // 学习时长统计（Hooks 必须在早退分支之前调用）
  const accumulatedRef = useRef(0)
  const lastVisibleRef = useRef(Date.now())

  useEffect(() => {
    let active = true
    setLoading(true)
    const cid = courseId || ''
    const lid = lessonId || ''
    learningAPI.getLesson(cid, lid)
      .then((res) => {
        if (!active) return
        if (res.data?.course && res.data?.lesson) {
          setData({ course: res.data.course, lesson: res.data.lesson })
        } else {
          setData(getLesson(cid, lid) || null)
        }
      })
      .catch((err) => {
        if (!active) return
        if (err?.response?.status === 404) {
          setData(null)
        } else {
          setData(getLesson(cid, lid) || null)
        }
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => { active = false }
  }, [courseId, lessonId])

  useEffect(() => {
    if (!data) return
    const { course, lesson } = data
    accumulatedRef.current = 0
    lastVisibleRef.current = Date.now()
    addLearningRecord(userId, { lessonId: lesson.id, courseId: course.id, title: lesson.title, courseName: course.title })

    const handleVisibility = () => {
      if (document.hidden) {
        accumulatedRef.current += Math.floor((Date.now() - lastVisibleRef.current) / 1000)
      } else {
        lastVisibleRef.current = Date.now()
      }
    }

    document.addEventListener('visibilitychange', handleVisibility)

    return () => {
      document.removeEventListener('visibilitychange', handleVisibility)
      const elapsed = document.hidden
        ? 0
        : Math.floor((Date.now() - lastVisibleRef.current) / 1000)
      const totalSec = accumulatedRef.current + elapsed
      addLearningTime(userId, lesson.id, totalSec)
      // 同步到后端数据库单源（携带完整 course/lesson 信息供跨设备展示）
      if (userId && totalSec > 0) {
        learningAPI.recordTime({
          action: 'lesson_view',
          resource_type: 'lesson',
          resource_id: lesson.id,
          duration: totalSec,
          details: {
            course_id: course.id,
            lesson_id: lesson.id,
            title: lesson.title,
            course_name: course.title,
          },
        }).catch(() => {})
      }
    }
  }, [data?.course.id, data?.lesson.id, userId])

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <Loader2 size={24} className="animate-spin" style={{ color: 'var(--color-primary)' }} />
      </div>
    )
  }

  if (!data) {
    return (
      <div className="max-w-4xl mx-auto px-4 py-16 text-center">
        <h2 className="text-xl font-semibold mb-2" style={{ color: 'var(--color-text)' }}>课程未找到</h2>
        <p className="mb-6" style={{ color: 'var(--color-text-secondary)' }}>该课程可能已被移除或链接无效</p>
        <Link
          to="/learning"
          className="inline-flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-medium text-white"
          style={{ background: 'var(--color-primary)' }}
        >
          <ArrowLeft size={16} /> 返回学习中心
        </Link>
      </div>
    )
  }

  const { course, lesson } = data

  const currentIndex = course.lessons.findIndex(l => l.id === lesson.id)
  const prevLesson = currentIndex > 0 ? course.lessons[currentIndex - 1] : null
  const nextLesson = currentIndex < course.lessons.length - 1 ? course.lessons[currentIndex + 1] : null

  return (
    <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
      {/* Back link */}
      <Link
        to="/learning"
        className="inline-flex items-center gap-2 text-sm mb-6 hover:underline transition-colors"
        style={{ color: 'var(--color-primary)' }}
      >
        <ArrowLeft size={16} />
        返回学习中心
      </Link>

      {/* Header */}
      <div className="mb-8">
        <div className="flex items-center gap-2 mb-2">
          <span className="text-xs font-medium px-2 py-0.5 rounded-full" style={{ background: 'var(--color-tint-lavender)', color: 'var(--color-primary)' }}>
            {course.title}
          </span>
          <span className="text-xs px-2 py-0.5 rounded-full font-medium" style={{ color: 'var(--color-text-muted)', background: 'var(--color-bg)' }}>
            {lesson.type === 'video' ? '视频课程' : '文档教程'}
          </span>
        </div>
        <h1 className="text-3xl font-semibold mb-3" style={{ color: 'var(--color-text)', letterSpacing: '-0.5px' }}>
          {lesson.title}
        </h1>
        <div className="flex items-center gap-3 flex-wrap">
          <span
            className="text-xs px-2 py-0.5 rounded-full font-medium"
            style={{
              background: levelBadgeColors[lesson.level]?.bg || 'var(--color-tint-gray)',
              color: levelBadgeColors[lesson.level]?.text || 'var(--color-text-secondary)',
            }}
          >
            {lesson.level}
          </span>
          <span className="text-xs flex items-center gap-1" style={{ color: 'var(--color-text-muted)' }}>
            <Clock size={12} /> {lesson.duration}
          </span>
          <span className="text-xs flex items-center gap-1" style={{ color: 'var(--color-text-muted)' }}>
            <Globe size={12} /> {lesson.source}
          </span>
          <a
            href={lesson.url}
            target="_blank"
            rel="noopener noreferrer"
            className="text-xs flex items-center gap-1 hover:underline ml-auto"
            style={{ color: 'var(--color-primary)' }}
          >
            <Globe size={12} /> 查看原文
          </a>
        </div>
      </div>

      {/* Video embed */}
      {lesson.type === 'video' && (
        <div className="mb-8 rounded-xl overflow-hidden border border-[var(--color-border)] bg-black">
          {(() => {
            // Extract bilibili BV id
            const bvMatch = lesson.url.match(/BV[\w]+/)
            if (bvMatch) {
              return (
                <iframe
                  src={`https://player.bilibili.com/player.html?bvid=${bvMatch[0]}&page=1&high_quality=1`}
                  scrolling="no"
                  frameBorder="0"
                  allowFullScreen
                  className="w-full"
                  style={{ height: 500 }}
                />
              )
            }
            // Extract YouTube video id
            const ytMatch = lesson.url.match(/(?:v=|be\/|embed\/)([\w-]+)/)
            if (ytMatch) {
              return (
                <iframe
                  src={`https://www.youtube.com/embed/${ytMatch[1]}`}
                  frameBorder="0"
                  allowFullScreen
                  className="w-full"
                  style={{ height: 500 }}
                />
              )
            }
            return (
              <div className="flex items-center justify-center h-64" style={{ background: '#1a1a2e' }}>
                <div className="text-center">
                  {lesson.type === 'video' ? <Video size={48} className="mx-auto mb-3 text-white/60" /> : <FileText size={48} className="mx-auto mb-3 text-white/60" />}
                  <p className="text-white/80 mb-3">{lesson.description}</p>
                  <a
                    href={lesson.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium text-white"
                    style={{ background: 'var(--color-primary)' }}
                  >
                    <Globe size={14} /> 前往原文学习
                  </a>
                </div>
              </div>
            )
          })()}
        </div>
      )}

      {/* Markdown content */}
      <div className="rounded-[18px] p-6 sm:p-8" style={{ background: 'var(--color-bg-secondary)' }}>
        <div className="prose max-w-none" style={{ color: 'var(--color-text)' }}>
          <ReactMarkdown
            remarkPlugins={[remarkGfm]}
            components={{
              h1: ({ children, ...props }) => {
                const id = String(children).toLowerCase().replace(/\s+/g, '-')
                return <h1 id={id} className="text-2xl font-bold mt-8 mb-4" style={{ color: 'var(--color-text)' }} {...props}>{children}</h1>
              },
              h2: ({ children, ...props }) => {
                const id = String(children).toLowerCase().replace(/\s+/g, '-')
                return <h2 id={id} className="text-xl font-semibold mt-6 mb-3 pb-1.5 border-b border-[var(--color-border)]" style={{ color: 'var(--color-text)' }} {...props}>{children}</h2>
              },
              h3: ({ children, ...props }) => <h3 className="text-lg font-semibold mt-4 mb-2" style={{ color: 'var(--color-text)' }} {...props}>{children}</h3>,
              p: ({ children, ...props }) => <p className="mb-3 leading-relaxed" style={{ color: 'var(--color-text-secondary)' }} {...props}>{children}</p>,
              ul: ({ children, ...props }) => <ul className="list-disc pl-6 mb-3 space-y-1" style={{ color: 'var(--color-text-secondary)' }} {...props}>{children}</ul>,
              ol: ({ children, ...props }) => <ol className="list-decimal pl-6 mb-3 space-y-1" style={{ color: 'var(--color-text-secondary)' }} {...props}>{children}</ol>,
              li: ({ children, ...props }) => <li className="leading-relaxed" {...props}>{children}</li>,
              strong: ({ children, ...props }) => <strong className="font-semibold" style={{ color: 'var(--color-text)' }} {...props}>{children}</strong>,
              a: ({ children, href, ...props }) => (
                <a
                  href={href}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="underline underline-offset-2"
                  style={{ color: 'var(--color-link)' }}
                  {...props}
                >
                  {children}
                </a>
              ),
              blockquote: ({ children, ...props }) => (
                <blockquote
                  className="border-l-4 pl-4 py-2 my-3 rounded-r-lg"
                  style={{ background: 'var(--color-bg)', borderColor: 'var(--color-primary)', color: 'var(--color-text-secondary)' }}
                  {...props}
                >
                  {children}
                </blockquote>
              ),
              code: ({ className, children, ...props }: any) => {
                const match = /language-(\w+)/.exec(className || '')
                const isInline = !match
                return isInline ? (
                  <code
                    className="px-1.5 py-0.5 rounded text-sm"
                    style={{ background: 'var(--color-tint-lavender)', color: 'var(--color-primary)', fontFamily: 'JetBrains Mono, monospace' }}
                    {...props}
                  >
                    {children}
                  </code>
                ) : (
                  <div className="my-3 rounded-xl overflow-hidden border border-[var(--color-border)]">
                    <SyntaxHighlighter
                      style={oneLight}
                      language={match[1]}
                      PreTag="div"
                      customStyle={{ margin: 0, borderRadius: 0, fontSize: '0.85rem', background: '#fafafa' }}
                    >
                      {String(children).replace(/\n$/, '')}
                    </SyntaxHighlighter>
                  </div>
                )
              },
              pre: ({ children }) => <>{children}</>,
              hr: () => <hr className="my-6 border-[var(--color-border)]" />,
              table: ({ children }) => (
                <div className="overflow-x-auto my-4 rounded-lg border border-[var(--color-border)]">
                  <table className="w-full text-sm">{children}</table>
                </div>
              ),
              th: ({ children }) => (
                <th className="px-4 py-2 text-left font-semibold" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }}>{children}</th>
              ),
              td: ({ children }) => (
                <td className="px-4 py-2 border-t border-[var(--color-border)]" style={{ color: 'var(--color-text-secondary)' }}>{children}</td>
              ),
            }}
          >
            {lesson.content}
          </ReactMarkdown>
        </div>
      </div>

      {/* Source footer */}
      <div className="mt-8 p-4 rounded-xl" style={{ background: 'var(--color-bg)', border: '1px solid var(--color-border-light)' }}>
        <p className="text-sm" style={{ color: 'var(--color-text-secondary)' }}>
          <strong style={{ color: 'var(--color-text)' }}>来源：</strong>{lesson.source}
          <span className="mx-2">·</span>
          <a href={lesson.url} target="_blank" rel="noopener noreferrer" style={{ color: 'var(--color-primary)' }}>
            查看原文 <Globe size={12} className="inline" />
          </a>
        </p>
      </div>

      {/* Pagination */}
      <div className="mt-6 flex items-stretch gap-3">
        {prevLesson ? (
          <Link
            to={`/learning/${courseId}/${prevLesson.id}`}
            className="flex-1 flex items-center gap-3 px-5 py-4 rounded-xl transition-all duration-200 hover:shadow-sm group"
            style={{ background: 'var(--color-bg-secondary)', border: '1px solid var(--color-border-light)' }}
          >
            <ChevronLeft size={18} style={{ color: 'var(--color-text-muted)' }} className="group-hover:text-[var(--color-primary)] transition-colors shrink-0" />
            <div className="min-w-0">
              <p className="text-xs mb-0.5" style={{ color: 'var(--color-text-muted)' }}>上一课</p>
              <p className="text-sm font-medium truncate" style={{ color: 'var(--color-text)' }}>{prevLesson.title}</p>
            </div>
          </Link>
        ) : <div className="flex-1" />}

        {nextLesson ? (
          <Link
            to={`/learning/${courseId}/${nextLesson.id}`}
            className="flex-1 flex items-center justify-end gap-3 px-5 py-4 rounded-xl transition-all duration-200 hover:shadow-sm group text-right"
            style={{ background: 'var(--color-bg-secondary)', border: '1px solid var(--color-border-light)' }}
          >
            <div className="min-w-0">
              <p className="text-xs mb-0.5" style={{ color: 'var(--color-text-muted)' }}>下一课</p>
              <p className="text-sm font-medium truncate" style={{ color: 'var(--color-text)' }}>{nextLesson.title}</p>
            </div>
            <ChevronRight size={18} style={{ color: 'var(--color-text-muted)' }} className="group-hover:text-[var(--color-primary)] transition-colors shrink-0" />
          </Link>
        ) : <div className="flex-1" />}
      </div>
    </div>
  )
}
