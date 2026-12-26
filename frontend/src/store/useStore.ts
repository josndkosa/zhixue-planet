import { create } from 'zustand'

interface Message {
  id: string
  role: 'user' | 'assistant' | 'system'
  content: string
  timestamp: Date
  agent?: string
  resources?: Resource[]
  pathData?: { title: string; description?: string; steps: any[] }
  pipelineLive?: any[]
  safetyRevoked?: boolean
}

interface Resource {
  id: string
  type: 'document' | 'mind_map' | 'exercises' | 'reading_material' | 'video_script' | 'code_case'
  title: string
  content: string
  metadata?: Record<string, unknown>
}

interface ProfileDimension {
  type: string
  value: string
  confidence: number
  evidence?: string
}

interface LearningPath {
  id: string
  title: string
  description: string
  steps: PathStep[]
  progress: number
}

interface PathStep {
  id: string
  title: string
  description: string
  resourceTypes: string[]
  estimatedTime: string
  completed: boolean
}

interface Conversation {
  id: number
  title: string
  created_at: string
  updated_at: string
}

interface AppState {
  // 用户
  userId: number | null
  username: string
  isLoggedIn: boolean
  isAdmin: boolean

  // 主题
  darkMode: boolean

  // 对话
  messages: Message[]
  isTyping: boolean
  currentAgent: string
  currentSessionId: number | null
  conversations: Conversation[]

  // 画像
  profile: {
    summary: string
    dimensions: ProfileDimension[]
  }

  // 资源
  resources: Resource[]

  // 学习路径
  learningPath: LearningPath | null

  // 学习效果评估缓存（按 userId 分桶，避免切换账号读到别人的报告）
  evaluationByUser: Record<number, {
    status: 'success' | 'empty' | 'error'
    data?: Record<string, unknown>
    message?: string
    scale?: { records: number; quiz: number }
    updatedAt: number
  }>

  // 头像 URL（按 userId 分桶，切换账号时自动隔离）
  avatarByUser: Record<number, string>

  // Actions
  setUserId: (id: number) => void
  setUsername: (name: string) => void
  addMessage: (message: Message) => void
  updateMessageContent: (id: string, content: string) => void
  setIsTyping: (typing: boolean) => void
  setCurrentAgent: (agent: string) => void
  setCurrentSessionId: (id: number | null) => void
  setConversations: (conversations: Conversation[]) => void
  updateProfile: (profile: Partial<AppState['profile']>) => void
  addResource: (resource: Resource) => void
  setResources: (resources: Resource[]) => void
  setLearningPath: (path: LearningPath) => void
  setMessages: (messages: Message[]) => void
  clearMessages: () => void
  setEvaluation: (userId: number, snapshot: AppState['evaluationByUser'][number]) => void
  clearEvaluation: (userId: number) => void
  setAvatarUrl: (userId: number, url: string | null) => void
  login: (userId: number, username: string, isAdmin?: boolean) => void
  logout: () => void
  toggleDarkMode: () => void
  setDarkMode: (dark: boolean) => void
}

const THEME_KEY = 'dark_mode'

function getInitialDarkMode(): boolean {
  try {
    return localStorage.getItem(THEME_KEY) === 'true'
  } catch {
    return false
  }
}

export const useStore = create<AppState>((set) => ({
  // 初始状态
  userId: null,
  username: '',
  isLoggedIn: false,
  isAdmin: false,
  darkMode: getInitialDarkMode(),
  messages: [],
  isTyping: false,
  currentAgent: 'orchestrator',
  currentSessionId: null,
  conversations: [],
  profile: {
    summary: '',
    dimensions: []
  },
  resources: [],
  learningPath: null,
  evaluationByUser: {},
  avatarByUser: {},

  // Actions
  setUserId: (id) => set({ userId: id }),
  setUsername: (name) => set({ username: name }),
  addMessage: (message) => set((state) => ({
    messages: [...state.messages, message]
  })),
  updateMessageContent: (id, content) => set((state) => ({
    messages: state.messages.map(m => m.id === id ? { ...m, content } : m)
  })),
  setIsTyping: (typing) => set({ isTyping: typing }),
  setCurrentAgent: (agent) => set({ currentAgent: agent }),
  setCurrentSessionId: (id) => set({ currentSessionId: id }),
  setConversations: (conversations) => set({ conversations }),
  updateProfile: (profile) => set((state) => ({
    profile: { ...state.profile, ...profile }
  })),
  addResource: (resource) => set((state) => ({
    resources: [...state.resources, resource]
  })),
  setResources: (resources) => set({ resources }),
  setLearningPath: (path) => set({ learningPath: path }),
  setMessages: (messages) => set({ messages }),
  clearMessages: () => set({ messages: [], currentSessionId: null }),
  setEvaluation: (userId, snapshot) => set((state) => ({
    evaluationByUser: { ...state.evaluationByUser, [userId]: snapshot }
  })),
  clearEvaluation: (userId) => set((state) => {
    const next = { ...state.evaluationByUser }
    delete next[userId]
    return { evaluationByUser: next }
  }),
  setAvatarUrl: (userId, url) => set((state) => {
    const next = { ...state.avatarByUser }
    if (url) next[userId] = url
    else delete next[userId]
    return { avatarByUser: next }
  }),
  login: (userId, username, isAdmin = false) => set({ isLoggedIn: true, username, userId, isAdmin }),
  logout: () => {
    localStorage.removeItem('token')
    set({ isLoggedIn: false, username: '', userId: null, isAdmin: false, messages: [], currentSessionId: null, conversations: [], evaluationByUser: {}, avatarByUser: {} })
  },
  toggleDarkMode: () => set((state) => {
    const next = !state.darkMode
    localStorage.setItem(THEME_KEY, String(next))
    document.documentElement.setAttribute('data-theme', next ? 'dark' : 'light')
    return { darkMode: next }
  }),
  setDarkMode: (dark) => {
    localStorage.setItem(THEME_KEY, String(dark))
    document.documentElement.setAttribute('data-theme', dark ? 'dark' : 'light')
    set({ darkMode: dark })
  },
}))
