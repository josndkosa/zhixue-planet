import { useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { BarChart3, Users, HelpCircle, BookOpen, ChevronLeft, Menu, ArrowLeft, Shield, MessageSquare, Brain, Sparkles, Database, FlaskConical, ScrollText } from 'lucide-react'
import { useStore } from '../../store/useStore'

const navItems = [
  { path: '/admin', label: '数据统计', icon: BarChart3, end: true },
  { path: '/admin/users', label: '用户管理', icon: Users },
  { path: '/admin/chat-sessions', label: 'AI 对话管理', icon: MessageSquare },
  { path: '/admin/profiles', label: '学习画像', icon: Brain },
  { path: '/admin/questions', label: '题库管理', icon: HelpCircle },
  { path: '/admin/courses', label: '课程管理', icon: BookOpen },
  { path: '/admin/knowledge-base', label: '知识库引擎', icon: Database },
  { path: '/admin/resources', label: '资源管理', icon: Sparkles },
  { path: '/admin/evaluation', label: '评测与消融实证', icon: FlaskConical },
  { path: '/admin/audit-logs', label: '操作审计日志', icon: ScrollText },
]

export default function AdminLayout() {
  const [collapsed, setCollapsed] = useState(false)
  const [mobileOpen, setMobileOpen] = useState(false)
  const username = useStore((s) => s.username)
  const navigate = useNavigate()

  return (
    <div className="min-h-screen flex" style={{ background: 'var(--color-bg)' }}>
      {/* Mobile overlay */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 bg-black/50 lg:hidden" onClick={() => setMobileOpen(false)} />
      )}

      {/* Sidebar */}
      <aside
        className={`fixed lg:static inset-y-0 left-0 z-50 flex flex-col transition-all duration-200 ${mobileOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'}`}
        style={{
          width: collapsed ? 72 : 260,
          background: 'var(--color-bg-secondary)',
          borderRight: '1px solid var(--color-border)',
        }}
      >
        {/* Header */}
        <div className="flex items-center justify-between p-4 h-16 shrink-0" style={{ borderBottom: '1px solid var(--color-border)' }}>
          {!collapsed && (
            <div className="flex items-center gap-2">
              <div className="w-8 h-8 rounded-lg flex items-center justify-center" style={{ background: 'var(--color-danger)' }}>
                <Shield size={16} className="text-white" />
              </div>
              <span className="text-sm font-semibold" style={{ color: 'var(--color-text)' }}>管理后台</span>
            </div>
          )}
          <button
            onClick={() => setCollapsed(!collapsed)}
            className="hidden lg:flex items-center justify-center w-8 h-8 rounded-lg transition-colors"
            style={{ color: 'var(--color-text-muted)' }}
          >
            <ChevronLeft size={18} style={{ transform: collapsed ? 'rotate(180deg)' : 'none', transition: 'transform 0.2s' }} />
          </button>
        </div>

        {/* Nav */}
        <nav className="flex-1 p-3 space-y-1 overflow-y-auto">
          {navItems.map((item) => (
            <NavLink
              key={item.path}
              to={item.path}
              end={item.end}
              onClick={() => setMobileOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-all duration-150 ${
                  isActive ? 'text-white' : ''
                }`
              }
              style={({ isActive }) => ({
                background: isActive ? 'var(--color-text)' : 'transparent',
                color: isActive ? '#fff' : 'var(--color-text-secondary)',
              })}
            >
              <item.icon size={18} />
              {!collapsed && <span>{item.label}</span>}
            </NavLink>
          ))}
        </nav>

        {/* Footer */}
        {!collapsed && (
          <div className="p-4 text-xs" style={{ color: 'var(--color-text-muted)', borderTop: '1px solid var(--color-border)' }}>
            管理后台 v1.0
          </div>
        )}
      </aside>

      {/* Main content */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top bar */}
        <header className="sticky top-0 z-30 flex items-center justify-between px-6 h-16 shrink-0" style={{
          background: 'var(--color-bg)',
          borderBottom: '1px solid var(--color-border)',
          backdropFilter: 'blur(8px)',
        }}>
          <div className="flex items-center gap-3">
            <button
              onClick={() => setMobileOpen(true)}
              className="lg:hidden flex items-center justify-center w-9 h-9 rounded-lg"
              style={{ color: 'var(--color-text-secondary)' }}
            >
              <Menu size={20} />
            </button>
            <button
              onClick={() => navigate('/chat')}
              className="flex items-center gap-2 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors"
              style={{ color: 'var(--color-text-secondary)', border: '1px solid var(--color-border)' }}
            >
              <ArrowLeft size={14} />
              返回前台
            </button>
          </div>
          <div className="flex items-center gap-2">
            <span className="text-xs px-2 py-0.5 rounded-full font-medium" style={{ background: 'var(--color-danger)', color: '#fff' }}>管理员</span>
            <span className="text-sm" style={{ color: 'var(--color-text-secondary)' }}>{username}</span>
          </div>
        </header>

        {/* Page content */}
        <main className="flex-1 p-6 overflow-auto">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
