import { useState } from 'react'
import { useNavigate, useLocation, Link } from 'react-router-dom'
import { Eye, EyeOff, ArrowRight, Zap, ArrowLeft, Sun, Moon } from 'lucide-react'
import { useStore } from '../store/useStore'
import { authAPI } from '../services/api'

export default function LoginPage() {
  const navigate = useNavigate()
  const location = useLocation()
  const storeLogin = useStore((s) => s.login)
  const darkMode = useStore((s) => s.darkMode)
  const toggleDarkMode = useStore((s) => s.toggleDarkMode)
  const [showPassword, setShowPassword] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')

  const from = (location.state as { from?: string })?.from || '/chat'

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!username.trim() || !password.trim()) {
      setError('请输入用户名和密码')
      return
    }
    setError('')
    setLoading(true)
    try {
      const res = await authAPI.login(username, password)
      const { access_token, user_id, username: name, is_admin } = res.data
      localStorage.setItem('token', access_token)
      storeLogin(user_id, name, is_admin)
      // 拉取头像
      try {
        const me = await authAPI.getMe()
        if (me.data.avatar_url) {
          useStore.getState().setAvatarUrl(user_id, me.data.avatar_url)
        }
      } catch {}
      navigate(is_admin ? '/admin' : from, { replace: true })
    } catch (err: unknown) {
      const msg = err && typeof err === 'object' && 'response' in err
        ? (err as any).response?.data?.detail
        : undefined
      setError(msg || '登录失败，请重试')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-[100dvh] flex items-center justify-center px-4" style={{ background: 'var(--color-bg)' }}>
      <div className="relative w-full max-w-[400px]">
        {/* Theme toggle - top right */}
        <button
          onClick={toggleDarkMode}
          className="absolute top-0 right-0 p-2 rounded-lg transition-colors duration-200"
          style={{ color: 'var(--color-text-muted)' }}
          onMouseEnter={(e) => { e.currentTarget.style.color = 'var(--color-text)' }}
          onMouseLeave={(e) => { e.currentTarget.style.color = 'var(--color-text-muted)' }}
          title={darkMode ? '切换到浅色模式' : '切换到深色模式'}
        >
          {darkMode ? <Sun size={18} /> : <Moon size={18} />}
        </button>

        {/* Back button */}
        <Link
          to="/"
          className="inline-flex items-center gap-1.5 mb-8 text-sm transition-colors duration-200 no-underline"
          style={{ color: 'var(--color-text-muted)' }}
          onMouseEnter={(e) => { e.currentTarget.style.color = 'var(--color-text)' }}
          onMouseLeave={(e) => { e.currentTarget.style.color = 'var(--color-text-muted)' }}
        >
          <ArrowLeft size={16} />
          返回首页
        </Link>

        {/* Logo - centered */}
        <div className="text-center mb-8">
          <div
            className="w-12 h-12 rounded-2xl flex items-center justify-center mx-auto mb-4"
            style={{ background: 'rgba(86, 69, 212, 0.1)' }}
          >
            <Zap size={24} style={{ color: 'var(--color-primary)' }} />
          </div>
          <h1
            className="text-2xl font-semibold mb-1"
            style={{ color: 'var(--color-text)', letterSpacing: '-0.02em' }}
          >
            智学星球
          </h1>
          <p className="text-sm" style={{ color: 'var(--color-text-muted)' }}>
            个性化学习智能体系统
          </p>
        </div>

        {/* Login form */}
        <form onSubmit={handleLogin}>
          {error && (
            <div
              className="mb-5 px-4 py-3 rounded-xl text-sm"
              style={{ background: 'var(--color-danger-tint)', color: 'var(--color-danger-text)' }}
            >
              {error}
            </div>
          )}

          <div className="mb-4">
            <label
              className="block text-sm font-medium mb-2"
              style={{ color: 'var(--color-text)' }}
            >
              用户名
            </label>
            <input
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="请输入用户名"
              autoComplete="username"
              className="input-primary"
            />
          </div>

          <div className="mb-6">
            <label
              className="block text-sm font-medium mb-2"
              style={{ color: 'var(--color-text)' }}
            >
              密码
            </label>
            <div className="relative">
              <input
                type={showPassword ? 'text' : 'password'}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="请输入密码"
                autoComplete="current-password"
                className="input-primary"
                style={{ paddingRight: '48px' }}
              />
              <button
                type="button"
                onClick={() => setShowPassword(!showPassword)}
                className="absolute right-3 top-1/2 -translate-y-1/2 p-1 rounded-lg transition-colors"
                style={{ color: 'var(--color-text-muted)' }}
                onMouseEnter={(e) => { e.currentTarget.style.color = 'var(--color-text)' }}
                onMouseLeave={(e) => { e.currentTarget.style.color = 'var(--color-text-muted)' }}
              >
                {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
              </button>
            </div>
          </div>

          <button
            type="submit"
            disabled={loading}
            className="btn-primary w-full py-3 text-base"
            style={{ opacity: loading ? 0.6 : 1 }}
          >
            {loading ? (
              <div className="w-5 h-5 border-2 border-white/30 border-t-white rounded-full animate-spin" />
            ) : (
              <>
                登录系统
                <ArrowRight size={18} />
              </>
            )}
          </button>
        </form>

        <div className="mt-5 flex items-center justify-between text-sm">
          <Link
            to="/forgot-password"
            className="transition-colors duration-200"
            style={{ color: 'var(--color-primary)', textDecoration: 'none' }}
            onMouseEnter={(e) => { e.currentTarget.style.opacity = '0.7' }}
            onMouseLeave={(e) => { e.currentTarget.style.opacity = '1' }}
          >
            忘记密码?
          </Link>
          <Link
            to="/register"
            className="transition-colors duration-200"
            style={{ color: 'var(--color-primary)', textDecoration: 'none' }}
            onMouseEnter={(e) => { e.currentTarget.style.opacity = '0.7' }}
            onMouseLeave={(e) => { e.currentTarget.style.opacity = '1' }}
          >
            注册账号
          </Link>
        </div>

        {/* Divider */}
        <div className="flex items-center gap-4 my-6">
          <div className="flex-1 h-px" style={{ background: 'var(--color-border-light)' }} />
          <span className="text-xs" style={{ color: 'var(--color-text-muted)' }}>或</span>
          <div className="flex-1 h-px" style={{ background: 'var(--color-border-light)' }} />
        </div>

        {/* Guest access */}
        <button
          onClick={() => { storeLogin(-1, '游客'); navigate(from, { replace: true }) }}
          className="w-full py-3 rounded-xl text-sm font-medium transition-all duration-200"
          style={{
            border: '1px solid var(--color-border)',
            color: 'var(--color-text-secondary)',
            background: 'transparent',
            cursor: 'pointer',
          }}
          onMouseEnter={(e) => {
            e.currentTarget.style.borderColor = 'var(--color-primary)'
            e.currentTarget.style.color = 'var(--color-primary)'
            e.currentTarget.style.background = 'rgba(86, 69, 212, 0.04)'
          }}
          onMouseLeave={(e) => {
            e.currentTarget.style.borderColor = 'var(--color-border)'
            e.currentTarget.style.color = 'var(--color-text-secondary)'
            e.currentTarget.style.background = 'transparent'
          }}
        >
          游客访问
        </button>

      </div>
    </div>
  )
}
