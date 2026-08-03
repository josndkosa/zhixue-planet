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
