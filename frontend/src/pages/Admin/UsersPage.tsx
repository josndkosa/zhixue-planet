import { useState, useEffect, useCallback } from 'react'
import { Search, Edit2, Key, UserX, UserCheck, BarChart3 } from 'lucide-react'
import { adminAPI } from '../../services/api'
import AdminTable from '../../components/Admin/AdminTable'
import AdminModal from '../../components/Admin/AdminModal'
import UserExamRecordsModal from '../../components/Admin/UserExamRecordsModal'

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

  const handleViewExam = (user: UserItem) => {
    setExamUser(user)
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
      <UserExamRecordsModal
        user={examUser}
        onClose={() => setExamUser(null)}
      />
    </div>
  )
}
