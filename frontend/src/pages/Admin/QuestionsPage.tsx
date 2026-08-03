import { useState, useEffect, useCallback } from 'react'
import { Plus, Edit2, Trash2 } from 'lucide-react'
import { adminAPI } from '../../services/api'
import AdminTable from '../../components/Admin/AdminTable'
import AdminModal from '../../components/Admin/AdminModal'

interface QuestionItem {
  id: string; course_id: string; course_name: string; dimension: string
  type: string; difficulty: string; question: string; options?: string[]
  answer: number | boolean; keywords?: string[]; sample_answer?: string
}

const COURSE_OPTIONS = [
  { id: 'ai-basics', name: 'AI 基础' },
  { id: 'python-basics', name: 'Python 基础' },
  { id: 'data-structures', name: '数据结构' },
  { id: 'machine-learning', name: '机器学习' },
  { id: 'deep-learning', name: '深度学习' },
  { id: 'nlp', name: '自然语言处理' },
  { id: 'computer-vision', name: '计算机视觉' },
  { id: 'recommend-search', name: '推荐与搜索' },
]

const TYPE_OPTIONS = [
  { value: 'choice', label: '选择题' },
  { value: 'truefalse', label: '判断题' },
  { value: 'shortanswer', label: '简答题' },
]

const DIFFICULTY_OPTIONS = [
  { value: 'easy', label: '简单' },
  { value: 'medium', label: '中等' },
  { value: 'hard', label: '困难' },
]

const emptyForm = {
  id: '', course_id: 'ai-basics', course_name: 'AI 基础', dimension: '',
  type: 'choice', difficulty: 'easy', question: '',
  options: ['', '', '', ''], answer: 0 as number | boolean,
  keywords: [] as string[], sample_answer: '', keywordsText: '',
}

