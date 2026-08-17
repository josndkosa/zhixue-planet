// Batch 2.1：终审/辩论溯源徽章的纯逻辑 —— 不依赖 React/DOM，可直接被 node:test 单测。
//
// 数据来源：后端 chat.py 已把 review / debate 字段附到 resource 对象——
//   review: { status: 'pass' | 'reject' | ..., reasons?, evidence? }
//   debate: { challenges: [{ risk: 'high'|'medium'|'low', quote, issue }], summary? }
// 本模块负责把这些字段转成徽章文案与语义色 key，渲染层只负责映射 CSS。

export interface BadgeInfo {
  text: string
  // 语义色 key，由渲染层映射到主题 token：
  // success → status-ok / danger → status-danger / debate → status-warn / warning → status-warn
  color: string
}

export interface DebateChallenge {
  risk: string
  quote: string
  issue: string
}

// 终审徽章：pass → 绿「通过终审」；reject → 红「打回修改」；其余状态（degrade 等）不显示
export function getReviewBadge(review: any): BadgeInfo | null {
  if (!review) return null
  if (review.status === 'pass') return { text: '✓ 通过终审', color: 'success' }
  if (review.status === 'reject') return { text: '✗ 打回修改', color: 'danger' }
  return null
}

// 辩论徽章：有质疑记录才显示「经 X 轮交叉验证 · 修正 Y 处」
// X = 质疑条数；Y = 高风险命中数；无高风险时按 max(1, X // 3) 估算修正量
export function getDebateBadge(debate: any): BadgeInfo | null {
  const challenges = debate?.challenges
  if (!Array.isArray(challenges) || challenges.length === 0) return null
  const rounds = challenges.length
  const highCount = challenges.filter((c: any) => c?.risk === 'high').length
  const fixed = highCount > 0 ? highCount : Math.max(1, Math.floor(rounds / 3))
  return { text: `经 ${rounds} 轮交叉验证 · 修正 ${fixed} 处`, color: 'debate' }
}

// 主徽章：终审裁决优先；无终审时退化为辩论徽章。
// 渲染层若需"终审 + 辩论"同时展示，请分别调用 getReviewBadge / getDebateBadge。
export function getBadgeText(review: any, debate: any): BadgeInfo | null {
  return getReviewBadge(review) ?? getDebateBadge(debate)
}

// Batch 2.3：资源难度档位（读 resource.metadata.difficulty，缺失/未知不显示）。
// easy → 「入门」；medium → 「中级」；hard → 「进阶」。
export function getDifficultyText(difficulty: any): string | null {
  const labels: Record<string, string> = { easy: '入门', medium: '中级', hard: '进阶' }
  if (typeof difficulty !== 'string') return null
  if (!Object.prototype.hasOwnProperty.call(labels, difficulty)) return null
  return labels[difficulty]
}

// 难度徽章：easy → 绿「● 入门」；medium → 黄「●● 中级」；hard → 红「●●● 进阶」。
// 语义色 key 复用语义体系：success → status-ok / warning → status-warn / danger → status-danger。
export function getDifficultyBadge(difficulty: any): BadgeInfo | null {
  const text = getDifficultyText(difficulty)
  if (!text) return null
  const dots: Record<string, string> = { easy: '●', medium: '●●', hard: '●●●' }
  const colors: Record<string, string> = { easy: 'success', medium: 'warning', hard: 'danger' }
  return { text: `${dots[difficulty]} ${text}`, color: colors[difficulty] }
}
