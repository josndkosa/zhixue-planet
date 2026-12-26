function storageKey(userId: number | null, key: string): string {
  return userId ? `u${userId}_${key}` : key
}

// ---- 学习时长 ----

export function getLearningTimeRecords(userId: number | null): Record<string, number> {
  try {
    const raw = localStorage.getItem(storageKey(userId, 'learning_time_records'))
    return raw ? JSON.parse(raw) : {}
  } catch {
    return {}
  }
}

export function addLearningTime(userId: number | null, lessonId: string, seconds: number): void {
  if (seconds <= 0) return
  const records = getLearningTimeRecords(userId)
  records[lessonId] = (records[lessonId] || 0) + seconds
  localStorage.setItem(storageKey(userId, 'learning_time_records'), JSON.stringify(records))
}

export function getTotalLearningTime(userId: number | null): number {
  const records = getLearningTimeRecords(userId)
  return Object.values(records).reduce((sum, v) => sum + v, 0)
}

export function formatLearningTime(seconds: number): string {
  if (seconds <= 0) return '0m'
  const h = Math.floor(seconds / 3600)
  const m = Math.floor((seconds % 3600) / 60)
  if (h > 0) return `${h}h ${m}m`
  return `${m}m`
}

// ---- 学习记录 ----

export interface LearningRecord {
  lessonId: string
  courseId: string
  title: string
  courseName: string
  timestamp: number
}

export function addLearningRecord(userId: number | null, record: Omit<LearningRecord, 'timestamp'>): void {
  const history = getLearningHistory(userId)
  const existing = history.findIndex(r => r.lessonId === record.lessonId)
  if (existing >= 0) {
    history[existing].timestamp = Date.now()
  } else {
    history.unshift({ ...record, timestamp: Date.now() })
  }
  if (history.length > 100) history.length = 100
  localStorage.setItem(storageKey(userId, 'learning_history'), JSON.stringify(history))
}

export function getLearningHistory(userId: number | null): LearningRecord[] {
  try {
    const raw = localStorage.getItem(storageKey(userId, 'learning_history'))
    return raw ? JSON.parse(raw) : []
  } catch {
    return []
  }
}

export function getLearnedCoursesCount(userId: number | null): number {
  const records = getLearningTimeRecords(userId)
  return Object.keys(records).length
}

export function getLearningDays(userId: number | null): number {
  const history = getLearningHistory(userId)
  const days = new Set(history.map(r => new Date(r.timestamp).toDateString()))
  return days.size
}

export interface ActivitySummary {
  total_time: number
  courses_count: number
  learning_days: number
  exam_count: number
  recent_mastery: number | null
  weekly_activity: Array<{
    date: string
    label: string
    lesson_count: number
    exam_count: number
    count: number
  }>
  recent_history: Array<{
    lesson_id: string
    course_id: string
    title: string
    course_name: string
    duration: number
    timestamp: number
  }>
}

export function mapApiLearningHistory(items: ActivitySummary['recent_history'] | undefined): LearningRecord[] {
  if (!Array.isArray(items)) return []
  return items.map((item) => ({
    lessonId: String(item.lesson_id || ''),
    courseId: String(item.course_id || ''),
    title: String(item.title || item.lesson_id || ''),
    courseName: String(item.course_name || ''),
    timestamp: Number(item.timestamp || 0),
  }))
}

export function replaceLearningHistoryCache(userId: number | null, records: LearningRecord[]): void {
  try {
    localStorage.setItem(storageKey(userId, 'learning_history'), JSON.stringify(records.slice(0, 100)))
  } catch {
    // 忽略本地配额异常（后端仍为单源真相）
  }
}
