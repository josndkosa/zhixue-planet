import { useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { Eye, EyeOff, KeyRound, ArrowRight, Zap, CheckCircle } from 'lucide-react'
import { authAPI } from '../services/api'

export default function ForgotPasswordPage() {
  const navigate = useNavigate()
  const [showPassword, setShowPassword] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState(false)

  const [username, setUsername] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!username.trim() || !newPassword.trim()) {
      setError('请输入用户名和新密码')
      return
    }
    if (newPassword.length < 3) {
      setError('密码长度至少3位')
      return
    }
    if (newPassword !== confirmPassword) {
      setError('两次密码输入不一致')
      return
    }
    setError('')
    setLoading(true)
    try {
      await authAPI.forgotPassword(username, newPassword)
      setSuccess(true)
    } catch (err: any) {
      setError(err.response?.data?.detail || '重置失败，请重试')
    } finally {
      setLoading(false)
    }
  }

  if (success) {
    return (
      <div className="min-h-screen flex items-center justify-center px-4" style={{ background: 'var(--color-bg-secondary)' }}>
        <div className="relative w-full max-w-md">
          <div className="bg-white rounded-xl border border-[var(--color-border)] p-8 text-center">
            <div className="w-16 h-16 rounded-full flex items-center justify-center mx-auto mb-4" style={{ background: 'var(--color-tint-mint)' }}>
              <CheckCircle size={32} style={{ color: 'var(--color-success-text)' }} />
            </div>
            <h2 className="text-xl font-semibold mb-2" style={{ color: 'var(--color-text)' }}>密码重置成功</h2>
            <p className="text-sm mb-6" style={{ color: 'var(--color-text-secondary)' }}>
              账号 <span className="font-medium" style={{ color: 'var(--color-text)' }}>{username}</span> 的密码已更新
            </p>
            <button
              onClick={() => navigate('/login', { replace: true })}
              className="btn-primary w-full py-3 text-base"
            >
              去登录
              <ArrowRight size={18} />
            </button>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="min-h-screen flex items-center justify-center relative overflow-hidden px-4" style={{ background: 'var(--color-bg-secondary)' }}>
      <div className="absolute inset-0 overflow-hidden">
        <div className="absolute top-20 left-[15%] w-4 h-4 rounded-full opacity-60" style={{ background: 'var(--color-tint-lavender)' }} />
        <div className="absolute bottom-32 right-[20%] w-3 h-3 rounded-full opacity-60" style={{ background: 'var(--color-tint-yellow)' }} />
      </div>

      <div className="relative w-full max-w-md">
        <Link to="/" className="text-center mb-8 block">
          <div className="inline-flex items-center justify-center w-14 h-14 rounded-xl mb-4" style={{ background: 'var(--color-tint-lavender)' }}>
            <Zap size={28} style={{ color: 'var(--color-primary)' }} />
          </div>
          <h1 className="text-3xl font-semibold" style={{ color: 'var(--color-text)' }}>智学星球</h1>
          <p className="text-sm mt-2" style={{ color: 'var(--color-text-muted)' }}>重置你的密码</p>
        </Link>

        <div className="bg-white rounded-xl border border-[var(--color-border)] p-8">
          <div className="flex items-center gap-2 mb-6">
            <KeyRound size={18} style={{ color: 'var(--color-primary)' }} />
            <h2 className="text-lg font-semibold" style={{ color: 'var(--color-text)' }}>找回密码</h2>
          </div>

          {error && (
            <div className="mb-4 px-4 py-3 rounded-lg text-sm" style={{ background: 'var(--color-danger-tint)', color: 'var(--color-danger-text)' }}>
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit}>
            <div className="mb-4">
              <label className="block text-xs font-medium mb-2" style={{ color: 'var(--color-text-secondary)' }}>用户名</label>
              <input
                type="text"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="请输入注册时的用户名"
                className="input"
              />
            </div>

            <div className="mb-4">
              <label className="block text-xs font-medium mb-2" style={{ color: 'var(--color-text-secondary)' }}>新密码</label>
              <div className="relative">
                <input
                  type={showPassword ? 'text' : 'password'}
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  placeholder="请输入新密码（至少3位）"
                  className="input pr-12"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 transition-colors"
                  style={{ color: 'var(--color-text-muted)' }}
                >
                  {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              </div>
            </div>

            <div className="mb-6">
              <label className="block text-xs font-medium mb-2" style={{ color: 'var(--color-text-secondary)' }}>确认新密码</label>
              <input
                type="password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="请再次输入新密码"
                className="input"
              />
            </div>

            <button
              type="submit"
              disabled={loading}
              className="btn-primary w-full py-3 text-base disabled:opacity-50"
            >
              {loading ? (
                <div className="w-5 h-5 border-2 border-white/30 border-t-white rounded-full animate-spin" />
              ) : (
                <>
                  重置密码
                  <ArrowRight size={18} />
                </>
              )}
            </button>
          </form>

          <p className="mt-5 text-center text-sm" style={{ color: 'var(--color-text-muted)' }}>
            想起密码了？{' '}
            <Link to="/login" style={{ color: 'var(--color-primary)' }}>去登录</Link>
          </p>
        </div>
      </div>
    </div>
  )
}
