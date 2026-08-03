import { useState, useEffect, useCallback } from 'react'
import { Search, Edit2, Key, UserX, UserCheck, BarChart3 } from 'lucide-react'
import { Radar, RadarChart, PolarGrid, PolarAngleAxis, PolarRadiusAxis, ResponsiveContainer, AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip } from 'recharts'
import { adminAPI } from '../../services/api'
import AdminTable from '../../components/Admin/AdminTable'
import AdminModal from '../../components/Admin/AdminModal'

interface ExamRecordItem {
  id: string; timestamp: number; difficulty: string; courses: string[]
  total_questions: number; correct_count: number; exam_score: number
  posture_score: number; composite_score: number
  dimension_scores: Record<string, { correct: number; total: number }>
}

interface UserItem {
  id: number; username: string; email: string; major: string; grade: string
  is_admin: boolean; is_active: boolean; created_at: string
}

export default function UsersPage() {
  const [users, setUsers] = useState<UserItem[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [search, setSearch] = useState('')
  const [debouncedSearch, setDebouncedSearch] = useState('')
  const [loading, setLoading] = useState(true)

  const [editUser, setEditUser] = useState<UserItem | null>(null)
  const [editForm, setEditForm] = useState({ email: '', major: '', grade: '' })
  const [resetUser, setResetUser] = useState<UserItem | null>(null)
  const [newPassword, setNewPassword] = useState('')

  const [examUser, setExamUser] = useState<UserItem | null>(null)
  const [examRecords, setExamRecords] = useState<ExamRecordItem[]>([])
  const [examLoading, setExamLoading] = useState(false)
  const [selectedRecordIdx, setSelectedRecordIdx] = useState(0)

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(search)
      setPage(1)
    }, 300)
    return () => clearTimeout(timer)
  }, [search])

  const loadUsers = useCallback(async () => {
    setLoading(true)
    try {
      const res = await adminAPI.getUsers({ search: debouncedSearch, page, page_size: 20 })
      setUsers(res.data.items)
      setTotal(res.data.total)
    } finally {
      setLoading(false)
    }
  }, [debouncedSearch, page])

  useEffect(() => { loadUsers() }, [loadUsers])

  const handleEdit = async () => {
    if (!editUser) return
    await adminAPI.updateUser(editUser.id, editForm)
    setEditUser(null)
    loadUsers()
  }

  const handleResetPassword = async () => {
    if (!resetUser || !newPassword) return
    await adminAPI.resetUserPassword(resetUser.id, newPassword)
    setResetUser(null)
    setNewPassword('')
  }

  const handleToggleActive = async (userId: number) => {
    await adminAPI.toggleUserActive(userId)
    loadUsers()
  }

  const handleViewExam = async (user: UserItem) => {
    setExamUser(user)
    setExamLoading(true)
    setSelectedRecordIdx(0)
    try {
      const res = await adminAPI.getUserExamRecords(user.id)
      setExamRecords(res.data.records || [])
    } catch {
      setExamRecords([])
    } finally {
      setExamLoading(false)
    }
  }

  const columns = [
    { key: 'id', title: 'ID', width: '60px' },
    { key: 'username', title: '用户名' },
    { key: 'email', title: '邮箱', render: (u: UserItem) => u.email || '-' },
    { key: 'major', title: '专业', render: (u: UserItem) => u.major || '-' },
    { key: 'grade', title: '年级', render: (u: UserItem) => u.grade || '-' },
    {
      key: 'status', title: '状态', render: (u: UserItem) => (
        <div className="flex items-center gap-2">
          <span className="text-xs px-2 py-0.5 rounded-full" style={{
            background: u.is_active ? 'var(--color-tint-mint)' : 'var(--color-tint-rose)',
            color: u.is_active ? 'var(--color-success)' : 'var(--color-danger)',
          }}>
            {u.is_active ? '正常' : '禁用'}
          </span>
          {u.is_admin && <span className="text-xs px-2 py-0.5 rounded-full" style={{ background: 'var(--color-danger)', color: '#fff' }}>管理员</span>}
        </div>
      ),
    },
    { key: 'created_at', title: '注册时间', render: (u: UserItem) => u.created_at ? new Date(u.created_at).toLocaleDateString() : '-' },
    {
      key: 'actions', title: '操作', render: (u: UserItem) => (
        <div className="flex items-center gap-1">
          <button onClick={() => { setEditUser(u); setEditForm({ email: u.email || '', major: u.major || '', grade: u.grade || '' }) }}
            className="p-1.5 rounded-md transition-colors" style={{ color: 'var(--color-primary)' }} title="编辑">
            <Edit2 size={14} />
          </button>
          <button onClick={() => { setResetUser(u); setNewPassword('') }}
            className="p-1.5 rounded-md transition-colors" style={{ color: 'var(--color-warning)' }} title="重置密码">
            <Key size={14} />
          </button>
          <button onClick={() => handleViewExam(u)}
            className="p-1.5 rounded-md transition-colors" style={{ color: 'var(--color-primary)' }} title="查看考试">
            <BarChart3 size={14} />
          </button>
          {!u.is_admin && (
            <button onClick={() => handleToggleActive(u.id)}
              className="p-1.5 rounded-md transition-colors" style={{ color: u.is_active ? 'var(--color-danger)' : 'var(--color-success)' }} title={u.is_active ? '禁用' : '启用'}>
              {u.is_active ? <UserX size={14} /> : <UserCheck size={14} />}
            </button>
          )}
        </div>
      ),
    },
  ]

  return (
    <div className="animate-fade-in">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-semibold" style={{ color: 'var(--color-text)' }}>用户管理</h1>
          <p className="text-sm mt-1" style={{ color: 'var(--color-text-secondary)' }}>管理所有注册用户</p>
        </div>
      </div>

      <div className="mb-4">
        <div className="relative max-w-sm">
          <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2" style={{ color: 'var(--color-text-muted)' }} />
          <input
            type="text"
            value={search}
            onChange={(e) => { setSearch(e.target.value) }}
            placeholder="搜索用户名或邮箱..."
            className="input pl-9 w-full"
            style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }}
          />
        </div>
      </div>

      {loading ? (
        <div className="flex items-center justify-center h-40" style={{ color: 'var(--color-text-muted)' }}>加载中...</div>
      ) : (
        <AdminTable columns={columns} data={users} total={total} page={page} onPageChange={setPage} />
      )}

      {/* Edit modal */}
      <AdminModal open={!!editUser} onClose={() => setEditUser(null)} title={`编辑用户 - ${editUser?.username}`}>
        <div className="space-y-4">
          <div>
            <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>邮箱</label>
            <input value={editForm.email} onChange={(e) => setEditForm({ ...editForm, email: e.target.value })} className="input w-full" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }} />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>专业</label>
            <input value={editForm.major} onChange={(e) => setEditForm({ ...editForm, major: e.target.value })} className="input w-full" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }} />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>年级</label>
            <input value={editForm.grade} onChange={(e) => setEditForm({ ...editForm, grade: e.target.value })} className="input w-full" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }} />
          </div>
          <button onClick={handleEdit} className="btn-primary w-full py-2.5">保存</button>
        </div>
      </AdminModal>

      {/* Reset password modal */}
      <AdminModal open={!!resetUser} onClose={() => setResetUser(null)} title={`重置密码 - ${resetUser?.username}`}>
        <div className="space-y-4">
          <div>
            <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>新密码</label>
            <input value={newPassword} onChange={(e) => setNewPassword(e.target.value)} className="input w-full" style={{ background: 'var(--color-bg)', color: 'var(--color-text)' }} placeholder="请输入新密码" />
          </div>
          <button onClick={handleResetPassword} disabled={!newPassword} className="btn-primary w-full py-2.5 disabled:opacity-40">确认重置</button>
        </div>
      </AdminModal>

      {/* Exam records modal */}
      <AdminModal open={!!examUser} onClose={() => setExamUser(null)} title={`考试记录 - ${examUser?.username}`}>
        {examLoading ? (
          <div className="flex items-center justify-center h-40" style={{ color: 'var(--color-text-muted)' }}>加载中...</div>
        ) : examRecords.length === 0 ? (
          <div className="text-center py-12">
            <BarChart3 size={40} className="mx-auto mb-3 opacity-20" style={{ color: 'var(--color-text-muted)' }} />
            <p className="text-sm" style={{ color: 'var(--color-text-secondary)' }}>暂无考试记录</p>
          </div>
        ) : (
          <div className="space-y-4">
            {/* Record selector */}
            {examRecords.length > 1 && (
              <div className="flex gap-2 overflow-x-auto pb-1">
                {examRecords.map((r, i) => (
                  <button
                    key={r.id}
                    onClick={() => setSelectedRecordIdx(i)}
                    className="px-3 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap transition-colors"
                    style={{
                      background: selectedRecordIdx === i ? 'var(--color-primary)' : 'var(--color-bg)',
                      color: selectedRecordIdx === i ? '#fff' : 'var(--color-text-secondary)',
                      border: '1px solid var(--color-border)',
                    }}
                  >
                    {new Date(r.timestamp).toLocaleDateString()} {r.composite_score}分
                  </button>
                ))}
              </div>
            )}

            {/* Selected record detail */}
            {(() => {
              const record = examRecords[selectedRecordIdx]
              if (!record) return null
              const radarData = Object.entries(record.dimension_scores).map(([dim, { correct, total }]) => ({
                dimension: dim,
                score: total > 0 ? Math.round((correct / total) * 100) : 0,
              }))
              const trendData = [...examRecords].reverse().map((r, i) => ({
                name: `#${i + 1}`,
                score: r.composite_score,
                exam: r.exam_score,
              }))
              return (
                <>
                  {/* Score trend */}
                  {trendData.length > 1 && (
                    <div className="rounded-xl p-4" style={{ background: 'var(--color-bg)', border: '1px solid var(--color-border)' }}>
                      <h4 className="text-sm font-semibold mb-3" style={{ color: 'var(--color-text)' }}>成绩趋势</h4>
                      <div className="h-40">
                        <ResponsiveContainer width="100%" height="100%">
                          <AreaChart data={trendData}>
                            <defs>
                              <linearGradient id="gradTrend" x1="0" y1="0" x2="0" y2="1">
                                <stop offset="5%" stopColor="var(--color-primary)" stopOpacity={0.2} />
                                <stop offset="95%" stopColor="var(--color-primary)" stopOpacity={0} />
                              </linearGradient>
                            </defs>
                            <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
                            <XAxis dataKey="name" tick={{ fill: 'var(--color-text-muted)', fontSize: 10 }} />
                            <YAxis domain={[0, 100]} tick={{ fill: 'var(--color-text-muted)', fontSize: 10 }} />
                            <Tooltip contentStyle={{ background: 'var(--color-bg)', border: '1px solid var(--color-border)', borderRadius: 8, fontSize: 12 }} />
                            <Area type="monotone" dataKey="score" name="综合分" stroke="var(--color-primary)" fill="url(#gradTrend)" strokeWidth={2} />
                            <Area type="monotone" dataKey="exam" name="考试分" stroke="var(--color-success)" fill="none" strokeWidth={1.5} strokeDasharray="4 4" />
                          </AreaChart>
                        </ResponsiveContainer>
                      </div>
                    </div>
                  )}

                  {/* Score summary */}
                  <div className="grid grid-cols-3 gap-3">
                    {[
                      { label: '考试得分', value: record.exam_score },
                      { label: '坐姿得分', value: record.posture_score },
                      { label: '综合得分', value: record.composite_score },
                    ].map(s => (
                      <div key={s.label} className="rounded-xl p-3 text-center" style={{ background: 'var(--color-bg)', border: '1px solid var(--color-border)' }}>
                        <p className="text-xs mb-1" style={{ color: 'var(--color-text-muted)' }}>{s.label}</p>
                        <p className="text-xl font-bold" style={{ color: 'var(--color-primary)' }}>{s.value}</p>
                      </div>
                    ))}
                  </div>

                  {/* Radar chart */}
                  {radarData.length >= 3 && (
                    <div className="rounded-xl p-4" style={{ background: 'var(--color-bg)', border: '1px solid var(--color-border)' }}>
                      <h4 className="text-sm font-semibold mb-3" style={{ color: 'var(--color-text)' }}>能力雷达图</h4>
                      <div className="h-56">
                        <ResponsiveContainer width="100%" height="100%">
                          <RadarChart cx="50%" cy="50%" outerRadius="70%" data={radarData}>
                            <PolarGrid stroke="var(--color-border)" />
                            <PolarAngleAxis dataKey="dimension" tick={{ fill: 'var(--color-text-secondary)', fontSize: 11 }} />
                            <PolarRadiusAxis angle={30} domain={[0, 100]} tick={false} />
                            <Radar name="得分" dataKey="score" stroke="var(--color-primary)" fill="var(--color-primary)" fillOpacity={0.2} />
                          </RadarChart>
                        </ResponsiveContainer>
                      </div>
                    </div>
                  )}

                  {/* Dimension detail */}
                  <div className="space-y-2">
                    {radarData.map(item => (
                      <div key={item.dimension} className="flex items-center gap-3">
                        <span className="text-xs w-20 shrink-0" style={{ color: 'var(--color-text-secondary)' }}>{item.dimension}</span>
                        <div className="flex-1 h-1.5 rounded-full" style={{ background: 'var(--color-border)' }}>
                          <div className="h-full rounded-full" style={{ width: `${item.score}%`, background: item.score >= 60 ? 'var(--color-success)' : 'var(--color-danger)' }} />
                        </div>
                        <span className="text-xs font-medium w-8 text-right" style={{ color: 'var(--color-text)' }}>{item.score}%</span>
                      </div>
                    ))}
                  </div>

                  {/* Meta */}
                  <p className="text-xs" style={{ color: 'var(--color-text-muted)' }}>
                    {record.difficulty === 'easy' ? '简单' : record.difficulty === 'medium' ? '中等' : '困难'}难度
                    {record.courses.length} 门课程
                    {record.total_questions} 道题
                    正确 {record.correct_count} 道
                  </p>
                </>
              )
            })()}
          </div>
        )}
      </AdminModal>
    </div>
  )
}
