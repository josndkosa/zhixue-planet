import { BrowserRouter as Router, Routes, Route, Navigate, useLocation } from 'react-router-dom'
import { ReactNode, useState, useEffect } from 'react'
import Layout from './components/Common/Layout'
import AdminLayout from './components/Admin/AdminLayout'
import HomePage from './pages/HomePage'
import ChatPage from './pages/ChatPage'
import PlanPage from './pages/PlanPage'
import StudentResourcesPage from './pages/ResourcesPage'
import ArenaPage from './pages/ArenaPage'
import LearningCenter from './pages/LearningCenter'
import LessonDetail from './pages/LessonDetail'
import ExamPage from './pages/ExamPage'
import ProfilePage from './pages/ProfilePage'
import ReportPage from './pages/ReportPage'
import StudentDashboardPage from './pages/DashboardPage'
import LoginPage from './pages/LoginPage'
import RegisterPage from './pages/RegisterPage'
import EntranceTestPage from './pages/EntranceTestPage'
import ForgotPasswordPage from './pages/ForgotPasswordPage'
import DashboardPage from './pages/Admin/DashboardPage'
import UsersPage from './pages/Admin/UsersPage'
import QuestionsPage from './pages/Admin/QuestionsPage'
import CoursesPage from './pages/Admin/CoursesPage'
import KnowledgeBasePage from './pages/Admin/KnowledgeBasePage'
import ChatSessionsPage from './pages/Admin/ChatSessionsPage'
import ProfilesPage from './pages/Admin/ProfilesPage'
import ResourcesPage from './pages/Admin/ResourcesPage'
import EvaluationPage from './pages/Admin/EvaluationPage'
import AuditLogsPage from './pages/Admin/AuditLogsPage'
import { useStore } from './store/useStore'
import { authAPI } from './services/api'
import ErrorBoundary from './components/Common/ErrorBoundary'

const STANDALONE_PATHS = ['/', '/login', '/register', '/forgot-password', '/entrance-test']
const ADMIN_PREFIX = '/admin'

function RequireAuth({ children }: { children: ReactNode }) {
  const isLoggedIn = useStore((s) => s.isLoggedIn)
  const location = useLocation()

  if (!isLoggedIn) {
    return <Navigate to="/login" state={{ from: location.pathname }} replace />
  }

  return <>{children}</>
}

function RequireAdmin({ children }: { children: ReactNode }) {
  const isLoggedIn = useStore((s) => s.isLoggedIn)
  const isAdmin = useStore((s) => s.isAdmin)

  if (!isLoggedIn) {
    return <Navigate to="/login" state={{ from: '/admin' }} replace />
  }
  if (!isAdmin) {
    return <Navigate to="/chat" replace />
  }

  return <>{children}</>
}

function AppContent() {
  const location = useLocation()
  const isAdmin = location.pathname.startsWith(ADMIN_PREFIX)
  const isStandalone = STANDALONE_PATHS.includes(location.pathname)

  if (isStandalone) {
    return (
      <Routes>
        <Route path="/" element={<HomePage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route path="/entrance-test" element={<RequireAuth><EntranceTestPage /></RequireAuth>} />
        <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      </Routes>
    )
  }

  if (isAdmin) {
    return (
      <Routes>
        <Route path="/admin" element={<RequireAdmin><AdminLayout /></RequireAdmin>}>
          <Route index element={<DashboardPage />} />
          <Route path="users" element={<UsersPage />} />
          <Route path="questions" element={<QuestionsPage />} />
          <Route path="courses" element={<CoursesPage />} />
          <Route path="knowledge-base" element={<KnowledgeBasePage />} />
          <Route path="chat-sessions" element={<ChatSessionsPage />} />
          <Route path="profiles" element={<ProfilesPage />} />
          <Route path="resources" element={<ResourcesPage />} />
          <Route path="evaluation" element={<EvaluationPage />} />
          <Route path="audit-logs" element={<AuditLogsPage />} />
        </Route>
      </Routes>
    )
  }

  return (
    <Layout>
      <Routes>
        <Route path="/dashboard" element={<RequireAuth><StudentDashboardPage /></RequireAuth>} />
        <Route path="/chat" element={<RequireAuth><ChatPage /></RequireAuth>} />
        <Route path="/plan" element={<RequireAuth><PlanPage /></RequireAuth>} />
        <Route path="/resources" element={<RequireAuth><StudentResourcesPage /></RequireAuth>} />
        <Route path="/arena" element={<ArenaPage />} />
        <Route path="/learning" element={<RequireAuth><LearningCenter /></RequireAuth>} />
        <Route path="/learning/:courseId/:lessonId" element={<RequireAuth><LessonDetail /></RequireAuth>} />
        <Route path="/exam" element={<RequireAuth><ExamPage /></RequireAuth>} />
        <Route path="/report" element={<RequireAuth><ReportPage /></RequireAuth>} />
        <Route path="/profile" element={<RequireAuth><ProfilePage /></RequireAuth>} />
      </Routes>
    </Layout>
  )
}

function App() {
  const [checking, setChecking] = useState(true)
  const storeLogin = useStore((s) => s.login)
  const darkMode = useStore((s) => s.darkMode)

  // 初始化深色模式
  useEffect(() => {
    document.documentElement.setAttribute('data-theme', darkMode ? 'dark' : 'light')
  }, [darkMode])

  useEffect(() => {
    const token = localStorage.getItem('token')
    if (!token) {
      setChecking(false)
      return
    }
    authAPI.getMe().then((res) => {
      storeLogin(res.data.user_id, res.data.username, res.data.is_admin)
      if (res.data.avatar_url) {
        useStore.getState().setAvatarUrl(res.data.user_id, res.data.avatar_url)
      }
    }).catch(() => {
      localStorage.removeItem('token')
    }).finally(() => {
      setChecking(false)
    })
  }, [])

  if (checking) {
    return (
      <div className="min-h-screen flex items-center justify-center" style={{ background: 'var(--color-bg)' }}>
        <div className="w-8 h-8 border-3 border-[var(--color-border)] border-t-[var(--color-primary)] rounded-full animate-spin" />
      </div>
    )
  }

  return (
    <ErrorBoundary>
      <Router>
        <AppContent />
      </Router>
    </ErrorBoundary>
  )
}

export default App
