import { useState, useEffect } from 'react'
import { Plus, Edit2, Trash2, ChevronDown, ChevronRight, Database } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { adminAPI } from '../../services/api'
import AdminModal from '../../components/Admin/AdminModal'

interface LessonItem {
  id: string; title: string; description: string; source: string; url: string
  duration: string; level: string; type: string; content: string; sort_order: number
}

interface CourseItem {
  id: string; title: string; description: string; lesson_count: number; lessons: LessonItem[]
}

export default function CoursesPage() {
  const navigate = useNavigate()
  const [courses, setCourses] = useState<CourseItem[]>([])
  const [loading, setLoading] = useState(true)
  const [expandedId, setExpandedId] = useState<string | null>(null)

  const [editCourse, setEditCourse] = useState<CourseItem | null>(null)
  const [courseForm, setCourseForm] = useState({ title: '', description: '' })

  const [editLesson, setEditLesson] = useState<LessonItem | null>(null)
  const [lessonForm, setLessonForm] = useState({ title: '', description: '', content: '', duration: '', level: '', type: '' })

  const [addLessonCourseId, setAddLessonCourseId] = useState<string | null>(null)
  const [newLessonForm, setNewLessonForm] = useState({ id: '', title: '', description: '', content: '', duration: '', level: '', type: '' })

  const loadCourses = async () => {
    setLoading(true)
    try {
      const res = await adminAPI.getCourses()
      setCourses(res.data.items)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { loadCourses() }, [])

  const handleUpdateCourse = async () => {
    if (!editCourse) return
    await adminAPI.updateCourse(editCourse.id, courseForm)
    setEditCourse(null)
    loadCourses()
  }

  const handleDeleteCourse = async (id: string) => {
    if (!confirm('确定删除此课程及其所有课时？')) return
    await adminAPI.deleteCourse(id)
    loadCourses()
  }

  const handleUpdateLesson = async () => {
    if (!editLesson) return
    await adminAPI.updateLesson(editLesson.id, lessonForm)
    setEditLesson(null)
    loadCourses()
  }

  const handleDeleteLesson = async (id: string) => {
    if (!confirm('确定删除此课时？')) return
    await adminAPI.deleteLesson(id)
    loadCourses()
  }

  const handleAddLesson = async () => {
    if (!addLessonCourseId || !newLessonForm.id || !newLessonForm.title) return
    await adminAPI.createLesson(addLessonCourseId, newLessonForm)
    setAddLessonCourseId(null)
    setNewLessonForm({ id: '', title: '', description: '', content: '', duration: '', level: '', type: '' })
    loadCourses()
  }

  if (loading) {
    return <div className="flex items-center justify-center h-64" style={{ color: 'var(--color-text-muted)' }}>加载中...</div>
  }

  return (
    <div className="animate-fade-in">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-semibold" style={{ color: 'var(--color-text)' }}>课程管理</h1>
          <p className="text-sm mt-1" style={{ color: 'var(--color-text-secondary)' }}>管理课程和课时内容</p>
        </div>
        <button
          onClick={() => navigate('/admin/knowledge-base')}
          className="flex items-center gap-2 px-3.5 py-2 rounded-lg text-sm font-medium transition-colors"
          style={{ background: 'var(--color-tint-lavender)', color: 'var(--color-primary)', border: '1px solid var(--color-primary)30' }}
        >
          <Database size={16} />
          自助知识库构建工作台
        </button>
      </div>

      <div className="space-y-3">
        {courses.map((course) => (
          <div key={course.id} className="rounded-xl border overflow-hidden" style={{ background: 'var(--color-bg-secondary)', borderColor: 'var(--color-border)' }}>
            {/* Course header */}
            <div className="flex items-center gap-4 p-4 cursor-pointer" onClick={() => setExpandedId(expandedId === course.id ? null : course.id)}>
              <div className="w-10 h-10 rounded-lg flex items-center justify-center shrink-0" style={{ background: 'var(--color-tint-lavender)' }}>
                <span className="text-sm font-bold" style={{ color: 'var(--color-primary)' }}>{course.lesson_count}</span>
              </div>
              <div className="flex-1 min-w-0">
                <h3 className="text-sm font-semibold" style={{ color: 'var(--color-text)' }}>{course.title}</h3>
                <p className="text-xs mt-0.5 truncate" style={{ color: 'var(--color-text-muted)' }}>{course.description || '暂无描述'}</p>
              </div>
              <div className="flex items-center gap-1">
                <button onClick={(e) => { e.stopPropagation(); setEditCourse(course); setCourseForm({ title: course.title, description: course.description || '' }) }}
                  className="p-1.5 rounded-md" style={{ color: 'var(--color-primary)' }}><Edit2 size={14} /></button>
                <button onClick={(e) => { e.stopPropagation(); handleDeleteCourse(course.id) }}
                  className="p-1.5 rounded-md" style={{ color: 'var(--color-danger)' }}><Trash2 size={14} /></button>
                {expandedId === course.id ? <ChevronDown size={18} style={{ color: 'var(--color-text-muted)' }} /> : <ChevronRight size={18} style={{ color: 'var(--color-text-muted)' }} />}
              </div>
            </div>

            {/* Lessons list */}
            {expandedId === course.id && (
              <div style={{ borderTop: '1px solid var(--color-border)' }}>
                {course.lessons.map((lesson, i) => (
                  <div key={lesson.id} className="flex items-center gap-3 px-6 py-3" style={{ borderBottom: i < course.lessons.length - 1 ? '1px solid var(--color-border)' : 'none' }}>
                    <span className="text-xs w-6 shrink-0" style={{ color: 'var(--color-text-muted)' }}>{i + 1}</span>
                    <div className="flex-1 min-w-0">
                      <p className="text-sm" style={{ color: 'var(--color-text)' }}>{lesson.title}</p>
                      <p className="text-xs mt-0.5" style={{ color: 'var(--color-text-muted)' }}>{lesson.duration || '-'} | {lesson.level || '-'} | {lesson.type || '-'}</p>
                    </div>
                    <div className="flex items-center gap-1">
                      <button onClick={() => { setEditLesson(lesson); setLessonForm({ title: lesson.title, description: lesson.description || '', content: lesson.content || '', duration: lesson.duration || '', level: lesson.level || '', type: lesson.type || '' }) }}
                        className="p-1.5 rounded-md" style={{ color: 'var(--color-primary)' }}><Edit2 size={14} /></button>
                      <button onClick={() => handleDeleteLesson(lesson.id)}
                        className="p-1.5 rounded-md" style={{ color: 'var(--color-danger)' }}><Trash2 size={14} /></button>
                    </div>
                  </div>
                ))}
                <div className="px-6 py-3">
                  <button onClick={() => setAddLessonCourseId(course.id)} className="flex items-center gap-1 text-xs font-medium px-3 py-1.5 rounded-lg transition-colors" style={{ color: 'var(--color-primary)', border: '1px solid var(--color-primary)' }}>
                    <Plus size={14} /> 添加课时
                  </button>
                </div>
              </div>
            )}
          </div>
        ))}
      </div>

      {/* Edit course modal */}
      <AdminModal open={!!editCourse} onClose={() => setEditCourse(null)} title="编辑课程">
        <div className="space-y-4">
          <div>
            <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>课程名称</label>
            <input value={courseForm.title} onChange={(e) => setCourseForm({ ...courseForm, title: e.target.value })} className="input w-full" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }} />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>课程描述</label>
            <textarea value={courseForm.description} onChange={(e) => setCourseForm({ ...courseForm, description: e.target.value })} rows={3} className="input w-full resize-none" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }} />
          </div>
          <button onClick={handleUpdateCourse} className="btn-primary w-full py-2.5">保存</button>
        </div>
      </AdminModal>

      {/* Edit lesson modal */}
      <AdminModal open={!!editLesson} onClose={() => setEditLesson(null)} title="编辑课时" width="max-w-3xl">
        <div className="space-y-4">
          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>课时名称</label>
              <input value={lessonForm.title} onChange={(e) => setLessonForm({ ...lessonForm, title: e.target.value })} className="input w-full" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }} />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>时长</label>
              <input value={lessonForm.duration} onChange={(e) => setLessonForm({ ...lessonForm, duration: e.target.value })} className="input w-full" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }} />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>级别</label>
              <input value={lessonForm.level} onChange={(e) => setLessonForm({ ...lessonForm, level: e.target.value })} className="input w-full" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }} />
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>描述</label>
            <input value={lessonForm.description} onChange={(e) => setLessonForm({ ...lessonForm, description: e.target.value })} className="input w-full" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }} />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>内容（Markdown）</label>
            <div className="grid grid-cols-2 gap-3">
              <textarea value={lessonForm.content} onChange={(e) => setLessonForm({ ...lessonForm, content: e.target.value })} rows={15} className="input w-full resize-none font-mono text-xs" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }} />
              <div className="rounded-lg p-4 overflow-y-auto text-xs" style={{ background: 'var(--color-bg)', border: '1px solid var(--color-border)', maxHeight: '400px', whiteSpace: 'pre-wrap', color: 'var(--color-text)' }}>
                {lessonForm.content || '预览区域'}
              </div>
            </div>
          </div>
          <button onClick={handleUpdateLesson} className="btn-primary w-full py-2.5">保存</button>
        </div>
      </AdminModal>

      {/* Add lesson modal */}
      <AdminModal open={!!addLessonCourseId} onClose={() => setAddLessonCourseId(null)} title="添加课时" width="max-w-3xl">
        <div className="space-y-4">
          <div className="grid grid-cols-4 gap-3">
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>课时ID</label>
              <input value={newLessonForm.id} onChange={(e) => setNewLessonForm({ ...newLessonForm, id: e.target.value })} className="input w-full" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }} placeholder="如: py-intro" />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>课时名称</label>
              <input value={newLessonForm.title} onChange={(e) => setNewLessonForm({ ...newLessonForm, title: e.target.value })} className="input w-full" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }} />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>时长</label>
              <input value={newLessonForm.duration} onChange={(e) => setNewLessonForm({ ...newLessonForm, duration: e.target.value })} className="input w-full" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }} />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>级别</label>
              <input value={newLessonForm.level} onChange={(e) => setNewLessonForm({ ...newLessonForm, level: e.target.value })} className="input w-full" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }} />
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>描述</label>
            <input value={newLessonForm.description} onChange={(e) => setNewLessonForm({ ...newLessonForm, description: e.target.value })} className="input w-full" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }} />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>内容（Markdown）</label>
            <textarea value={newLessonForm.content} onChange={(e) => setNewLessonForm({ ...newLessonForm, content: e.target.value })} rows={10} className="input w-full resize-none font-mono text-xs" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }} />
          </div>
          <button onClick={handleAddLesson} disabled={!newLessonForm.id || !newLessonForm.title} className="btn-primary w-full py-2.5 disabled:opacity-40">添加</button>
        </div>
      </AdminModal>
    </div>
  )
}
