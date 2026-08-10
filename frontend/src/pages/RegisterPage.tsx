import { useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { Eye, EyeOff, UserPlus, ArrowRight, Zap, GraduationCap } from 'lucide-react'
import { useStore } from '../store/useStore'
import { authAPI } from '../services/api'

export default function RegisterPage() {
  const navigate = useNavigate()
  const storeLogin = useStore((s) => s.login)
  const [showPassword, setShowPassword] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [email, setEmail] = useState('')
  const [major, setMajor] = useState('')
  const [grade, setGrade] = useState('')
  // P0-4：先验信息（结构化）
  const [educationLevel, setEducationLevel] = useState('本科')
  const [doEntranceTest, setDoEntranceTest] = useState(true)

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!username.trim() || !password.trim()) {
      setError('请输入用户名和密码')
      return
    }
    if (password.length < 3) {
      setError('密码长度至少3位')
      return
    }
    if (password !== confirmPassword) {
      setError('两次密码输入不一致')
      return
    }
    setError('')
    setLoading(true)
    try {
      const res = await authAPI.register(
        username, password,
        email || undefined,
        major || undefined,
        grade || undefined,
        educationLevel || undefined,
      )
      const { access_token, user_id, username: name } = res.data
      localStorage.setItem('token', access_token)
      storeLogin(user_id, name)
      // P0-4：勾选测评则跳 /entrance-test，否则直进 chat
      navigate(doEntranceTest ? '/entrance-test' : '/chat', { replace: true })
    } catch (err: any) {
      setError(err.response?.data?.detail || '注册失败，请重试')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center relative overflow-hidden px-4 py-8" style={{ background: 'var(--color-bg-secondary)' }}>
      <div className="absolute inset-0 overflow-hidden">
        <div className="absolute top-20 left-[15%] w-4 h-4 rounded-full opacity-60" style={{ background: 'var(--color-tint-lavender)' }} />
        <div className="absolute top-40 right-[20%] w-3 h-3 rounded-full opacity-60" style={{ background: 'var(--color-tint-mint)' }} />
        <div className="absolute bottom-32 left-[25%] w-3.5 h-3.5 rounded-full opacity-60" style={{ background: 'var(--color-tint-peach)' }} />
      </div>

      <div className="relative w-full max-w-md">
        <Link to="/" className="text-center mb-8 block">
          <div className="inline-flex items-center justify-center w-14 h-14 rounded-xl mb-4" style={{ background: 'var(--color-tint-lavender)' }}>
            <Zap size={28} style={{ color: 'var(--color-primary)' }} />
          </div>
          <h1 className="text-3xl font-semibold" style={{ color: 'var(--color-text)' }}>智学星球</h1>
          <p className="text-sm mt-2" style={{ color: 'var(--color-text-muted)' }}>创建你的学习账号</p>
        </Link>

        <div className="bg-white rounded-xl border border-[var(--color-border)] p-8">
          <div className="flex items-center gap-2 mb-6">
            <UserPlus size={18} style={{ color: 'var(--color-primary)' }} />
            <h2 className="text-lg font-semibold" style={{ color: 'var(--color-text)' }}>注册账号</h2>
          </div>

          {error && (
            <div className="mb-4 px-4 py-3 rounded-lg text-sm" style={{ background: 'var(--color-danger-tint)', color: 'var(--color-danger-text)' }}>
              {error}
            </div>
          )}

          <form onSubmit={handleRegister}>
            <div className="mb-4">
              <label className="block text-xs font-medium mb-2" style={{ color: 'var(--color-text-secondary)' }}>用户名 *</label>
              <input
                type="text"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="请输入用户名（2-50个字符）"
                className="input"
              />
            </div>

            <div className="mb-4">
              <label className="block text-xs font-medium mb-2" style={{ color: 'var(--color-text-secondary)' }}>密码 *</label>
              <div className="relative">
                <input
                  type={showPassword ? 'text' : 'password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="请输入密码（至少3位）"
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

            <div className="mb-4">
              <label className="block text-xs font-medium mb-2" style={{ color: 'var(--color-text-secondary)' }}>确认密码 *</label>
              <input
                type="password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="请再次输入密码"
                className="input"
              />
            </div>

            <div className="mb-4">
              <label className="block text-xs font-medium mb-2" style={{ color: 'var(--color-text-secondary)' }}>邮箱 <span style={{ color: 'var(--color-text-muted)' }}>(选填)</span></label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="your@email.com"
                className="input"
              />
            </div>

            <div className="grid grid-cols-2 gap-3 mb-4">
              <div>
                <label className="block text-xs font-medium mb-2" style={{ color: 'var(--color-text-secondary)' }}>专业 <span style={{ color: 'var(--color-text-muted)' }}>(选填)</span></label>
                <input
                  type="text"
                  value={major}
                  onChange={(e) => setMajor(e.target.value)}
                  placeholder="如：计算机"
                  className="input"
                />
              </div>
              <div>
                <label className="block text-xs font-medium mb-2" style={{ color: 'var(--color-text-secondary)' }}>年级 <span style={{ color: 'var(--color-text-muted)' }}>(选填)</span></label>
                <input
                  type="text"
                  value={grade}
                  onChange={(e) => setGrade(e.target.value)}
                  placeholder="如：大三"
                  className="input"
                />
              </div>
            </div>

            {/* P0-4：先验信息结构化入口 */}
            <div className="mb-4">
              <label className="flex items-center gap-1.5 text-xs font-medium mb-2" style={{ color: 'var(--color-text-secondary)' }}>
                <GraduationCap size={14} /> 学历背景 <span style={{ color: 'var(--color-text-muted)' }}>(必填，写入画像)</span>
              </label>
              <div className="grid grid-cols-3 gap-2">
                {['专科', '本科', '研究生'].map((lvl) => (
                  <button
                    key={lvl}
                    type="button"
                    onClick={() => setEducationLevel(lvl)}
                    className="py-2 rounded-lg text-sm transition-colors"
                    style={{
                      background: educationLevel === lvl ? 'var(--color-tint-lavender)' : 'var(--color-bg-secondary)',
                      border: `1px solid ${educationLevel === lvl ? 'var(--color-primary)' : 'var(--color-border)'}`,
                      color: 'var(--color-text)',
                    }}
                  >
                    {lvl}
                  </button>
                ))}
              </div>
            </div>

            <div className="mb-6 flex items-start gap-2 p-3 rounded-lg" style={{ background: 'var(--color-tint-mint)' }}>
              <input
                type="checkbox"
                id="entrance-test"
                checked={doEntranceTest}
                onChange={(e) => setDoEntranceTest(e.target.checked)}
                className="mt-0.5"
              />
              <label htmlFor="entrance-test" className="text-xs cursor-pointer" style={{ color: 'var(--color-text-secondary)' }}>
                <span className="font-medium" style={{ color: 'var(--color-text)' }}>注册后做 6 题入学摸底测评</span>
                <br />
                <span style={{ color: 'var(--color-text-muted)' }}>帮你生成差异化画像，让 AI 推荐更准</span>
              </label>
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
                  注册
                  <ArrowRight size={18} />
                </>
              )}
            </button>
          </form>

          <p className="mt-5 text-center text-sm" style={{ color: 'var(--color-text-muted)' }}>
            已有账号？{' '}
            <Link to="/login" style={{ color: 'var(--color-primary)' }}>去登录</Link>
          </p>
        </div>
      </div>
    </div>
  )
}
