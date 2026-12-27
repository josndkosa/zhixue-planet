import { ReactNode, useEffect, useRef, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import {
  MessageSquare,
  Map,
  BookOpen,
  ClipboardCheck,
  User,
  Zap,
  ChevronLeft,
  ChevronRight,
  Menu,
  BarChart3,
  FileText,
  LogOut,
  FolderKanban,
  SplitSquareHorizontal,
} from 'lucide-react'
import { useStore } from '../../store/useStore'

interface LayoutProps {
  children: ReactNode
}

const navItems = [
  { path: '/dashboard', label: '学习仪表盘', icon: BarChart3 },
  { path: '/chat',      label: '对话学习',   icon: MessageSquare },
  { path: '/learning',  label: '学习中心',   icon: BookOpen },
  { path: '/plan',      label: '学习规划',   icon: Map },
  { path: '/resources', label: '资源中心',   icon: FolderKanban },
  { path: '/arena',     label: '双画像实验室', icon: SplitSquareHorizontal },
  { path: '/exam',      label: '考试中心',   icon: ClipboardCheck },
  { path: '/report',    label: '学情报告',   icon: FileText },
  { path: '/profile',   label: '个人中心',   icon: User },
]

const SIDEBAR_EXPANDED = 260
const SIDEBAR_COLLAPSED = 72

export default function Layout({ children }: LayoutProps) {
  const location = useLocation()
  const navigate = useNavigate()
  const { username, userId, logout, avatarByUser } = useStore()
  const avatarUrl = userId ? avatarByUser[userId] : undefined
  const [collapsed, setCollapsed] = useState(false)
  const [mobileOpen, setMobileOpen] = useState(false)
  const [userMenuOpen, setUserMenuOpen] = useState(false)
  const userMenuRef = useRef<HTMLDivElement>(null)
  const userMenuTimeout = useRef<number | null>(null)

  // Close on outside click + Escape
  useEffect(() => {
    if (!userMenuOpen) return
    const onDocClick = (e: MouseEvent) => {
      if (userMenuRef.current && !userMenuRef.current.contains(e.target as Node)) {
        setUserMenuOpen(false)
      }
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setUserMenuOpen(false)
    }
    document.addEventListener('mousedown', onDocClick)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDocClick)
      document.removeEventListener('keydown', onKey)
    }
  }, [userMenuOpen])

  const openMenu = () => {
    if (userMenuTimeout.current) window.clearTimeout(userMenuTimeout.current)
    setUserMenuOpen(true)
  }
  const scheduleClose = () => {
    if (userMenuTimeout.current) window.clearTimeout(userMenuTimeout.current)
    userMenuTimeout.current = window.setTimeout(() => setUserMenuOpen(false), 120)
  }

  const handleLogout = () => {
    setUserMenuOpen(false)
    logout()
    navigate('/login', { replace: true })
  }

  const sidebarW = collapsed ? SIDEBAR_COLLAPSED : SIDEBAR_EXPANDED

  return (
    <div className="min-h-screen flex bg-[var(--color-bg)]">
      {/* Mobile overlay */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/30 lg:hidden"
          onClick={() => setMobileOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-50 flex flex-col border-r transition-all duration-300 ease-out
          ${mobileOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'}
          `}
        style={{ width: sidebarW, background: 'var(--color-bg-secondary)', borderColor: 'var(--color-border-light)' }}
      >
        {/* Logo */}
        <div className="flex items-center h-16 px-4 border-b" style={{ borderColor: 'var(--color-border-light)' }}>
          <Link to="/" className="flex items-center gap-3 flex-1 min-w-0">
            <div className="w-9 h-9 rounded-[10px] flex items-center justify-center shrink-0" style={{ background: 'var(--color-primary)' }}>
              <Zap className="w-5 h-5 text-white" />
            </div>
            {!collapsed && (
              <span className="font-semibold text-lg whitespace-nowrap tracking-tight text-[var(--color-text)]">
                智学星球
              </span>
            )}
          </Link>
          <button
            onClick={() => setCollapsed(!collapsed)}
            className="hidden lg:flex items-center justify-center w-7 h-7 rounded-md text-[var(--color-text-muted)] hover:text-[var(--color-text)] hover:bg-black/[0.04] dark:hover:bg-white/[0.06] transition-colors"
          >
            {collapsed ? <ChevronRight size={16} /> : <ChevronLeft size={16} />}
          </button>
        </div>

        {/* Navigation — macOS 风：浅色胶囊选中态，图标用品牌色点睛 */}
        <nav className="flex-1 py-4 px-3 space-y-0.5 overflow-y-auto">
          {navItems.map((item) => {
            const Icon = item.icon
            const isActive = location.pathname === item.path
            return (
              <Link
                key={item.path}
                to={item.path}
                onClick={() => setMobileOpen(false)}
                className={`flex items-center gap-3 px-3 py-2 rounded-lg text-[15px] transition-all duration-200 relative
                  ${isActive
                    ? 'font-medium text-[var(--color-text)]'
                    : 'text-[var(--color-text-secondary)] hover:text-[var(--color-text)] hover:bg-black/[0.04] dark:hover:bg-white/[0.06]'
                  }`}
                style={isActive ? {
                  background: 'var(--color-bg-elevated)',
                  boxShadow: '0 1px 2px rgba(0,0,0,0.06), 0 0 0 1px var(--color-border-light)',
                } : undefined}
              >
                <Icon
                  size={18}
                  strokeWidth={isActive ? 2.2 : 1.8}
                  className="shrink-0"
                  style={isActive ? { color: 'var(--color-primary)' } : undefined}
                />
                {!collapsed && <span className="whitespace-nowrap">{item.label}</span>}
              </Link>
            )
          })}
        </nav>

        {/* Footer */}
        {!collapsed && (
          <div className="p-4 border-t" style={{ borderColor: 'var(--color-border-light)' }}>
            <p className="text-xs text-[var(--color-text-muted)]">智学星球 v1.0.0</p>
          </div>
        )}
      </aside>

      {/* Main area */}
      <div
        className="flex-1 flex flex-col min-h-screen transition-all duration-300"
        style={{ marginLeft: sidebarW }}
      >
        {/* Topbar — 苹果官网式毛玻璃：高透明 + saturate + 发丝边框 */}
        <header
          className="sticky top-0 z-30 h-16 border-b flex items-center px-4 lg:px-6"
          style={{
            background: 'color-mix(in srgb, var(--color-bg-secondary) 72%, transparent)',
            backdropFilter: 'saturate(180%) blur(20px)',
            WebkitBackdropFilter: 'saturate(180%) blur(20px)',
            borderColor: 'var(--color-border-light)',
          }}
        >
          {/* Mobile menu button */}
          <button
            onClick={() => setMobileOpen(true)}
            className="lg:hidden p-2 -ml-2 rounded-lg text-[var(--color-text-secondary)] hover:text-[var(--color-text)] hover:bg-black/[0.04] dark:hover:bg-white/[0.06] transition-colors mr-3"
          >
            <Menu size={20} />
          </button>

          {/* Spacer */}
          <div className="flex-1" />

          {/* User menu */}
          <div
            ref={userMenuRef}
            className="relative"
            onMouseEnter={openMenu}
            onMouseLeave={scheduleClose}
          >
            <button
              type="button"
              aria-haspopup="menu"
              aria-expanded={userMenuOpen}
              onClick={() => setUserMenuOpen(v => !v)}
              onFocus={openMenu}
              onBlur={scheduleClose}
              className="flex items-center gap-2 p-1.5 pr-3 rounded-lg hover:bg-[var(--color-bg-elevated)] transition-colors"
              style={{ color: 'var(--color-text)' }}
            >
              <div className="w-8 h-8 rounded-full bg-gradient-to-br from-primary to-accent flex items-center justify-center overflow-hidden">
                {avatarUrl ? (
                  <img src={avatarUrl} alt="头像" className="w-full h-full object-cover" />
                ) : (
                  <User size={16} className="text-white" />
                )}
              </div>
            </button>

            <div
              role="menu"
              className={`absolute right-0 top-full mt-2 w-56 rounded-xl border origin-top-right transition-all duration-150 motion-reduce:transition-none ${
                userMenuOpen
                  ? 'opacity-100 translate-y-0 pointer-events-auto'
                  : 'opacity-0 -translate-y-1 pointer-events-none'
              }`}
              style={{
                background: 'var(--color-bg-elevated)',
                borderColor: 'var(--color-border)',
                boxShadow: '0 8px 24px -8px rgba(0,0,0,0.18)',
                zIndex: 40,
              }}
            >
              <div className="px-4 py-3 border-b" style={{ borderColor: 'var(--color-border)' }}>
                <p className="text-xs" style={{ color: 'var(--color-text-muted)' }}>已登录</p>
                <p className="text-sm font-medium truncate" style={{ color: 'var(--color-text)' }}>
                  {username || '未登录'}
                </p>
              </div>
              <div className="py-1">
                <Link
                  to="/profile"
                  role="menuitem"
                  onClick={() => setUserMenuOpen(false)}
                  className="flex items-center gap-2.5 px-4 py-2 text-sm transition-colors hover:bg-[var(--color-bg-secondary)]"
                  style={{ color: 'var(--color-text)' }}
                >
                  <User size={15} style={{ color: 'var(--color-text-secondary)' }} />
                  个人主页
                </Link>
                <button
                  type="button"
                  role="menuitem"
                  onClick={handleLogout}
                  className="w-full flex items-center gap-2.5 px-4 py-2 text-sm transition-colors hover:bg-[var(--color-bg-secondary)]"
                  style={{ color: 'var(--color-danger)' }}
                >
                  <LogOut size={15} style={{ color: 'var(--color-danger)' }} />
                  退出登录
                </button>
              </div>
            </div>
          </div>
        </header>

        {/* Content */}
        <main className="flex-1">
          {children}
        </main>
      </div>
    </div>
  )
}
