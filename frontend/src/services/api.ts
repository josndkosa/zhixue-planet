import axios from 'axios'

const api = axios.create({
  baseURL: '/api',
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json'
  }
})

// 请求拦截器 - 自动添加token
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// 认证API
export const authAPI = {
  login: (username: string, password: string) =>
    api.post('/auth/login', { username, password }),

  register: (username: string, password: string, email?: string, major?: string, grade?: string, educationLevel?: string) =>
    api.post('/auth/register', { username, password, email, major, grade, education_level: educationLevel }),

  forgotPassword: (username: string, newPassword: string) =>
    api.post('/auth/forgot-password', { username, new_password: newPassword }),

  getMe: () => api.get('/auth/me'),

  changePassword: (oldPassword: string, newPassword: string) =>
    api.post('/auth/change-password', { old_password: oldPassword, new_password: newPassword }),

  deactivateMe: (password: string) =>
    api.delete('/auth/deactivate-me', { data: { password } }),
}

// 对话API
export const chatAPI = {
  sendMessage: (userId: number, message: string, context?: any) =>
    api.post('/chat/send', { user_id: userId, message, context }),

  sendMessageStream: async function*(message: string, sessionId?: number, context?: any) {
    const token = localStorage.getItem('token')
    const response = await fetch('/api/chat/send', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { 'Authorization': `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({ message, session_id: sessionId, context }),
    })

    if (!response.ok) throw new Error(`HTTP ${response.status}`)
    if (!response.body) throw new Error('No response body')

    const reader = response.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''

    while (true) {
      const { done, value } = await reader.read()
      if (done) break

      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop() || ''

      for (const line of lines) {
        const trimmed = line.trim()
        if (trimmed.startsWith('data: ')) {
          const data = trimmed.slice(6)
          if (data === '[DONE]') return
          try {
            yield JSON.parse(data)
          } catch { /* ignore parse errors */ }
        }
      }
    }
  },

  getHistory: (userId: number, sessionId?: number, limit?: number) =>
    api.get(`/chat/history/${userId}`, { params: { session_id: sessionId, limit } }),

  getSessions: (userId: number) =>
    api.get(`/chat/sessions/${userId}`),

  deleteSession: (sessionId: number) =>
    api.delete(`/chat/sessions/${sessionId}`),

  // Batch 2.2：逐层解锁 —— level=1/2/3 按需取单层；mastery ∈ [0,1] 触发自适应
  getHint: (question: string, options?: { level?: number; mastery?: number; domain_id?: string }) => {
    const body: Record<string, unknown> = { question }
    if (options?.level != null) body.level = options.level
    if (options?.mastery != null) body.mastery = options.mastery
    if (options?.domain_id) body.domain_id = options.domain_id
    return api.post('/chat/hint', body)
  },

  getInitialQuestions: () =>
    api.get('/chat/initial-questions'),
}

// 画像API
export const profileAPI = {
  getProfile: (userId: number) =>
    api.get(`/profile/${userId}`),

  updateProfile: (userId: number, dimensionType: string, value: string, evidence?: string) =>
    api.put(`/profile/${userId}`, { dimension_type: dimensionType, value, evidence }),

  getDimensions: (userId: number) =>
    api.get(`/profile/${userId}/dimensions`),

  calibrate: (dimensions: Record<string, string>, summary?: string) =>
    api.put('/profile/calibrate', { dimensions, ...(summary !== undefined ? { summary } : {}) }),

  exportMyData: () =>
    api.get('/profile/export-my-data', { responseType: 'blob' }),

  uploadAvatar: (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return api.post('/profile/avatar', form, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },

  removeAvatar: () =>
    api.delete('/profile/avatar'),

  // P0-4 入学测评
  getEntranceQuestions: (userId: number) =>
    api.get(`/profile/${userId}/entrance-test/questions`),

  submitEntranceTest: (
    userId: number,
    staticAnswers: Array<{ question_id: string; answer: string }>,
    dynamicQa: Array<{ stem: string; answer: string }> = []
  ) =>
    api.post(`/profile/${userId}/entrance-test/submit`, {
      static_answers: staticAnswers,
      dynamic_qa: dynamicQa,
    }),
}

// 资源API
export const resourceAPI = {
  generateResource: (userId: number, resourceType: string, topic: string, options?: any) =>
    api.post('/resources/generate', {
      user_id: userId,
      resource_type: resourceType,
      topic,
      ...options
    }),

  getResources: (userId: number, resourceType?: string) =>
    api.get(`/resources/${userId}`, { params: { resource_type: resourceType } }),

  getResourceDetail: (resourceId: number) =>
    api.get(`/resources/detail/${resourceId}`),

  deleteResource: (resourceId: number) =>
    api.delete(`/resources/${resourceId}`)
}

// 学习路径API
export const learningAPI = {
  getPath: (userId: number, status?: string) =>
    api.get(`/learning/path/${userId}`, { params: status ? { status } : undefined }),

  getCourses: () =>
    api.get('/learning/courses'),

  getDomains: () =>
    api.get('/learning/domains'),

  // Round 7：禁网只读容器代码沙箱运行接口
  runSandbox: (code: string, timeout = 5) =>
    api.post('/learning/sandbox/run', { code, timeout }),

  getLesson: (courseId: string, lessonId: string) =>
    api.get(`/learning/courses/${encodeURIComponent(courseId)}/lessons/${encodeURIComponent(lessonId)}`),

  getExamQuestions: (params?: { course_ids?: string[]; difficulty?: string }) =>
    api.get('/learning/exam-questions', {
      params: {
        ...(params?.course_ids?.length ? { course_ids: params.course_ids.join(',') } : {}),
        ...(params?.difficulty ? { difficulty: params.difficulty } : {}),
      },
    }),

  getExamRecords: () =>
    api.get('/learning/exam-records'),

  getActivitySummary: () =>
    api.get('/learning/activity-summary'),

  generatePath: (userId: number, goal: string, currentLevel?: string) =>
    api.post('/learning/path/generate', {
      user_id: userId,
      goal,
      current_level: currentLevel
    }),

  // P0-5 动态迭代决策
  adaptiveDecide: (dimensionScores: Record<string, { correct: number; total: number }>) =>
    api.post('/learning/adaptive/decide', { dimension_scores: dimensionScores }),

  updateProgress: (pathId: number, stepId: string, completed: boolean) =>
    api.put('/learning/progress', {
      path_id: pathId,
      step_id: stepId,
      completed
    }),

  savePath: (data: { title: string; description?: string; steps: any[] }) =>
    api.post('/learning/path/save', data),

  deletePath: (pathId: number) =>
    api.delete(`/learning/path/${pathId}`),

  getReport: (userId: number) =>
    api.get(`/learning/report/${userId}`),

  evaluate: () =>
    api.post('/learning/report/evaluate'),

  // 上报一条学习行为：lesson_view 走 LessonDetail 离开时调用，duration=秒
  recordTime: (data: {
    action: 'lesson_view'
    resource_type: string
    resource_id: string
    duration: number
    details?: Record<string, unknown>
  }) => api.post('/learning/record', data),

  // 上报考试完成：ExamPage 出成绩时调用，duration=答题用时（秒）
  recordExam: (data: {
    action: 'exam_completed'
    resource_type: string
    resource_id: string
    duration: number
    details?: Record<string, unknown>
  }) => api.post('/learning/record', data),
}

// 考试记录API
export const examAPI = {
  saveRecord: (record: {
    id: string; timestamp: number; difficulty: string; courses: string[]
    total_questions: number; correct_count: number; exam_score: number
    posture_score: number; composite_score: number
    dimension_scores: Record<string, { correct: number; total: number }>
  }) => api.post('/admin/exam-records', record),
}

// 管理后台API
export const adminAPI = {
  // 用户管理
  getUsers: (params?: { search?: string; page?: number; page_size?: number }) =>
    api.get('/admin/users', { params }),
  getUserDetail: (userId: number) =>
    api.get(`/admin/users/${userId}`),
  updateUser: (userId: number, data: { email?: string; major?: string; grade?: string }) =>
    api.put(`/admin/users/${userId}`, data),
  resetUserPassword: (userId: number, newPassword: string) =>
    api.post(`/admin/users/${userId}/reset-password`, { new_password: newPassword }),
  toggleUserActive: (userId: number) =>
    api.post(`/admin/users/${userId}/toggle-active`),

  // 题库管理
  getQuestions: (params?: { course_id?: string; type?: string; difficulty?: string; page?: number; page_size?: number }) =>
    api.get('/admin/questions', { params }),
  createQuestion: (data: any) =>
    api.post('/admin/questions', data),
  updateQuestion: (questionId: string, data: any) =>
    api.put(`/admin/questions/${questionId}`, data),
  deleteQuestion: (questionId: string) =>
    api.delete(`/admin/questions/${questionId}`),

  // 课程管理
  getCourses: () =>
    api.get('/admin/courses'),
  getCourse: (courseId: string) =>
    api.get(`/admin/courses/${courseId}`),
  createCourse: (data: any) =>
    api.post('/admin/courses', data),
  updateCourse: (courseId: string, data: any) =>
    api.put(`/admin/courses/${courseId}`, data),
  deleteCourse: (courseId: string) =>
    api.delete(`/admin/courses/${courseId}`),
  createLesson: (courseId: string, data: any) =>
    api.post(`/admin/courses/${courseId}/lessons`, data),
  updateLesson: (lessonId: string, data: any) =>
    api.put(`/admin/courses/lessons/${lessonId}`, data),
  deleteLesson: (lessonId: string) =>
    api.delete(`/admin/courses/lessons/${lessonId}`),

  // 数据统计
  getOverviewStats: () =>
    api.get('/admin/stats/overview'),
  getExamStats: () =>
    api.get('/admin/stats/exam'),
  getLearningStats: () =>
    api.get('/admin/stats/learning'),

  // 考试记录
  getUserExamRecords: (userId: number) =>
    api.get(`/admin/exam-records/${userId}`),

  // 统计趋势
  getStatsTrends: () =>
    api.get('/admin/stats/trends'),
  getStatsExamDetail: () =>
    api.get('/admin/stats/exam-detail'),

  // 资源管理
  getResources: (params?: { resource_type?: string; page?: number; page_size?: number }) =>
    api.get('/admin/resources', { params }),
  getResourceDetail: (resourceId: number) =>
    api.get(`/resources/detail/${resourceId}`),
  deleteResource: (resourceId: number) =>
    api.delete(`/admin/resources/${resourceId}`),

  // AI对话管理
  getChatSessions: (params?: { user_id?: number; page?: number; page_size?: number }) =>
    api.get('/admin/chat-sessions', { params }),
  getChatSessionMessages: (sessionId: number) =>
    api.get(`/admin/chat-sessions/${sessionId}/messages`),

  // 学习画像管理
  getProfiles: () =>
    api.get('/admin/profiles'),

  // Round 4：自助知识库引擎
  getKBDomains: () =>
    api.get('/admin/kb/domains'),
  createKBDomain: (data: { domain_id: string; course_name: string; description?: string }) =>
    api.post('/admin/kb/domains', data),
  uploadKBDocument: (domainId: string, file: File, options?: { chapter_title?: string; replace_existing?: boolean }) => {
    const form = new FormData()
    form.append('file', file)
    if (options?.chapter_title) form.append('chapter_title', options.chapter_title)
    if (options?.replace_existing) form.append('replace_existing', 'true')
    return api.post(`/admin/kb/domains/${encodeURIComponent(domainId)}/upload`, form, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },
  getKBChunks: (domainId: string) =>
    api.get(`/admin/kb/domains/${encodeURIComponent(domainId)}/chunks`),
  updateKBChunk: (domainId: string, chunkId: string, data: { chapter_title?: string; section_title?: string; content?: string }) =>
    api.put(`/admin/kb/domains/${encodeURIComponent(domainId)}/chunks/${encodeURIComponent(chunkId)}`, data),
  deleteKBChunk: (domainId: string, chunkId: string) =>
    api.delete(`/admin/kb/domains/${encodeURIComponent(domainId)}/chunks/${encodeURIComponent(chunkId)}`),
  extractKBMeta: (domainId: string, data: { generate_quiz?: boolean; quiz_count?: number; save_quiz_to_bank?: boolean }) =>
    api.post(`/admin/kb/domains/${encodeURIComponent(domainId)}/extract-meta`, data),
  publishKBDomain: (domainId: string, allowBad = false) =>
    api.post(`/admin/kb/domains/${encodeURIComponent(domainId)}/publish`, { allow_bad: allowBad }),
  unpublishKBDomain: (domainId: string) =>
    api.post(`/admin/kb/domains/${encodeURIComponent(domainId)}/unpublish`),
  reindexKBDomain: (domainId: string) =>
    api.post(`/admin/kb/domains/${encodeURIComponent(domainId)}/reindex`),
  searchTestKB: (data: { query: string; domain_id?: string; top_k?: number }) =>
    api.post('/admin/kb/search-test', data),

  // Round 6：评测消融实证与操作审计日志
  getEvaluationReport: () =>
    api.get('/admin/evaluation-report'),
  getAuditLogs: (params?: { action?: string; target_type?: string; page?: number; page_size?: number }) =>
    api.get('/admin/audit-logs', { params }),

  // Round 7：全链路五维健康度与多智能体性能/Token 观测
  getHealthFull: () =>
    api.get('/health/full'),
}

export const arenaAPI = {
  getGallery: () =>
    api.get('/chat/arena-gallery'),

  compareStream: async function*(payload: {
    topic: string
    domain_id?: string
    resource_type: string
    left_profile: {
      label: string
      summary: string
      dimensions: Record<string, string>
      difficulty?: string
      adapt_mode?: string | null
    }
    right_profile: {
      label: string
      summary: string
      dimensions: Record<string, string>
      difficulty?: string
      adapt_mode?: string | null
    }
  }) {
    const token = localStorage.getItem('token')
    const response = await fetch('/api/chat/arena-compare', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify(payload),
    })

    if (!response.ok) {
      let detail = `HTTP ${response.status}`
      try {
        const err = await response.json()
        if (err?.detail) detail = String(err.detail)
      } catch { /* ignore */ }
      throw new Error(detail)
    }
    if (!response.body) throw new Error('No response body')

    const reader = response.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop() || ''
      for (const line of lines) {
        const trimmed = line.trim()
        if (trimmed.startsWith('data: ')) {
          const data = trimmed.slice(6)
          if (data === '[DONE]') return
          try {
            yield JSON.parse(data)
          } catch { /* ignore */ }
        }
      }
    }
  },
}

export default api
