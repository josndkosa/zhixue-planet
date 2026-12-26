// Round 2：browserPosture 几何评分与滑动平均追踪器纯函数单测（Node >= 22.18 原生 TS 类型剥离）
// 运行方式：node src/services/browserPosture.test.mjs
import { test } from 'node:test'
import assert from 'node:assert/strict'
import {
  calculateShoulderAngle,
  evaluatePosture,
  PostureScoreTracker,
} from './postureGeometry.ts'

function makePose({
  noseX = 0.5,
  leftShoulder = { x: 0.35, y: 0.45 },
  rightShoulder = { x: 0.65, y: 0.45 },
  leftHip = { x: 0.38, y: 0.80 },
  rightHip = { x: 0.62, y: 0.80 },
} = {}) {
  const pts = Array.from({ length: 33 }, () => ({ x: 0.5, y: 0.5 }))
  pts[0] = { x: noseX, y: 0.25 }
  pts[11] = leftShoulder
  pts[12] = rightShoulder
  pts[23] = leftHip
  pts[24] = rightHip
  return pts
}

function makeFace({ noseTipX = 0.5, leftEyeX = 0.45, rightEyeX = 0.55 } = {}) {
  const pts = Array.from({ length: 264 }, () => ({ x: 0.5, y: 0.3 }))
  pts[1] = { x: noseTipX, y: 0.32 }
  pts[33] = { x: leftEyeX, y: 0.28 }
  pts[263] = { x: rightEyeX, y: 0.28 }
  return [pts]
}

test('标准端正坐姿 → 100 分且无异常提示', () => {
  const res = evaluatePosture(makePose(), makeFace())
  assert.ok(res)
  assert.equal(res.score, 100)
  assert.deepEqual(res.issues, [])
  assert.equal(Math.round(calculateShoulderAngle(makePose())), 0)
})

test('重度歪斜坐姿（歪肩+头偏+弯腰+扭头）→ 显著扣分并列出问题', () => {
  const badPose = makePose({
    noseX: 0.72, // 偏移 0.22 -> 扣满 15
    leftShoulder: { x: 0.35, y: 0.35 },
    rightShoulder: { x: 0.65, y: 0.58 }, // 倾角 ~37° -> 扣满 20
    leftHip: { x: 0.38, y: 0.50 },
    rightHip: { x: 0.62, y: 0.52 }, // bodyTilt ≈ 0.045 < 0.15 -> 扣满 15
  })
  const badFace = makeFace({ noseTipX: 0.58, leftEyeX: 0.45, rightEyeX: 0.55 }) // faceTurn = 0.08 -> 扣满 20
  const res = evaluatePosture(badPose, badFace)
  assert.ok(res)
  assert.equal(res.score, 30)
  assert.ok(res.issues.length === 4)
})

test('无有效关键点 → 返回 null，Tracker 诚实标记 available=false', () => {
  assert.equal(evaluatePosture(null, null), null)
  assert.equal(evaluatePosture([], []), null)
  assert.equal(evaluatePosture([{ x: 0, y: 0 }], [[]]), null)

  const tracker = new PostureScoreTracker(10)
  assert.equal(tracker.recordFrame(null, null), null)
  const summary = tracker.getSummary()
  assert.equal(summary.available, false)
  assert.equal(summary.score, null)
  assert.equal(summary.checks, 0)
  assert.equal(summary.status, 'unavailable')
})

test('滑动平均追踪器平滑多帧得分并支持 window 上限与 reset', () => {
  const tracker = new PostureScoreTracker(2)
  tracker.recordFrame(makePose(), makeFace()) // 100
  const mid = tracker.getSummary()
  assert.equal(mid.available, true)
  assert.equal(mid.score, 100)
  assert.equal(mid.checks, 1)

  const tiltedPose = makePose({
    leftShoulder: { x: 0.35, y: 0.40 },
    rightShoulder: { x: 0.65, y: 0.50 }, // 约 18.4° -> 扣 20 -> 80
  })
  tracker.recordFrame(tiltedPose, makeFace()) // 80
  const s2 = tracker.getSummary()
  assert.equal(s2.checks, 2)
  assert.equal(s2.score, 90)
  assert.equal(s2.status, 'good')

  // 超出 window=2，最早的 100 被滑出
  tracker.recordFrame(tiltedPose, makeFace()) // 80
  const s3 = tracker.getSummary()
  assert.equal(s3.checks, 2)
  assert.equal(s3.score, 80)

  tracker.reset()
  assert.equal(tracker.getSummary().available, false)
})
