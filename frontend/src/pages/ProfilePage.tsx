import { useState, useEffect, useLayoutEffect, useRef } from 'react'
import { Radar, RadarChart, PolarGrid, PolarAngleAxis, PolarRadiusAxis, ResponsiveContainer, Tooltip } from 'recharts'
import { User, Settings, Bell, Shield, BookOpen, HelpCircle, Zap, LogOut, Loader2, Clock, Calendar, GraduationCap, History, Eye, ChevronRight, Lock, Save, X, ClipboardCheck, Trophy, Brain, Camera } from 'lucide-react'
import { useStore } from '../store/useStore'
import { learningAPI, authAPI, profileAPI } from '../services/api'
import { useNavigate, Link } from 'react-router-dom'
import { getTotalLearningTime, formatLearningTime, getLearnedCoursesCount, getLearningDays, getLearningHistory, mapApiLearningHistory, replaceLearningHistoryCache, type LearningRecord, type ActivitySummary } from '../utils/learningTime'
import { getExamHistory, mapApiExamRecord, replaceExamHistoryCache, type ExamRecord } from '../utils/examHistory'
import { formatRelativeTime } from '../utils/time'
import { gsap } from 'gsap'

async function cropToSquare(file: File, size: number): Promise<File> {
  const bitmap = await createImageBitmap(file)
  const side = Math.min(bitmap.width, bitmap.height)
  const sx = (bitmap.width - side) / 2
  const sy = (bitmap.height - side) / 2
  const canvas = document.createElement('canvas')
  canvas.width = size
  canvas.height = size
  const ctx = canvas.getContext('2d')!
  ctx.imageSmoothingQuality = 'high'
  ctx.drawImage(bitmap, sx, sy, side, side, 0, 0, size, size)
  bitmap.close()

  const mime = file.type === 'image/png' ? 'image/png' : 'image/jpeg'
  const blob: Blob = await new Promise((resolve, reject) =>
    canvas.toBlob(b => (b ? resolve(b) : reject(new Error('toBlob failed'))), mime, mime === 'image/jpeg' ? 0.92 : undefined)
  )
  const ext = mime === 'image/png' ? 'png' : 'jpg'
  return new File([blob], `avatar.${ext}`, { type: mime })
}

const profileDimensionLabels: Record<string, string> = {
  knowledge_level: '知识水平',
  cognitive_style: '认知风格',
  learning_preference: '学习偏好',
  error_patterns: '错误模式',
  learning_pace: '学习节奏',
  interest_areas: '兴趣领域',
  strength_weakness: '优劣势',
  motivation_type: '动机类型',
}

const tabs = [
  { id: 'profile', label: '学习画像', icon: User },
  { id: 'history', label: '学习记录', icon: History },
  { id: 'settings', label: '设置', icon: Settings },
  { id: 'help', label: '帮助', icon: HelpCircle },
]

