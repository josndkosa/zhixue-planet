// Batch 2.1：badgeLogic.ts 纯函数单测（node:test，无第三方依赖）。
// 运行方式（Node ≥ 22.18 原生支持 TS 类型剥离，直接执行即可，无需 --test 子进程）：
//   node ProjectCode/frontend/src/components/Resources/badgeLogic.test.mjs
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { getBadgeText, getReviewBadge, getDebateBadge, getDifficultyText, getDifficultyBadge } from './badgeLogic.ts'

test('终审通过 → 绿色「✓ 通过终审」', () => {
  assert.deepEqual(
    getReviewBadge({ status: 'pass', reasons: ['无误'], evidence: [] }),
    { text: '✓ 通过终审', color: 'success' }
  )
})

test('终审打回 → 红色「✗ 打回修改」', () => {
  assert.deepEqual(
    getReviewBadge({ status: 'reject', reasons: ['数据有误'], evidence: [] }),
    { text: '✗ 打回修改', color: 'danger' }
  )
})

test('终审降级等其他状态不显示徽章', () => {
  assert.equal(getReviewBadge({ status: 'degrade' }), null)
  assert.equal(getReviewBadge(undefined), null)
  assert.equal(getReviewBadge(null), null)
})

test('辩论 3 条质疑含 1 条高风险 → 「经 3 轮交叉验证 · 修正 1 处」', () => {
  const debate = {
    challenges: [
      { risk: 'high', quote: 'A', issue: 'a' },
      { risk: 'low', quote: 'B', issue: 'b' },
      { risk: 'medium', quote: 'C', issue: 'c' },
    ],
  }
  assert.deepEqual(getDebateBadge(debate), { text: '经 3 轮交叉验证 · 修正 1 处', color: 'debate' })
})

test('辩论无高风险时按估算修正量 → 2 条质疑修正 max(1, 2//3)=1 处', () => {
  const debate = {
    challenges: [
      { risk: 'low', quote: 'A', issue: 'a' },
      { risk: 'medium', quote: 'B', issue: 'b' },
    ],
  }
  assert.deepEqual(getDebateBadge(debate), { text: '经 2 轮交叉验证 · 修正 1 处', color: 'debate' })
})

test('辩论 6 条质疑无高风险 → 估算修正 max(1, 6//3)=2 处', () => {
  const challenges = Array.from({ length: 6 }, (_, i) => ({ risk: 'low', quote: `Q${i}`, issue: `I${i}` }))
  assert.deepEqual(getDebateBadge({ challenges }), { text: '经 6 轮交叉验证 · 修正 2 处', color: 'debate' })
})

test('低风险类型：无 review/debate → 无徽章', () => {
  assert.equal(getDebateBadge(undefined), null)
  assert.equal(getDebateBadge({}), null)
  assert.equal(getDebateBadge({ challenges: [] }), null)
  assert.equal(getDebateBadge({ challenges: 'not-array' }), null)
  assert.equal(getBadgeText(undefined, undefined), null)
})

test('主徽章 getBadgeText：终审优先于辩论；两者可分别取到', () => {
  const review = { status: 'pass' }
  const debate = { challenges: [{ risk: 'high', quote: 'Q', issue: 'I' }] }
  assert.deepEqual(getBadgeText(review, debate), { text: '✓ 通过终审', color: 'success' })
  assert.deepEqual(getBadgeText(undefined, debate), { text: '经 1 轮交叉验证 · 修正 1 处', color: 'debate' })
  // 组件同时展示两条徽章时分别调用
  assert.deepEqual(getReviewBadge(review), { text: '✓ 通过终审', color: 'success' })
  assert.deepEqual(getDebateBadge(debate), { text: '经 1 轮交叉验证 · 修正 1 处', color: 'debate' })
})

// Batch 2.3：资源难度档位徽章（DifficultyIndicator 的纯逻辑）
test('difficulty_indicator_easy_label：easy → 入门', () => {
  assert.equal(getDifficultyText('easy'), '入门')
  assert.equal(getDifficultyText('medium'), '中级')
})

test('difficulty_indicator_hard_label：hard → 进阶', () => {
  assert.equal(getDifficultyText('hard'), '进阶')
  // 缺失/未知 → 不显示
  assert.equal(getDifficultyText(undefined), null)
  assert.equal(getDifficultyText('advanced'), null)
})

test('getDifficultyBadge_returns_correct_color：三档语义色 token 对应', () => {
  assert.equal(getDifficultyBadge('easy').color, 'success')
  assert.equal(getDifficultyBadge('medium').color, 'warning')
  assert.equal(getDifficultyBadge('hard').color, 'danger')
  assert.equal(getDifficultyBadge(undefined), null)
})
