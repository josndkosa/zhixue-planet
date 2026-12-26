function storageKey(userId: number | null): string {
  return userId ? `u${userId}_exam_history` : 'exam_history'
}

export interface ExamRecord {
  id: string
  timestamp: number
  difficulty: 'easy' | 'medium' | 'hard'
  courses: string[]
  totalQuestions: number
  correctCount: number
  examScore: number
  postureScore: number
  compositeScore: number
  dimensionScores: Record<string, { correct: number; total: number }>
}

export function saveExamRecord(userId: number | null, record: ExamRecord): void {
  const history = getExamHistory(userId)
  history.unshift(record)
  localStorage.setItem(storageKey(userId), JSON.stringify(history))
}

/** 将后端返回的考试记录转换为前端 ExamRecord 并覆盖更新本地离线缓存快照 */
export function mapApiExamRecord(raw: any): ExamRecord {
  const rawTs = raw?.timestamp
  const ts = typeof rawTs === 'number' ? rawTs : (rawTs ? new Date(rawTs).getTime() : 0)
  return {
    id: String(raw?.id ?? ''),
    timestamp: Number.isFinite(ts) ? ts : 0,
    difficulty: (raw?.difficulty === 'easy' || raw?.difficulty === 'hard' ? raw.difficulty : 'medium'),
    courses: Array.isArray(raw?.courses) ? raw.courses : [],
    totalQuestions: Number(raw?.total_questions ?? raw?.totalQuestions ?? 0),
    correctCount: Number(raw?.correct_count ?? raw?.correctCount ?? 0),
    examScore: Math.round(Number(raw?.exam_score ?? raw?.examScore ?? 0)),
    postureScore: Math.round(Number(raw?.posture_score ?? raw?.postureScore ?? 0)),
    compositeScore: Math.round(Number(raw?.composite_score ?? raw?.compositeScore ?? 0)),
    dimensionScores: raw?.dimension_scores ?? raw?.dimensionScores ?? {},
  }
}

export function replaceExamHistoryCache(userId: number | null, records: ExamRecord[]): void {
  try {
    localStorage.setItem(storageKey(userId), JSON.stringify(records))
  } catch {
    // 忽略本地配额异常（后端仍为单源真相）
  }
}

export function getExamHistory(userId: number | null): ExamRecord[] {
  try {
    const data = localStorage.getItem(storageKey(userId))
    return data ? JSON.parse(data) : []
  } catch {
    return []
  }
}

export function getLatestExamRecord(userId: number | null): ExamRecord | null {
  const history = getExamHistory(userId)
  return history.length > 0 ? history[0] : null
}

/**
 * 最近一次考试的整体掌握度（correctCount / totalQuestions）。
 * 无考试历史或最近考试无题目 → 返回 null，让 ChatWindow 不传 mastery 字段。
 * 范围 [0, 1]。
 */
export function getRecentMastery(userId: number | null): number | null {
  const rec = getLatestExamRecord(userId)
  if (!rec || !rec.totalQuestions) return null
  return Math.max(0, Math.min(1, rec.correctCount / rec.totalQuestions))
}