export default function QuestionsPage() {
  const [questions, setQuestions] = useState<QuestionItem[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [filterCourse, setFilterCourse] = useState('')
  const [filterType, setFilterType] = useState('')
  const [filterDifficulty, setFilterDifficulty] = useState('')
  const [loading, setLoading] = useState(true)

  const [showForm, setShowForm] = useState(false)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [form, setForm] = useState(emptyForm)

  const loadQuestions = useCallback(async () => {
    setLoading(true)
    try {
      const res = await adminAPI.getQuestions({
        course_id: filterCourse, type: filterType, difficulty: filterDifficulty,
        page, page_size: 20,
      })
      setQuestions(res.data.items)
      setTotal(res.data.total)
    } finally {
      setLoading(false)
    }
  }, [filterCourse, filterType, filterDifficulty, page])

  useEffect(() => { loadQuestions() }, [loadQuestions])

  const openCreate = () => {
    setEditingId(null)
    setForm(emptyForm)
    setShowForm(true)
  }

  const openEdit = (q: QuestionItem) => {
    setEditingId(q.id)
    setForm({
      id: q.id, course_id: q.course_id, course_name: q.course_name,
      dimension: q.dimension, type: q.type, difficulty: q.difficulty,
      question: q.question, options: q.options || ['', '', '', ''],
      answer: q.answer, keywords: q.keywords || [],
      sample_answer: q.sample_answer || '',
      keywordsText: (q.keywords || []).join(','),
    })
    setShowForm(true)
  }

  const handleSave = async () => {
    const payload: any = {
      course_id: form.course_id,
      course_name: COURSE_OPTIONS.find(c => c.id === form.course_id)?.name || form.course_name,
      dimension: form.dimension, type: form.type, difficulty: form.difficulty,
      question: form.question,
    }

    if (form.type === 'choice') {
      payload.options = form.options.filter(o => o.trim())
      payload.answer = form.answer
    } else if (form.type === 'truefalse') {
      payload.answer = form.answer
    } else {
      payload.keywords = form.keywordsText.split(',').map(k => k.trim()).filter(Boolean)
      payload.sample_answer = form.sample_answer
      payload.answer = form.sample_answer
    }

    if (editingId) {
      await adminAPI.updateQuestion(editingId, payload)
    } else {
      payload.id = form.id || `${form.course_id}-${Date.now()}`
      await adminAPI.createQuestion(payload)
    }

    setShowForm(false)
    loadQuestions()
  }

  const handleDelete = async (id: string) => {
    if (!confirm('确定删除此题目？')) return
    await adminAPI.deleteQuestion(id)
    loadQuestions()
  }

  const columns = [
    { key: 'id', title: 'ID', width: '120px', render: (q: QuestionItem) => <span className="text-xs font-mono">{q.id}</span> },
    { key: 'course_name', title: '课程' },
    { key: 'type', title: '类型', render: (q: QuestionItem) => (
      <span className="text-xs px-2 py-0.5 rounded-full" style={{
        background: q.type === 'choice' ? 'var(--color-tint-sky)' : q.type === 'truefalse' ? 'var(--color-tint-peach)' : 'var(--color-tint-mint)',
        color: q.type === 'choice' ? 'var(--agent-resource-ink)' : q.type === 'truefalse' ? 'var(--color-warning-text)' : 'var(--color-success-text)',
      }}>
        {q.type === 'choice' ? '选择' : q.type === 'truefalse' ? '判断' : '简答'}
      </span>
    )},
    { key: 'difficulty', title: '难度', render: (q: QuestionItem) => (
      <span className="text-xs px-2 py-0.5 rounded-full" style={{
        background: q.difficulty === 'easy' ? 'var(--color-tint-mint)' : q.difficulty === 'medium' ? 'var(--color-tint-yellow)' : 'var(--color-tint-rose)',
        color: q.difficulty === 'easy' ? 'var(--color-success-text)' : q.difficulty === 'medium' ? 'var(--color-warning-text)' : 'var(--color-danger-text)',
      }}>
        {q.difficulty === 'easy' ? '简单' : q.difficulty === 'medium' ? '中等' : '困难'}
      </span>
    )},
    { key: 'question', title: '题目', render: (q: QuestionItem) => <span className="line-clamp-1">{q.question}</span> },
    { key: 'actions', title: '操作', render: (q: QuestionItem) => (
      <div className="flex items-center gap-1">
        <button onClick={() => openEdit(q)} className="p-1.5 rounded-md" style={{ color: 'var(--color-primary)' }}><Edit2 size={14} /></button>
        <button onClick={() => handleDelete(q.id)} className="p-1.5 rounded-md" style={{ color: 'var(--color-danger)' }}><Trash2 size={14} /></button>
      </div>
    )},
  ]

  return (
    <div className="animate-fade-in">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-semibold" style={{ color: 'var(--color-text)' }}>题库管理</h1>
          <p className="text-sm mt-1" style={{ color: 'var(--color-text-secondary)' }}>管理考试题目</p>
        </div>
        <button onClick={openCreate} className="btn-primary px-4 py-2 text-sm">
          <Plus size={16} /> 添加题目
        </button>
      </div>

      <div className="flex flex-wrap gap-3 mb-4">
        <select value={filterCourse} onChange={(e) => { setFilterCourse(e.target.value); setPage(1) }} className="input text-sm" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }}>
          <option value="">全部课程</option>
          {COURSE_OPTIONS.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
        <select value={filterType} onChange={(e) => { setFilterType(e.target.value); setPage(1) }} className="input text-sm" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }}>
          <option value="">全部类型</option>
          {TYPE_OPTIONS.map(t => <option key={t.value} value={t.value}>{t.label}</option>)}
        </select>
        <select value={filterDifficulty} onChange={(e) => { setFilterDifficulty(e.target.value); setPage(1) }} className="input text-sm" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }}>
          <option value="">全部难度</option>
          {DIFFICULTY_OPTIONS.map(d => <option key={d.value} value={d.value}>{d.label}</option>)}
        </select>
      </div>

      {loading ? (
        <div className="flex items-center justify-center h-40" style={{ color: 'var(--color-text-muted)' }}>加载中...</div>
      ) : (
        <AdminTable columns={columns} data={questions} total={total} page={page} onPageChange={setPage} />
      )}

      {/* Create/Edit modal */}
      <AdminModal open={showForm} onClose={() => setShowForm(false)} title={editingId ? '编辑题目' : '添加题目'} width="max-w-2xl">
        <div className="space-y-4">
          {!editingId && (
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>题目ID</label>
              <input value={form.id} onChange={(e) => setForm({ ...form, id: e.target.value })} className="input w-full" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }} placeholder="留空自动生成" />
            </div>
          )}
          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>课程</label>
              <select value={form.course_id} onChange={(e) => setForm({ ...form, course_id: e.target.value })} className="input w-full" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }}>
                {COURSE_OPTIONS.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>类型</label>
              <select value={form.type} onChange={(e) => setForm({ ...form, type: e.target.value })} className="input w-full" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }}>
                {TYPE_OPTIONS.map(t => <option key={t.value} value={t.value}>{t.label}</option>)}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>难度</label>
              <select value={form.difficulty} onChange={(e) => setForm({ ...form, difficulty: e.target.value })} className="input w-full" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }}>
                {DIFFICULTY_OPTIONS.map(d => <option key={d.value} value={d.value}>{d.label}</option>)}
              </select>
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>维度</label>
            <input value={form.dimension} onChange={(e) => setForm({ ...form, dimension: e.target.value })} className="input w-full" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }} placeholder="如：机器学习基础" />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>题目内容</label>
            <textarea value={form.question} onChange={(e) => setForm({ ...form, question: e.target.value })} rows={3} className="input w-full resize-none" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }} />
          </div>

          {form.type === 'choice' && (
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>选项（正确答案标记为答案序号）</label>
              <div className="space-y-2">
                {form.options.map((opt, i) => (
                  <div key={i} className="flex items-center gap-2">
                    <span className="text-xs w-6 shrink-0" style={{ color: 'var(--color-text-muted)' }}>{String.fromCharCode(65 + i)}</span>
                    <input value={opt} onChange={(e) => { const opts = [...form.options]; opts[i] = e.target.value; setForm({ ...form, options: opts }) }} className="input flex-1" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }} />
                  </div>
                ))}
              </div>
              <div className="mt-2">
                <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>正确答案序号（0-3）</label>
                <input type="number" min={0} max={3} value={form.answer as number} onChange={(e) => setForm({ ...form, answer: parseInt(e.target.value) || 0 })} className="input w-24" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }} />
              </div>
            </div>
          )}

          {form.type === 'truefalse' && (
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>正确答案</label>
              <div className="flex gap-2">
                <button onClick={() => setForm({ ...form, answer: true })} className="px-4 py-2 rounded-lg text-sm" style={{ background: form.answer === true ? 'var(--color-success)' : 'var(--color-bg)', color: form.answer === true ? '#fff' : 'var(--color-text)', border: '1px solid var(--color-border)' }}>正确</button>
                <button onClick={() => setForm({ ...form, answer: false })} className="px-4 py-2 rounded-lg text-sm" style={{ background: form.answer === false ? 'var(--color-danger)' : 'var(--color-bg)', color: form.answer === false ? '#fff' : 'var(--color-text)', border: '1px solid var(--color-border)' }}>错误</button>
              </div>
            </div>
          )}

          {form.type === 'shortanswer' && (
            <>
              <div>
                <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>关键词（逗号分隔）</label>
                <input value={form.keywordsText} onChange={(e) => setForm({ ...form, keywordsText: e.target.value })} className="input w-full" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }} placeholder="关键词1,关键词2,关键词3" />
              </div>
              <div>
                <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>参考答案</label>
                <textarea value={form.sample_answer} onChange={(e) => setForm({ ...form, sample_answer: e.target.value })} rows={3} className="input w-full resize-none" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }} />
              </div>
            </>
          )}

          <button onClick={handleSave} className="btn-primary w-full py-2.5">
            {editingId ? '保存修改' : '添加题目'}
          </button>
        </div>
      </AdminModal>
    </div>
  )
}
