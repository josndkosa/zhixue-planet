/**
 * 纯几何坐姿评分模块（等价移植自原 posture_detection/posture_detection.py）
 *
 * 零 DOM / 零 MediaPipe 运行时依赖，便于浏览器主线程、Web Worker 与 Node 单元测试共用。
 */

export interface LandmarkPoint {
  x: number
  y: number
  z?: number
  visibility?: number
}

export interface PostureEvaluation {
  score: number
  issues: string[]
  metrics: {
    shoulderAngle: number | null
    headOffset: number | null
    bodyTilt: number | null
    faceTurn: number | null
  }
}

export interface PostureResult {
  available: boolean
  score: number | null
  checks: number
  latestScore: number | null
  latestIssues: string[]
  status: 'good' | 'fair' | 'poor' | 'unavailable'
  error: string | null
}

/**
 * 计算左右肩（landmark 11 & 12）相对水平线的倾角（度）。
 */
export function calculateShoulderAngle(landmarks: LandmarkPoint[]): number {
  if (!landmarks || landmarks.length <= 12) return 0
  const left = landmarks[11]
  const right = landmarks[12]
  const dx = right.x - left.x
  const dy = right.y - left.y
  return Math.abs((Math.atan2(dy, dx) * 180) / Math.PI)
}

/**
 * 评估单帧坐姿得分（0~100）。
 *
 * 当既无有效人体关键点（>=25 个点）也无有效面部关键点时，返回 null（绝不伪造默认分）。
 */
export function evaluatePosture(
  poseLandmarks: LandmarkPoint[] | null | undefined,
  faceLandmarksList: LandmarkPoint[][] | null | undefined,
): PostureEvaluation | null {
  const hasPose = Array.isArray(poseLandmarks) && poseLandmarks.length > 24
  const hasFace =
    Array.isArray(faceLandmarksList) &&
    faceLandmarksList.length > 0 &&
    Array.isArray(faceLandmarksList[0]) &&
    faceLandmarksList[0].length > 263

  if (!hasPose && !hasFace) {
    return null
  }

  let score = 100
  const issues: string[] = []
  let shoulderAngle: number | null = null
  let headOffset: number | null = null
  let bodyTilt: number | null = null
  let faceTurn: number | null = null

  if (hasPose && poseLandmarks) {
    shoulderAngle = calculateShoulderAngle(poseLandmarks)
    if (shoulderAngle > 5) {
      const penalty = Math.min(20, Math.floor((shoulderAngle - 5) * 2))
      if (penalty > 0) {
        score -= penalty
        issues.push(`肩膀不水平(-${penalty})`)
      }
    }

    const nose = poseLandmarks[0]
    const leftShoulder = poseLandmarks[11]
    const rightShoulder = poseLandmarks[12]
    const midShoulderX = (leftShoulder.x + rightShoulder.x) / 2
    headOffset = Math.abs(nose.x - midShoulderX)
    if (headOffset > 0.08) {
      const penalty = Math.min(15, Math.floor(headOffset * 100))
      if (penalty > 0) {
        score -= penalty
        issues.push(`头部偏移(-${penalty})`)
      }
    }

    const leftHip = poseLandmarks[23]
    const rightHip = poseLandmarks[24]
    const midShoulderY = (leftShoulder.y + rightShoulder.y) / 2
    const midHipY = (leftHip.y + rightHip.y) / 2
    bodyTilt = Math.abs(midShoulderY - midHipY)
    if (bodyTilt < 0.15) {
      const penalty = Math.min(15, Math.floor((0.15 - bodyTilt) * 200))
      if (penalty > 0) {
        score -= penalty
        issues.push(`身体过于弯曲(-${penalty})`)
      }
    }
  }

  if (hasFace && faceLandmarksList) {
    const faceLm = faceLandmarksList[0]
    const noseTip = faceLm[1]
    const leftEye = faceLm[33]
    const rightEye = faceLm[263]
    const eyeCenterX = (leftEye.x + rightEye.x) / 2
    faceTurn = Math.abs(noseTip.x - eyeCenterX)
    if (faceTurn > 0.02) {
      const penalty = Math.min(20, Math.floor(faceTurn * 500))
      if (penalty > 0) {
        score -= penalty
        issues.push(`头部扭动(-${penalty})`)
      }
    }
  }

  return {
    score: Math.max(0, Math.min(100, score)),
    issues,
    metrics: { shoulderAngle, headOffset, bodyTilt, faceTurn },
  }
}

export function scoreToStatus(score: number | null): PostureResult['status'] {
  if (score === null) return 'unavailable'
  if (score >= 80) return 'good'
  if (score >= 60) return 'fair'
  return 'poor'
}

/**
 * 多帧滑动平均坐姿分追踪器。
 */
export class PostureScoreTracker {
  private scores: number[] = []
  private latestScore: number | null = null
  private latestIssues: string[] = []
  private error: string | null = null
  private readonly maxWindowSize: number

  constructor(maxWindowSize = 60) {
    this.maxWindowSize = Math.max(1, maxWindowSize)
  }

  reset(): void {
    this.scores = []
    this.latestScore = null
    this.latestIssues = []
    this.error = null
  }

  setError(error: string | null): void {
    this.error = error
  }

  recordFrame(
    poseLandmarks: LandmarkPoint[] | null | undefined,
    faceLandmarksList: LandmarkPoint[][] | null | undefined,
  ): PostureEvaluation | null {
    const evalResult = evaluatePosture(poseLandmarks, faceLandmarksList)
    if (!evalResult) return null

    this.latestScore = evalResult.score
    this.latestIssues = evalResult.issues
    this.scores.push(evalResult.score)
    if (this.scores.length > this.maxWindowSize) {
      this.scores.shift()
    }
    this.error = null
    return evalResult
  }

  getSummary(): PostureResult {
    if (this.scores.length === 0) {
      return {
        available: false,
        score: null,
        checks: 0,
        latestScore: null,
        latestIssues: [],
        status: 'unavailable',
        error: this.error || 'no_valid_posture_frames',
      }
    }
    const sum = this.scores.reduce((acc, v) => acc + v, 0)
    const avg = Math.round(sum / this.scores.length)
    return {
      available: true,
      score: avg,
      checks: this.scores.length,
      latestScore: this.latestScore,
      latestIssues: [...this.latestIssues],
      status: scoreToStatus(avg),
      error: null,
    }
  }
}