export default function ProfilePage() {
  const [activeTab, setActiveTab] = useState<'profile' | 'history' | 'settings' | 'help'>('profile')
  const [loading, setLoading] = useState(true)
  const [report, setReport] = useState<{ total_resources?: number; total_records?: number } | null>(null)
  const { username, userId, logout, darkMode, toggleDarkMode, avatarByUser, setAvatarUrl } = useStore()
  const navigate = useNavigate()
  const avatarUrl = userId ? avatarByUser[userId] : undefined
  const avatarInputRef = useRef<HTMLInputElement>(null)
  const [avatarUploading, setAvatarUploading] = useState(false)
  const [avatarError, setAvatarError] = useState('')

  // 学习统计
  const [totalTime, setTotalTime] = useState(0)
  const [coursesCount, setCoursesCount] = useState(0)
  const [learningDays, setLearningDays] = useState(0)
  const [history, setHistory] = useState<LearningRecord[]>([])
  const [examHistory, setExamHistory] = useState<ExamRecord[]>([])

  // 画像维度
  const [profileDimensions, setProfileDimensions] = useState<Array<{ dimension_type: string; value: string; confidence: number; evidence?: string }>>([])
  const [calibrateOpen, setCalibrateOpen] = useState(false)
  const [calibrateSaving, setCalibrateSaving] = useState(false)
  const [calibrateMsg, setCalibrateMsg] = useState('')
  const [calibrateForm, setCalibrateForm] = useState({
    knowledge_level: '',
    learning_preference: '',
    learning_pace: '',
    interest_areas: '',
  })

  const openCalibrateModal = () => {
    const pick = (k: string) => profileDimensions.find((d) => d.dimension_type === k)?.value || ''
    setCalibrateForm({
      knowledge_level: pick('knowledge_level'),
      learning_preference: pick('learning_preference'),
      learning_pace: pick('learning_pace'),
      interest_areas: pick('interest_areas'),
    })
    setCalibrateMsg('')
    setCalibrateOpen(true)
  }

  const handleSaveCalibrate = async () => {
    setCalibrateSaving(true)
    setCalibrateMsg('')
    try {
      const res = await profileAPI.calibrate(calibrateForm)
      if (res.data?.dimensions) setProfileDimensions(res.data.dimensions)
      setCalibrateOpen(false)
    } catch (e: any) {
      setCalibrateMsg(e?.response?.data?.detail || '保存失败，请至少填写一项')
    } finally {
      setCalibrateSaving(false)
    }
  }

  const evidenceLabel = (ev?: string) => {
    if (!ev) return '系统推断'
    if (ev.includes('手动校准')) return '用户手动校准'
    if (ev.includes('entrance-test') || ev.includes('入学')) return '来自入学摸底'
    if (ev.includes('exam') || ev.includes('考试')) return '考试回流'
    if (ev.includes('对话') || ev.includes('chat')) return '对话抽取'
    return ev
  }

  // 设置状态（localStorage 持久化）
  const [notifications, setNotifications] = useState(() => localStorage.getItem('notif_push') !== 'false')
  const [emailNotif, setEmailNotif] = useState(() => localStorage.getItem('notif_email') === 'true')

  // 修改密码状态
  const [showPasswordForm, setShowPasswordForm] = useState(false)
  const [oldPassword, setOldPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [passwordMsg, setPasswordMsg] = useState('')
  const [passwordLoading, setPasswordLoading] = useState(false)

  // 数据导出与自助注销（Round 6 P1-3）
  const [exporting, setExporting] = useState(false)
  const [deactivateOpen, setDeactivateOpen] = useState(false)
  const [deactivatePwd, setDeactivatePwd] = useState('')
  const [deactivateErr, setDeactivateErr] = useState('')
  const [deactivating, setDeactivating] = useState(false)

  const handleExportMyData = async () => {
    setExporting(true)
    try {
      const res = await profileAPI.exportMyData()
      const blob = new Blob([res.data], { type: 'application/json;charset=utf-8' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `zhixue_data_${username || 'user'}.json`
      a.click()
      URL.revokeObjectURL(url)
    } finally {
      setExporting(false)
    }
  }

  const handleDeactivateMe = async () => {
    if (!deactivatePwd) { setDeactivateErr('请输入当前密码确认'); return }
    setDeactivating(true)
    setDeactivateErr('')
    try {
      await authAPI.deactivateMe(deactivatePwd)
      setDeactivateOpen(false)
      logout()
      navigate('/login', { replace: true })
    } catch (e: any) {
      setDeactivateErr(e?.response?.data?.detail || '注销失败，请检查密码')
    } finally {
      setDeactivating(false)
    }
  }

  useEffect(() => {
    if (!userId) { setLoading(false); return }
    const loadData = async () => {
      try {
        const [reportRes, examRes, summaryRes, dimsRes] = await Promise.all([
          learningAPI.getReport(userId).catch(() => null),
          learningAPI.getExamRecords().catch(() => null),
          learningAPI.getActivitySummary().catch(() => null),
          profileAPI.getDimensions(userId).catch(() => null),
        ])
        if (reportRes) setReport(reportRes.data?.report)
        if (dimsRes) setProfileDimensions(dimsRes.data?.dimensions || [])

        // 数据库单源优先，仅接口异常时回退 localStorage 快照
        if (examRes?.data?.records) {
          const mappedExams = (examRes.data.records as any[]).map(mapApiExamRecord)
          setExamHistory(mappedExams)
          replaceExamHistoryCache(userId, mappedExams)
        } else {
          setExamHistory(getExamHistory(userId))
        }

        if (summaryRes?.data) {
          const sum = summaryRes.data as ActivitySummary
          setTotalTime(Number(sum.total_time || 0))
          setCoursesCount(Number(sum.courses_count || 0))
          setLearningDays(Number(sum.learning_days || 0))
          const mappedHistory = mapApiLearningHistory(sum.recent_history)
          setHistory(mappedHistory)
          replaceLearningHistoryCache(userId, mappedHistory)
        } else {
          setTotalTime(getTotalLearningTime(userId))
          setCoursesCount(getLearnedCoursesCount(userId))
          setLearningDays(getLearningDays(userId))
          setHistory(getLearningHistory(userId))
        }
      } catch (e) {
        console.warn('加载个人中心数据失败:', e)
        setTotalTime(getTotalLearningTime(userId))
        setCoursesCount(getLearnedCoursesCount(userId))
        setLearningDays(getLearningDays(userId))
        setHistory(getLearningHistory(userId))
        setExamHistory(getExamHistory(userId))
      } finally {
        setLoading(false)
      }
    }
    loadData()
  }, [userId])

  const handleLogout = () => {
    logout()
    navigate('/login', { replace: true })
  }

  const handleAvatarChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file || !userId) return
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
      setAvatarError('仅支持 JPG / PNG / WebP 格式')
      return
    }
    if (file.size > 2 * 1024 * 1024) {
      setAvatarError('图片不能超过 2MB')
      return
    }
    setAvatarError('')
    setAvatarUploading(true)
    try {
      const processed = await cropToSquare(file, 256)
      const { data } = await profileAPI.uploadAvatar(processed)
      setAvatarUrl(userId, data.avatar_url)
    } catch (err: unknown) {
      const e = err as { response?: { data?: { detail?: string } } }
      setAvatarError(e.response?.data?.detail || '上传失败，请重试')
    } finally {
      setAvatarUploading(false)
    }
  }

  const handleAvatarRemove = async () => {
    if (!userId) return
    setAvatarError('')
    try {
      await profileAPI.removeAvatar()
      setAvatarUrl(userId, null)
    } catch (err: unknown) {
      const e = err as { response?: { data?: { detail?: string } } }
      setAvatarError(e.response?.data?.detail || '移除失败，请重试')
    }
  }

  const handleChangePassword = async () => {
    setPasswordMsg('')
    if (!oldPassword || !newPassword) {
      setPasswordMsg('请填写完整信息')
      return
    }
    if (newPassword !== confirmPassword) {
      setPasswordMsg('两次输入的新密码不一致')
      return
    }
    if (newPassword.length < 8) {
      setPasswordMsg('新密码至少 8 位')
      return
    }
    setPasswordLoading(true)
    try {
      await authAPI.changePassword(oldPassword, newPassword)
      setPasswordMsg('密码修改成功')
      setOldPassword('')
      setNewPassword('')
      setConfirmPassword('')
    } catch (e: unknown) {
      const err = e as { response?: { data?: { detail?: string } } }
      setPasswordMsg(err.response?.data?.detail || '修改失败，请重试')
    } finally {
      setPasswordLoading(false)
    }
  }

  const statCards = [
    { icon: Clock, label: '总学习时长', value: formatLearningTime(totalTime), color: 'var(--color-chart-1)', tint: 'var(--color-tint-lavender)', numericValue: null as number | null, numericUnit: '' },
    { icon: GraduationCap, label: '已学课程', value: `${coursesCount} 节`, color: 'var(--color-chart-5)', tint: 'var(--color-tint-peach)', numericValue: null, numericUnit: '' },
    { icon: Calendar, label: '学习天数', value: `${learningDays} 天`, color: 'var(--color-chart-2)', tint: 'var(--color-tint-sky)', numericValue: learningDays, numericUnit: ' 天' },
    { icon: BookOpen, label: '学习资源', value: String(report?.total_resources || 0), color: 'var(--color-success)', tint: 'var(--color-tint-mint)', numericValue: report?.total_resources || 0, numericUnit: '' },
  ]

  const userInfoStatsRef = useRef<HTMLDivElement>(null)

  // 2 张纯数字 stat 卡 count-up（学习天数/学习资源）— §4.6 复用 §4.3 手法
  // 不依赖 ScrollTrigger：同 Dashboard 的根因——首屏内容 scrollTrigger.onEnter
  // 同步触发 + React 调和覆盖 textContent，导致数字"直接弹出"。改用
  // useLayoutEffect 在 loading=false 后立即启动 tween。
  // target === 0 时跳过 tween（0→0 跑 1.2s 用户看不出动）。
  useLayoutEffect(() => {
    if (loading) return
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    if (!userInfoStatsRef.current) return
    const counters = userInfoStatsRef.current.querySelectorAll('.count-num')
    if (counters.length === 0) return
    counters.forEach((el) => {
      const target = Number((el as HTMLElement).dataset.target) || 0
      el.textContent = '0'
      if (target === 0) return
      const obj = { val: 0 }
      gsap.to(obj, {
        val: target,
        duration: 1.2,
        ease: 'expo.out',
        snap: { val: 1 },
        onUpdate: () => { el.textContent = String(Math.round(obj.val)) },
      })
    })
  }, [loading])

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <Loader2 size={24} className="animate-spin" style={{ color: 'var(--color-primary)' }} />
      </div>
    )
  }

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
      {/* User info card */}
      <div className="card mb-8 p-6">
        <div className="flex items-center gap-6">
          <div className="relative group shrink-0">
            <button
              type="button"
              onClick={() => avatarInputRef.current?.click()}
              disabled={avatarUploading}
              aria-label={avatarUrl ? '更换头像' : '上传头像'}
              className="w-20 h-20 rounded-2xl overflow-hidden flex items-center justify-center transition-opacity hover:opacity-90 disabled:opacity-60"
              style={{ background: 'var(--color-tint-lavender)' }}
            >
              {avatarUrl ? (
                <img src={avatarUrl} alt="头像" className="w-full h-full object-cover" />
              ) : (
                <User size={36} style={{ color: 'var(--color-primary)' }} />
              )}
              {avatarUploading && (
                <span className="absolute inset-0 flex items-center justify-center" style={{ background: 'rgba(0,0,0,0.4)' }}>
                  <Loader2 size={20} className="animate-spin" style={{ color: '#fff' }} />
                </span>
              )}
              {!avatarUploading && (
                <span
                  className="absolute inset-0 flex items-center justify-center opacity-0 group-hover:opacity-100 transition-opacity"
                  style={{ background: 'rgba(0,0,0,0.4)' }}
                >
                  <Camera size={22} style={{ color: '#fff' }} />
                </span>
              )}
            </button>
            <input
              ref={avatarInputRef}
              type="file"
              accept="image/jpeg,image/png,image/webp"
              className="hidden"
              onChange={handleAvatarChange}
            />
          </div>
          <div className="flex-1 min-w-0">
            <h1 className="text-2xl font-semibold" style={{ color: 'var(--color-text)' }}>{username || '同学'}</h1>
            <p className="text-sm mt-1" style={{ color: 'var(--color-text-secondary)' }}>
              智学星球 · AI 学习助手
            </p>
            {avatarError ? (
              <p className="text-xs mt-1" style={{ color: 'var(--color-danger)' }}>{avatarError}</p>
            ) : avatarUrl ? (
              <button
                onClick={handleAvatarRemove}
                className="text-xs mt-1 underline-offset-2 hover:underline"
                style={{ color: 'var(--color-text-muted)' }}
              >
                移除头像
              </button>
            ) : (
              <button
                onClick={() => avatarInputRef.current?.click()}
                className="text-xs mt-1 underline-offset-2 hover:underline"
                style={{ color: 'var(--color-text-muted)' }}
              >
                点击上传头像
              </button>
            )}
          </div>
          <button
            onClick={handleLogout}
            className="btn-ghost text-sm shrink-0"
            style={{ color: 'var(--color-text-muted)' }}
          >
            <LogOut size={16} />
            退出
          </button>
        </div>

        {/* Stats row */}
        <div ref={userInfoStatsRef} className="grid grid-cols-2 sm:grid-cols-4 gap-3 mt-6">
          {statCards.map((stat, i) => {
            const Icon = stat.icon
            return (
              <div
                key={i}
                className="flex items-center gap-3 p-3 rounded-xl"
                style={{ background: stat.tint }}
              >
                <div className="w-10 h-10 rounded-lg flex items-center justify-center shrink-0" style={{ background: `${stat.color}20` }}>
                  <Icon size={18} style={{ color: stat.color }} />
                </div>
                <div>
                  <p className="text-xs" style={{ color: 'var(--color-text-secondary)' }}>{stat.label}</p>
                  {stat.numericValue !== null ? (
                    <p className="text-lg font-bold" style={{ color: 'var(--color-text)' }}>
                      <span className="count-num" data-target={stat.numericValue}>0</span>
                      <span>{stat.numericUnit}</span>
                    </p>
                  ) : (
                    <p className="text-lg font-bold" style={{ color: 'var(--color-text)' }}>{stat.value}</p>
                  )}
                </div>
              </div>
            )
          })}
        </div>
      </div>

      {/* Tabs */}
      <div className="flex gap-2 mb-6 overflow-x-auto">
        {tabs.map((tab) => {
          const Icon = tab.icon
          const isActive = activeTab === tab.id
          return (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id as typeof activeTab)}
              className="flex items-center gap-2 px-4 py-2 rounded-full text-sm font-medium transition-all duration-200 whitespace-nowrap"
              style={{
                background: isActive ? 'var(--color-text)' : 'transparent',
                color: isActive ? 'var(--color-bg)' : 'var(--color-text-secondary)',
                border: isActive ? '1px solid var(--color-text)' : '1px solid var(--color-border)',
              }}
            >
              <Icon size={16} />
              <span>{tab.label}</span>
            </button>
          )
        })}
      </div>

      {/* Content */}
      {activeTab === 'profile' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* 考试雷达图 */}
          <div className="card p-6">
            <h3 className="text-lg font-semibold mb-4 flex items-center gap-2" style={{ color: 'var(--color-text)' }}>
              <Trophy size={18} style={{ color: 'var(--color-primary)' }} />
              能力画像
            </h3>
            {examHistory.length > 0 ? (() => {
              const latest = examHistory[0]
              const radarData = Object.entries(latest.dimensionScores).map(([dim, { correct, total }]) => ({
                dimension: dim,
                score: total > 0 ? Math.round((correct / total) * 100) : 0,
                fullMark: 100,
              }))
              return (
                <>
                  <div className="h-64 mb-4">
                    <ResponsiveContainer width="100%" height="100%">
                      <RadarChart cx="50%" cy="50%" outerRadius="75%" data={radarData}>
                        <PolarGrid stroke="var(--color-border-light)" />
                        <PolarAngleAxis dataKey="dimension" tick={{ fill: 'var(--color-text-secondary)', fontSize: 11 }} />
                        <PolarRadiusAxis angle={30} domain={[0, 100]} tick={false} />
                        <Radar name="得分" dataKey="score" stroke="var(--color-primary)" fill="var(--color-primary)" fillOpacity={0.15} />
                      </RadarChart>
                    </ResponsiveContainer>
                  </div>
                  <div className="space-y-2">
                    {radarData.map(item => (
                      <div key={item.dimension} className="flex items-center gap-3">
                        <span className="text-xs w-20 shrink-0" style={{ color: 'var(--color-text-secondary)' }}>{item.dimension}</span>
                        <div className="flex-1 h-1.5 rounded-full" style={{ background: 'var(--color-border)' }}>
                          <div className="h-full rounded-full transition-all duration-500" style={{ width: `${item.score}%`, background: item.score >= 60 ? 'var(--color-success)' : 'var(--color-danger)' }} />
                        </div>
                        <span className="text-xs font-medium w-8 text-right" style={{ color: 'var(--color-text)' }}>{item.score}%</span>
                      </div>
                    ))}
                  </div>
                </>
              )
            })() : (
              <div className="text-center py-12">
                <ClipboardCheck size={40} className="mx-auto mb-3 opacity-20" style={{ color: 'var(--color-text-muted)' }} />
                <p className="text-sm" style={{ color: 'var(--color-text-secondary)' }}>暂无考试记录</p>
                <p className="text-xs mt-1" style={{ color: 'var(--color-text-muted)' }}>去考试中心参加考试后会生成能力画像</p>
              </div>
            )}
          </div>

          {/* 学习画像雷达图 */}
          <div className="card p-6">
            <div className="flex items-center justify-between gap-2 mb-4">
              <h3 className="text-lg font-semibold flex items-center gap-2" style={{ color: 'var(--color-text)' }}>
                <Brain size={18} style={{ color: 'var(--color-chart-1)' }} />
                学习画像
              </h3>
              <button
                type="button"
                onClick={openCalibrateModal}
                className="text-xs px-3 py-1.5 rounded-lg font-medium border transition-colors"
                style={{ borderColor: 'var(--color-primary)', color: 'var(--color-primary)', background: 'var(--color-tint-lavender)' }}
              >
                手动校准画像
              </button>
            </div>
            {profileDimensions.length > 0 ? (() => {
              const radarData = Object.entries(profileDimensionLabels).map(([key, label]) => {
                const dim = profileDimensions.find(d => d.dimension_type === key)
                return {
                  key,
                  dimension: label,
                  score: dim ? Math.round(dim.confidence * 100) : 0,
                  value: dim?.value || '未评估',
                  evidence: evidenceLabel(dim?.evidence),
                  fullMark: 100,
                }
              })
              return (
                <>
                  <div className="h-64 mb-4">
                    <ResponsiveContainer width="100%" height="100%">
                      <RadarChart cx="50%" cy="50%" outerRadius="75%" data={radarData}>
                        <PolarGrid stroke="var(--color-border-light)" />
                        <PolarAngleAxis dataKey="dimension" tick={{ fill: 'var(--color-text-secondary)', fontSize: 11 }} />
                        <PolarRadiusAxis angle={30} domain={[0, 100]} tick={false} />
                        <Radar name="置信度" dataKey="score" stroke="var(--color-chart-1)" fill="var(--color-chart-1)" fillOpacity={0.15} />
                        <Tooltip
                          content={({ payload }) => {
                            if (!payload?.length) return null
                            const d = payload[0].payload
                            return (
                              <div className="rounded-lg px-3 py-2 text-xs shadow-lg" style={{ background: 'var(--color-bg)', border: '1px solid var(--color-border-light)' }}>
                                <p className="font-medium mb-1" style={{ color: 'var(--color-text)' }}>{d.dimension}</p>
                                <p style={{ color: 'var(--color-text-secondary)' }}>{d.value}</p>
                                <p style={{ color: 'var(--color-primary)' }}>置信度: {d.score}%</p>
                              </div>
                            )
                          }}
                        />
                      </RadarChart>
                    </ResponsiveContainer>
                  </div>
                  <div className="space-y-2.5">
                    {radarData.map(item => (
                      <div key={item.dimension} className="space-y-1">
                        <div className="flex items-center gap-3">
                          <span className="text-xs w-16 shrink-0" style={{ color: 'var(--color-text-secondary)' }}>{item.dimension}</span>
                          <div className="flex-1 h-1.5 rounded-full" style={{ background: 'var(--color-border)' }}>
                            <div className="h-full rounded-full transition-all duration-500" style={{ width: `${item.score}%`, background: 'var(--color-primary)' }} />
                          </div>
                          <span className="text-xs font-medium w-10 text-right" style={{ color: 'var(--color-text-muted)' }}>{item.score}%</span>
                        </div>
                        <div className="flex items-center justify-between pl-[76px] text-[11px] gap-2">
                          <span className="truncate" style={{ color: 'var(--color-text)' }} title={item.value}>{item.value}</span>
                          <span className="px-1.5 py-0.5 rounded-full shrink-0" style={{ background: item.evidence === '用户手动校准' ? 'var(--color-tint-mint)' : 'var(--color-bg-secondary)', color: item.evidence === '用户手动校准' ? 'var(--color-success)' : 'var(--color-text-muted)' }}>
                            {item.evidence}
                          </span>
                        </div>
                      </div>
                    ))}
                  </div>
                </>
              )
            })() : (
              <div className="text-center py-12">
                <Brain size={40} className="mx-auto mb-3 opacity-20" style={{ color: 'var(--color-text-muted)' }} />
                <p className="text-sm" style={{ color: 'var(--color-text-secondary)' }}>暂无学习画像数据</p>
                <p className="text-xs mt-1" style={{ color: 'var(--color-text-muted)' }}>在对话学习中与AI交流后会自动生成学习画像</p>
              </div>
            )}
          </div>

          {/* 学习统计 */}
          <div className="card p-6">
            <h3 className="text-lg font-semibold mb-4 flex items-center gap-2" style={{ color: 'var(--color-text)' }}>
              <Zap size={18} style={{ color: 'var(--color-primary)' }} />
              学习统计
            </h3>
            <div className="space-y-3">
              {[
                { label: '总学习时长', value: formatLearningTime(totalTime) },
                { label: '已学课程数', value: `${coursesCount} 节` },
                { label: '学习天数', value: `${learningDays} 天` },
                { label: '考试次数', value: `${examHistory.length} 次` },
                { label: '对话记录数', value: String(report?.total_records || 0) },
                { label: '生成资源数', value: String(report?.total_resources || 0) },
              ].map((stat, i) => (
                <div
                  key={i}
                  className="flex justify-between items-center p-3 rounded-lg"
                  style={{ background: 'var(--color-bg)', border: '1px solid var(--color-border-light)' }}
                >
                  <span className="text-sm" style={{ color: 'var(--color-text-secondary)' }}>{stat.label}</span>
                  <span className="font-semibold text-sm" style={{ color: 'var(--color-text)' }}>{stat.value}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {activeTab === 'history' && (
        <div className="space-y-6">
          {/* 考试记录 */}
          <div className="card p-6">
            <h3 className="text-lg font-semibold mb-4 flex items-center gap-2" style={{ color: 'var(--color-text)' }}>
              <ClipboardCheck size={18} style={{ color: 'var(--color-primary)' }} />
              考试记录
            </h3>
            {examHistory.length > 0 ? (
              <div className="space-y-2">
                {examHistory.map((record) => (
                  <div
                    key={record.id}
                    className="flex items-center justify-between p-3 rounded-lg"
                    style={{ background: 'var(--color-bg)', border: '1px solid var(--color-border-light)' }}
                  >
                    <div className="flex items-center gap-3 min-w-0">
                      <div className="w-8 h-8 rounded-lg flex items-center justify-center shrink-0" style={{
                        background: record.compositeScore >= 60 ? 'var(--color-tint-mint)' : 'var(--color-tint-rose)',
                      }}>
                        <Trophy size={14} style={{ color: record.compositeScore >= 60 ? 'var(--color-success)' : 'var(--color-danger)' }} />
                      </div>
                      <div className="min-w-0">
                        <p className="text-sm font-medium" style={{ color: 'var(--color-text)' }}>
                          {record.difficulty === 'easy' ? '简单' : record.difficulty === 'medium' ? '中等' : '困难'}难度 · {record.courses.length} 门课程
                        </p>
                        <p className="text-xs" style={{ color: 'var(--color-text-muted)' }}>
                          考试 {record.examScore} 分 · 坐姿 {record.postureScore} 分 · 综合 {record.compositeScore} 分
                        </p>
                      </div>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <span className="text-lg font-bold" style={{ color: record.compositeScore >= 60 ? 'var(--color-success)' : 'var(--color-danger)' }}>
                        {record.compositeScore}
                      </span>
                      <span className="text-xs" style={{ color: 'var(--color-text-muted)' }}>{formatRelativeTime(record.timestamp)}</span>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="text-center py-8">
                <ClipboardCheck size={32} className="mx-auto mb-2 opacity-20" style={{ color: 'var(--color-text-muted)' }} />
                <p className="text-sm" style={{ color: 'var(--color-text-secondary)' }}>暂无考试记录</p>
              </div>
            )}
          </div>

          {/* 学习记录 */}
          <div className="card p-6">
            <h3 className="text-lg font-semibold mb-4 flex items-center gap-2" style={{ color: 'var(--color-text)' }}>
              <History size={18} style={{ color: 'var(--color-primary)' }} />
              学习记录
            </h3>
            {history.length > 0 ? (
              <div className="space-y-2">
                {history.map((record, i) => (
                  <Link
                    key={i}
                    to={`/learning/${record.courseId}/${record.lessonId}`}
                    className="flex items-center justify-between p-3 rounded-lg transition-colors hover:bg-[var(--color-tint-lavender)] group"
                    style={{ background: 'var(--color-bg)', border: '1px solid var(--color-border-light)' }}
                  >
                    <div className="flex items-center gap-3 min-w-0">
                      <div className="w-8 h-8 rounded-lg flex items-center justify-center shrink-0" style={{ background: 'var(--color-tint-lavender)' }}>
                        <Eye size={14} style={{ color: 'var(--color-primary)' }} />
                      </div>
                      <div className="min-w-0">
                        <p className="text-sm font-medium truncate" style={{ color: 'var(--color-text)' }}>{record.title}</p>
                        <p className="text-xs" style={{ color: 'var(--color-text-muted)' }}>{record.courseName}</p>
                      </div>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <span className="text-xs" style={{ color: 'var(--color-text-muted)' }}>{formatRelativeTime(record.timestamp)}</span>
                      <ChevronRight size={14} className="opacity-0 group-hover:opacity-100 transition-opacity" style={{ color: 'var(--color-text-muted)' }} />
                    </div>
                  </Link>
                ))}
              </div>
            ) : (
              <div className="text-center py-8">
                <History size={32} className="mx-auto mb-2 opacity-20" style={{ color: 'var(--color-text-muted)' }} />
                <p className="text-sm" style={{ color: 'var(--color-text-secondary)' }}>暂无学习记录</p>
              </div>
            )}
          </div>
        </div>
      )}

      {activeTab === 'settings' && (
        <div className="space-y-6">
          {/* 通知设置 */}
          <div className="card p-6">
            <h3 className="text-lg font-semibold mb-4 flex items-center gap-2" style={{ color: 'var(--color-text)' }}>
              <Bell size={18} style={{ color: 'var(--color-primary)' }} />
              通知设置
            </h3>
            <div className="space-y-3">
              <div className="flex items-center justify-between p-3 rounded-lg" style={{ background: 'var(--color-bg)', border: '1px solid var(--color-border-light)' }}>
                <div>
                  <p className="text-sm font-medium" style={{ color: 'var(--color-text)' }}>推送通知</p>
                  <p className="text-xs" style={{ color: 'var(--color-text-muted)' }}>接收学习提醒和系统通知</p>
                </div>
                <button
                  onClick={() => { const next = !notifications; setNotifications(next); localStorage.setItem('notif_push', String(next)) }}
                  className="relative w-11 h-6 rounded-full transition-colors duration-200"
                  style={{ background: notifications ? 'var(--color-primary)' : 'var(--color-border)' }}
                >
                  <span
                    className="absolute top-0.5 left-0.5 w-5 h-5 rounded-full bg-white shadow transition-transform duration-200"
                    style={{ transform: notifications ? 'translateX(20px)' : 'translateX(0)' }}
                  />
                </button>
              </div>
              <div className="flex items-center justify-between p-3 rounded-lg" style={{ background: 'var(--color-bg)', border: '1px solid var(--color-border-light)' }}>
                <div>
                  <p className="text-sm font-medium" style={{ color: 'var(--color-text)' }}>邮件通知</p>
                  <p className="text-xs" style={{ color: 'var(--color-text-muted)' }}>接收学习报告和课程更新邮件</p>
                </div>
                <button
                  onClick={() => { const next = !emailNotif; setEmailNotif(next); localStorage.setItem('notif_email', String(next)) }}
                  className="relative w-11 h-6 rounded-full transition-colors duration-200"
                  style={{ background: emailNotif ? 'var(--color-primary)' : 'var(--color-border)' }}
                >
                  <span
                    className="absolute top-0.5 left-0.5 w-5 h-5 rounded-full bg-white shadow transition-transform duration-200"
                    style={{ transform: emailNotif ? 'translateX(20px)' : 'translateX(0)' }}
                  />
                </button>
              </div>
            </div>
          </div>

          {/* 外观设置 */}
          <div className="card p-6">
            <h3 className="text-lg font-semibold mb-4 flex items-center gap-2" style={{ color: 'var(--color-text)' }}>
              <Shield size={18} style={{ color: 'var(--color-primary)' }} />
              外观设置
            </h3>
            <div className="flex items-center justify-between p-3 rounded-lg" style={{ background: 'var(--color-bg)', border: '1px solid var(--color-border-light)' }}>
              <div>
                <p className="text-sm font-medium" style={{ color: 'var(--color-text)' }}>深色模式</p>
                <p className="text-xs" style={{ color: 'var(--color-text-muted)' }}>切换深色/浅色主题</p>
              </div>
              <button
                onClick={toggleDarkMode}
                className="relative w-11 h-6 rounded-full transition-colors duration-200"
                style={{ background: darkMode ? 'var(--color-primary)' : 'var(--color-border)' }}
              >
                <span
                  className="absolute top-0.5 left-0.5 w-5 h-5 rounded-full bg-white shadow transition-transform duration-200"
                  style={{ transform: darkMode ? 'translateX(20px)' : 'translateX(0)' }}
                />
              </button>
            </div>
          </div>

          {/* 账号安全 */}
          <div className="card p-6">
            <h3 className="text-lg font-semibold mb-4 flex items-center gap-2" style={{ color: 'var(--color-text)' }}>
              <Lock size={18} style={{ color: 'var(--color-primary)' }} />
              账号安全
            </h3>
            <div className="space-y-3">
              <div className="flex items-center justify-between p-3 rounded-lg" style={{ background: 'var(--color-bg)', border: '1px solid var(--color-border-light)' }}>
                <div className="flex items-center gap-3">
                  <Lock size={16} style={{ color: 'var(--color-text-muted)' }} />
                  <div>
                    <p className="text-sm font-medium" style={{ color: 'var(--color-text)' }}>修改密码</p>
                    <p className="text-xs" style={{ color: 'var(--color-text-muted)' }}>定期修改密码以保护账号安全</p>
                  </div>
                </div>
                <button
                  onClick={() => setShowPasswordForm(!showPasswordForm)}
                  className="text-sm font-medium transition-colors"
                  style={{ color: 'var(--color-primary)' }}
                >
                  {showPasswordForm ? '收起' : '修改'}
                </button>
              </div>

              {showPasswordForm && (
                <div className="p-4 rounded-lg space-y-3" style={{ background: 'var(--color-bg)', border: '1px solid var(--color-border-light)' }}>
                  <div>
                    <label className="text-xs font-medium mb-1 block" style={{ color: 'var(--color-text-secondary)' }}>当前密码</label>
                    <input
                      type="password"
                      value={oldPassword}
                      onChange={e => setOldPassword(e.target.value)}
                      className="input-primary"
                      style={{ fontSize: '14px' }}
                      placeholder="请输入当前密码"
                    />
                  </div>
                  <div>
                    <label className="text-xs font-medium mb-1 block" style={{ color: 'var(--color-text-secondary)' }}>新密码</label>
                    <input
                      type="password"
                      value={newPassword}
                      onChange={e => setNewPassword(e.target.value)}
                      className="input-primary"
                      style={{ fontSize: '14px' }}
                      placeholder="请输入新密码（至少 8 位）"
                    />
                  </div>
                  <div>
                    <label className="text-xs font-medium mb-1 block" style={{ color: 'var(--color-text-secondary)' }}>确认新密码</label>
                    <input
                      type="password"
                      value={confirmPassword}
                      onChange={e => setConfirmPassword(e.target.value)}
                      className="input-primary"
                      style={{ fontSize: '14px' }}
                      placeholder="请再次输入新密码"
                    />
                  </div>
                  {passwordMsg && (
                    <p className="text-xs" style={{ color: passwordMsg.includes('成功') ? 'var(--color-success-text)' : 'var(--color-danger-text)' }}>
                      {passwordMsg}
                    </p>
                  )}
                  <div className="flex gap-2 pt-1">
                    <button
                      onClick={handleChangePassword}
                      disabled={passwordLoading}
                      className="flex items-center gap-1.5 px-4 py-2 rounded-lg text-sm font-medium text-white transition-colors"
                      style={{ background: 'var(--color-primary)', opacity: passwordLoading ? 0.7 : 1 }}
                    >
                      {passwordLoading ? <Loader2 size={14} className="animate-spin" /> : <Save size={14} />}
                      确认修改
                    </button>
                    <button
                      onClick={() => { setShowPasswordForm(false); setPasswordMsg(''); setOldPassword(''); setNewPassword(''); setConfirmPassword('') }}
                      className="flex items-center gap-1.5 px-4 py-2 rounded-lg text-sm font-medium transition-colors"
                      style={{ color: 'var(--color-text-secondary)', border: '1px solid var(--color-border-light)' }}
                    >
                      <X size={14} />
                      取消
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* 数据权利与隐私合规（Round 6 P1-3） */}
          <div className="card p-6">
            <h3 className="text-lg font-semibold mb-4 flex items-center gap-2" style={{ color: 'var(--color-text)' }}>
              <Shield size={18} style={{ color: 'var(--color-danger)' }} />
              数据权利与账号注销
            </h3>
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-3 p-3 rounded-lg" style={{ background: 'var(--color-bg)', border: '1px solid var(--color-border-light)' }}>
                <div>
                  <p className="text-sm font-medium" style={{ color: 'var(--color-text)' }}>导出我的学情数据（JSON）</p>
                  <p className="text-xs" style={{ color: 'var(--color-text-muted)' }}>打包下载本人画像、学习路径、资源、考试与对话记录（不含密码凭证）</p>
                </div>
                <button
                  type="button"
                  disabled={exporting}
                  onClick={handleExportMyData}
                  className="text-xs px-4 py-2 rounded-lg font-medium border transition-colors"
                  style={{ borderColor: 'var(--color-primary)', color: 'var(--color-primary)', background: 'var(--color-tint-lavender)' }}
                >
                  {exporting ? '打包中...' : '导出 JSON'}
                </button>
              </div>
              <div className="flex flex-wrap items-center justify-between gap-3 p-3 rounded-lg" style={{ background: 'var(--color-bg)', border: '1px solid var(--color-danger)40' }}>
                <div>
                  <p className="text-sm font-medium" style={{ color: 'var(--color-danger)' }}>注销并彻底清除个人数据</p>
                  <p className="text-xs" style={{ color: 'var(--color-text-muted)' }}>级联删除画像、对话、路径、资源与考试记录（系统内置演示账号受保护不可注销）</p>
                </div>
                <button
                  type="button"
                  onClick={() => { setDeactivateOpen(true); setDeactivatePwd(''); setDeactivateErr('') }}
                  className="text-xs px-4 py-2 rounded-lg font-medium text-white"
                  style={{ background: 'var(--color-danger)' }}
                >
                  注销账号
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {activeTab === 'help' && (
        <div className="card p-6">
          <h3 className="text-lg font-semibold mb-6 flex items-center gap-2" style={{ color: 'var(--color-text)' }}>
            <HelpCircle size={18} style={{ color: 'var(--color-primary)' }} />
            帮助中心
          </h3>
          <div className="space-y-3">
            {[
              { q: '如何开始学习？', a: '点击"对话学习"标签，与AI助手对话，告诉它你想学什么。助手会为你构建学习画像并生成个性化学习资源。' },
              { q: '如何获取学习资源？', a: '在对话中直接请求，例如"帮我生成一份机器学习的学习文档"或"给我出几道练习题"。' },
              { q: '学习路径如何规划？', a: '系统会根据你的学习画像自动规划路径。你也可以在"学习中心"查看和调整学习计划。' },
              { q: '学习时长如何统计？', a: '系统会自动记录你在每个课程页面的停留时间。进入课程详情页后开始计时，切换页面或离开时停止。数据保存在本地，刷新页面不会丢失。' },
              { q: '学习记录在哪里查看？', a: '在个人中心的"学习记录"标签页可以查看所有浏览过的课程，按时间排序，点击可直接跳转到课程详情。' },
            ].map((item, i) => (
              <div key={i} className="p-4 rounded-lg" style={{ background: 'var(--color-bg)', border: '1px solid var(--color-border-light)' }}>
                <h4 className="text-sm font-medium mb-2" style={{ color: 'var(--color-text)' }}>{item.q}</h4>
                <p className="text-sm leading-relaxed" style={{ color: 'var(--color-text-secondary)' }}>{item.a}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* 手动校准画像弹窗 */}
      {calibrateOpen && (
        <div className="fixed inset-0 z-50 bg-black/55 flex items-center justify-center p-4" onClick={() => setCalibrateOpen(false)}>
          <div
            className="w-full max-w-lg rounded-2xl p-6 border space-y-4"
            style={{ background: 'var(--color-bg)', borderColor: 'var(--color-border)' }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between">
              <h3 className="text-base font-semibold" style={{ color: 'var(--color-text)' }}>
                手动校准学习画像
              </h3>
              <button type="button" onClick={() => setCalibrateOpen(false)} style={{ color: 'var(--color-text-muted)' }}>
                <X size={18} />
              </button>
            </div>
            <p className="text-xs" style={{ color: 'var(--color-text-secondary)' }}>
              保存后将记录来源为「用户手动校准」（置信度 100%），并立即影响后续所有智能体的讲义难度、案例深度与出题风格。
            </p>
            <div className="space-y-3">
              <div>
                <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>知识水平</label>
                <input
                  value={calibrateForm.knowledge_level}
                  onChange={(e) => setCalibrateForm({ ...calibrateForm, knowledge_level: e.target.value })}
                  placeholder="例如：零基础入门 / 中级偏高 / 工程进阶"
                  className="input w-full text-sm"
                  style={{ background: 'var(--color-bg-secondary)', color: 'var(--color-text)' }}
                />
              </div>
              <div>
                <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>学习偏好</label>
                <input
                  value={calibrateForm.learning_preference}
                  onChange={(e) => setCalibrateForm({ ...calibrateForm, learning_preference: e.target.value })}
                  placeholder="例如：生活类比 + 分步图解 / 代码实操 + 底层推导"
                  className="input w-full text-sm"
                  style={{ background: 'var(--color-bg-secondary)', color: 'var(--color-text)' }}
                />
              </div>
              <div>
                <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>学习节奏</label>
                <input
                  value={calibrateForm.learning_pace}
                  onChange={(e) => setCalibrateForm({ ...calibrateForm, learning_pace: e.target.value })}
                  placeholder="例如：慢速循序 / 适中 / 快速突破"
                  className="input w-full text-sm"
                  style={{ background: 'var(--color-bg-secondary)', color: 'var(--color-text)' }}
                />
              </div>
              <div>
                <label className="block text-xs font-medium mb-1" style={{ color: 'var(--color-text-secondary)' }}>兴趣方向</label>
                <input
                  value={calibrateForm.interest_areas}
                  onChange={(e) => setCalibrateForm({ ...calibrateForm, interest_areas: e.target.value })}
                  placeholder="例如：RAG 工程、工业预测性维护、强化学习"
                  className="input w-full text-sm"
                  style={{ background: 'var(--color-bg-secondary)', color: 'var(--color-text)' }}
                />
              </div>
            </div>
            {calibrateMsg && <p className="text-xs" style={{ color: 'var(--color-danger)' }}>{calibrateMsg}</p>}
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setCalibrateOpen(false)} className="btn-ghost text-xs px-4 py-2">取消</button>
              <button type="button" onClick={handleSaveCalibrate} disabled={calibrateSaving} className="btn-primary text-xs px-5 py-2 flex items-center gap-1.5">
                {calibrateSaving ? <Loader2 size={14} className="animate-spin" /> : <Save size={14} />}
                保存校准
              </button>
            </div>
          </div>
        </div>
      )}
      {/* 自助注销确认弹窗 */}
      {deactivateOpen && (
        <div className="fixed inset-0 z-50 bg-black/55 flex items-center justify-center p-4" onClick={() => setDeactivateOpen(false)}>
          <div className="w-full max-w-md rounded-2xl p-6 border space-y-4" style={{ background: 'var(--color-bg)', borderColor: 'var(--color-border)' }} onClick={(e) => e.stopPropagation()}>
            <h3 className="text-base font-semibold" style={{ color: 'var(--color-danger)' }}>确认注销账号并清除全部数据？</h3>
            <p className="text-xs leading-relaxed" style={{ color: 'var(--color-text-secondary)' }}>
              此操作不可撤销。请输入当前登录密码以确认永久清除你的 8 维画像、学习路径、资源、对话与考试记录。
            </p>
            <input
              type="password"
              value={deactivatePwd}
              onChange={(e) => setDeactivatePwd(e.target.value)}
              placeholder="输入当前密码确认"
              className="input w-full text-sm"
              style={{ background: 'var(--color-bg-secondary)', color: 'var(--color-text)' }}
            />
            {deactivateErr && <p className="text-xs" style={{ color: 'var(--color-danger)' }}>{deactivateErr}</p>}
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setDeactivateOpen(false)} className="btn-ghost text-xs px-4 py-2">取消</button>
              <button type="button" disabled={deactivating} onClick={handleDeactivateMe} className="text-xs px-4 py-2 rounded-lg text-white font-medium disabled:opacity-50" style={{ background: 'var(--color-danger)' }}>
                {deactivating ? '清除中...' : '确认彻底注销'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
