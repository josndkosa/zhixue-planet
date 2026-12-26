import { useState, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { BookOpen, Video, FileText, ChevronRight, Clock, Loader2 } from 'lucide-react'
import { getAllCourses, type Course, type Lesson } from '../data/learning'
import { getTotalLearningTime, formatLearningTime } from '../utils/learningTime'
import { getCourseColor } from '../utils/courseColors'
import { learningAPI } from '../services/api'
import { useStore } from '../store/useStore'

const levelBadgeColors: Record<string, { bg: string; text: string }> = {
  '入门': { bg: 'var(--color-tint-mint)', text: 'var(--color-success-text)' },
  '中级': { bg: 'var(--color-tint-yellow)', text: 'var(--color-warning-text)' },
  '高级': { bg: 'var(--color-tint-rose)', text: 'var(--color-danger-text)' },
}

export default function LearningCenter() {
  const navigate = useNavigate()
  const userId = useStore((s) => s.userId)
  const [courses, setCourses] = useState<Course[]>([])
  const [totalTime, setTotalTime] = useState(0)
  const [loading, setLoading] = useState(true)
  const [expandedCourse, setExpandedCourse] = useState<string | null>('ai-basics')

  useEffect(() => {
    let active = true
    setTotalTime(getTotalLearningTime(userId))

    const load = async () => {
      try {
        const [courseRes, summaryRes] = await Promise.all([
          learningAPI.getCourses(),
          userId ? learningAPI.getActivitySummary().catch(() => null) : Promise.resolve(null),
        ])
        if (!active) return
        const apiCourses = (courseRes.data?.courses || []) as Course[]
        if (apiCourses.length > 0) {
          setCourses(apiCourses)
          setExpandedCourse((prev) =>
            prev && apiCourses.some((c) => c.id === prev) ? prev : apiCourses[0].id
          )
        } else {
          setCourses(getAllCourses())
        }
        if (summaryRes && typeof summaryRes.data?.total_time === 'number') {
          setTotalTime(summaryRes.data.total_time)
        }
      } catch {
        if (!active) return
        // 仅在网络请求异常时回退本地静态 JSON
        setCourses(getAllCourses())
      } finally {
        if (active) setLoading(false)
      }
    }

    load()
    return () => { active = false }
  }, [userId])

  const toggleCourse = (id: string) => {
    setExpandedCourse(expandedCourse === id ? null : id)
  }

  const totalDocs = courses.reduce((sum, c) => sum + c.lessons.filter(l => l.type === 'document').length, 0)
  const totalVids = courses.reduce((sum, c) => sum + c.lessons.filter(l => l.type === 'video').length, 0)

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <Loader2 size={24} className="animate-spin" style={{ color: 'var(--color-primary)' }} />
      </div>
    )
  }

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
      <div className="mb-8">
        <span className="inline-block px-3 py-1 text-xs font-medium rounded-full mb-3 text-white" style={{ background: 'var(--color-primary)' }}>学习中心</span>
        <h1 className="text-3xl font-semibold mb-2" style={{ color: 'var(--color-text)', letterSpacing: '-0.5px' }}>AI 学习课程</h1>
        <p style={{ color: 'var(--color-text-secondary)' }}>系统化的人工智能学习资料，包含文档教程与视频课程</p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
        {[
          { icon: BookOpen, label: '课程模块', value: `${courses.length}`, color: 'var(--color-chart-1)', tint: 'var(--color-tint-lavender)' },
          { icon: FileText, label: '文档教程', value: `${totalDocs}`, color: 'var(--color-chart-5)', tint: 'var(--color-tint-peach)' },
          { icon: Video, label: '视频课程', value: `${totalVids}`, color: 'var(--color-chart-2)', tint: 'var(--color-tint-sky)' },
          { icon: Clock, label: '总学习时长', value: formatLearningTime(totalTime), color: 'var(--color-success)', tint: 'var(--color-tint-mint)' },
        ].map((stat) => {
          const Icon = stat.icon
          return (
            <div key={stat.label} className="rounded-[18px] p-4 flex items-center gap-4" style={{ background: 'var(--color-bg-secondary)' }}>
              <div className="w-11 h-11 rounded-lg flex items-center justify-center shrink-0" style={{ background: stat.tint }}>
                <Icon size={20} style={{ color: stat.color }} />
              </div>
              <div>
                <p className="text-xs" style={{ color: 'var(--color-text-muted)' }}>{stat.label}</p>
                <p className="text-xl font-bold" style={{ color: 'var(--color-text)' }}>{stat.value}</p>
              </div>
            </div>
          )
        })}
      </div>

      <div className="space-y-4">
        {courses.map((course) => {
          const color = getCourseColor(course.id)
          const isExpanded = expandedCourse === course.id
          const documents = course.lessons.filter(l => l.type === 'document')
          const videos = course.lessons.filter(l => l.type === 'video')

          return (
            <div key={course.id} className="surface-card rounded-[18px] overflow-hidden card-lift" style={{ background: 'var(--color-bg-secondary)' }}>
              <button onClick={() => toggleCourse(course.id)} className="w-full flex items-center gap-4 p-5 text-left">
                <div className="w-12 h-12 rounded-xl flex items-center justify-center shrink-0" style={{ background: `${color}15` }}>
                  <BookOpen size={24} style={{ color }} />
                </div>
                <div className="flex-1 min-w-0">
                  <h3 className="text-lg font-semibold" style={{ color: 'var(--color-text)' }}>{course.title}</h3>
                  <p className="text-sm mt-0.5 truncate" style={{ color: 'var(--color-text-secondary)' }}>{course.description}</p>
                </div>
                <div className="flex items-center gap-3 text-xs shrink-0" style={{ color: 'var(--color-text-muted)' }}>
                  <span className="flex items-center gap-1"><FileText size={14} />{documents.length} 文档</span>
                  <span className="flex items-center gap-1"><Video size={14} />{videos.length} 视频</span>
                </div>
                <ChevronRight size={20} style={{ color: 'var(--color-text-muted)', transform: isExpanded ? 'rotate(90deg)' : '', transition: 'transform 0.2s' }} />
              </button>

              {isExpanded && (
                <div className="border-t border-[var(--color-border-light)]">
                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 p-5">
                    {/* Documents */}
                    <div>
                      <div className="flex items-center gap-2 mb-4">
                        <FileText size={16} style={{ color }} />
                        <h4 className="text-sm font-semibold" style={{ color: 'var(--color-text)' }}>文档教程</h4>
                      </div>
                      <div className="space-y-2">
                        {documents.map((doc) => (
                          <LessonItem key={doc.id} lesson={doc} color={color} onClick={() => navigate(`/learning/${course.id}/${doc.id}`)} />
                        ))}
                      </div>
                    </div>
                    {/* Videos */}
                    <div>
                      <div className="flex items-center gap-2 mb-4">
                        <Video size={16} style={{ color }} />
                        <h4 className="text-sm font-semibold" style={{ color: 'var(--color-text)' }}>视频课程</h4>
                      </div>
                      <div className="space-y-2">
                        {videos.map((vid) => (
                          <LessonItem key={vid.id} lesson={vid} color={color} isVideo onClick={() => navigate(`/learning/${course.id}/${vid.id}`)} />
                        ))}
                      </div>
                    </div>
                  </div>
                </div>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}

function LessonItem({ lesson, color, isVideo, onClick }: { lesson: Lesson; color: string; isVideo?: boolean; onClick: () => void }) {
  return (
    <div
      className="flex items-center gap-3 p-3 rounded-lg cursor-pointer transition-colors hover:bg-[var(--color-bg)] group border border-transparent hover:border-[var(--color-border)]"
      onClick={onClick}
    >
      {isVideo && (
        <div className="w-9 h-9 rounded-lg flex items-center justify-center shrink-0" style={{ background: `${color}15` }}>
          <Video size={16} style={{ color }} />
        </div>
      )}
      <div className="flex-1 min-w-0">
        <p className="text-sm font-medium group-hover:text-[var(--color-primary)] transition-colors" style={{ color: 'var(--color-text)' }}>
          {lesson.title}
        </p>
        <div className="flex items-center gap-2 mt-1 flex-wrap">
          <span className="text-xs" style={{ color: 'var(--color-text-muted)' }}>{lesson.duration}</span>
          <span className="text-xs px-1.5 py-0.5 rounded-full font-medium"
            style={{ background: levelBadgeColors[lesson.level]?.bg || 'var(--color-tint-gray)', color: levelBadgeColors[lesson.level]?.text || 'var(--color-text-secondary)' }}>
            {lesson.level}
          </span>
          <span className="text-xs px-1.5 py-0.5 rounded-full" style={{ background: 'var(--color-tint-lavender)', color: 'var(--color-info-text)' }}>
            {lesson.source}
          </span>
        </div>
      </div>
      <ChevronRight size={14} className="opacity-0 group-hover:opacity-100 transition-opacity" style={{ color: 'var(--color-text-muted)' }} />
    </div>
  )
}
