/**
 * 纯浏览器本地 MediaPipe 坐姿检测服务（替代原本地 5050 Python HTTP 进程）。
 *
 * 隐私声明：视频帧仅在浏览器本地内存中进行推理并即时丢弃，绝不上传服务器。
 * 数据诚实：摄像头未授权、无设备、模型加载失败或无有效检测帧时，严格返回 available=false。
 */
import { FaceLandmarker, FilesetResolver, PoseLandmarker } from '@mediapipe/tasks-vision'
import { MEDIAPIPE_LOCAL_BASE } from '../config'
import {
  PostureScoreTracker,
  type LandmarkPoint,
  type PostureResult,
} from './postureGeometry'
import type { PostureWorkerRequest, PostureWorkerResponse } from '../workers/posture.worker'

const OFFICIAL_WASM_CDN = 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision/wasm'
const OFFICIAL_POSE_MODEL =
  'https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/latest/pose_landmarker_lite.task'
const OFFICIAL_FACE_MODEL =
  'https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/face_landmarker.task'

export interface BrowserPostureStartOptions {
  checkIntervalMs?: number
  onUpdate?: (result: PostureResult) => void
  onError?: (errorCode: string) => void
}

async function assetExists(url: string): Promise<boolean> {
  try {
    const res = await fetch(url, { method: 'HEAD' })
    return res.ok
  } catch {
    return false
  }
}

export class BrowserPostureService {
  private stream: MediaStream | null = null
  private videoEl: HTMLVideoElement | null = null
  private previewEl: HTMLVideoElement | null = null
  private poseLandmarker: PoseLandmarker | null = null
  private faceLandmarker: FaceLandmarker | null = null
  private timer: number | null = null
  private running = false
  private worker: Worker | null = null
  private fallbackTracker = new PostureScoreTracker(60)
  private latestSummary: PostureResult = this.fallbackTracker.getSummary()
  private onUpdate?: (result: PostureResult) => void
  private lastError: string | null = null
  private lastTimestampMs = 0

  private initWorker(): void {
    if (this.worker || typeof Worker === 'undefined') return
    try {
      this.worker = new Worker(new URL('../workers/posture.worker.ts', import.meta.url), {
        type: 'module',
      })
      this.worker.onmessage = (event: MessageEvent<PostureWorkerResponse>) => {
        if (event.data?.type === 'summary') {
          this.latestSummary = event.data.result
          this.onUpdate?.(event.data.result)
        }
      }
      this.worker.onerror = () => {
        this.worker?.terminate()
        this.worker = null
      }
    } catch {
      this.worker = null
    }
  }

  private postToWorker(msg: PostureWorkerRequest): boolean {
    if (!this.worker) return false
    try {
      this.worker.postMessage(msg)
      return true
    } catch {
      return false
    }
  }

  private async resolveWasmBase(): Promise<string> {
    const localWasm = `${MEDIAPIPE_LOCAL_BASE}/wasm`
    if (await assetExists(`${localWasm}/vision_wasm_internal.js`)) {
      return localWasm
    }
    return OFFICIAL_WASM_CDN
  }

  private async resolveModelPath(localRelative: string, fallbackUrl: string): Promise<string> {
    const localUrl = `${MEDIAPIPE_LOCAL_BASE}/models/${localRelative}`
    if (await assetExists(localUrl)) {
      return localUrl
    }
    return fallbackUrl
  }

  private async loadModels(): Promise<void> {
    if (this.poseLandmarker && this.faceLandmarker) return

    const wasmBase = await this.resolveWasmBase()
    const vision = await FilesetResolver.forVisionTasks(wasmBase)

    const [poseModelPath, faceModelPath] = await Promise.all([
      this.resolveModelPath('pose_landmarker_lite.task', OFFICIAL_POSE_MODEL),
      this.resolveModelPath('face_landmarker.task', OFFICIAL_FACE_MODEL),
    ])

    const pose = await PoseLandmarker.createFromOptions(vision, {
      baseOptions: { modelAssetPath: poseModelPath },
      runningMode: 'VIDEO',
      numPoses: 1,
      minPoseDetectionConfidence: 0.5,
      minPosePresenceConfidence: 0.5,
      minTrackingConfidence: 0.5,
    })

    let face: FaceLandmarker | null = null
    try {
      face = await FaceLandmarker.createFromOptions(vision, {
        baseOptions: { modelAssetPath: faceModelPath },
        runningMode: 'VIDEO',
        numFaces: 1,
        minFaceDetectionConfidence: 0.5,
        minFacePresenceConfidence: 0.5,
        minTrackingConfidence: 0.5,
      })
    } catch {
      // Face 模型不可用时允许仅依赖 Pose 关键点评分，仍保证诚实几何评分
      face = null
    }

    this.poseLandmarker = pose
    this.faceLandmarker = face
  }

  async start(options: BrowserPostureStartOptions = {}): Promise<{ ok: boolean; error: string | null }> {
    this.stop()
    this.onUpdate = options.onUpdate
    this.lastError = null
    this.lastTimestampMs = 0
    this.fallbackTracker.reset()
    this.initWorker()
    if (!this.postToWorker({ type: 'reset', maxWindowSize: 60 })) {
      this.latestSummary = this.fallbackTracker.getSummary()
    }

    if (typeof navigator === 'undefined' || !navigator.mediaDevices?.getUserMedia) {
      this.lastError = 'camera_unsupported'
      this.recordError(this.lastError)
      options.onError?.(this.lastError)
      return { ok: false, error: this.lastError }
    }

    try {
      this.stream = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: 'user' },
        audio: false,
      })
    } catch (err) {
      const name = err instanceof Error ? err.name : ''
      this.lastError =
        name === 'NotAllowedError' || name === 'PermissionDeniedError'
          ? 'camera_permission_denied'
          : name === 'NotFoundError'
            ? 'camera_not_found'
            : 'camera_open_failed'
      this.recordError(this.lastError)
      options.onError?.(this.lastError)
      return { ok: false, error: this.lastError }
    }

    const video = document.createElement('video')
    video.playsInline = true
    video.muted = true
    video.autoplay = true
    video.srcObject = this.stream
    this.videoEl = video

    if (this.previewEl) {
      this.previewEl.srcObject = this.stream
      this.previewEl.play().catch(() => {})
    }

    try {
      await video.play()
    } catch {
      this.stop()
      this.lastError = 'camera_open_failed'
      this.recordError(this.lastError)
      options.onError?.(this.lastError)
      return { ok: false, error: this.lastError }
    }

    try {
      await this.loadModels()
    } catch {
      this.stop()
      this.lastError = 'model_load_failed'
      this.recordError(this.lastError)
      options.onError?.(this.lastError)
      return { ok: false, error: this.lastError }
    }

    this.running = true
    const interval = Math.max(1000, options.checkIntervalMs ?? 2500)
    // 首帧尽快采样一次，避免短时间答题漏检
    window.setTimeout(() => {
      if (this.running) this.detectOnce()
    }, 600)
    this.timer = window.setInterval(() => {
      if (this.running) this.detectOnce()
    }, interval)

    return { ok: true, error: null }
  }

  private recordError(errorCode: string): void {
    this.fallbackTracker.setError(errorCode)
    if (!this.postToWorker({ type: 'error', error: errorCode })) {
      this.latestSummary = this.fallbackTracker.getSummary()
      this.onUpdate?.(this.latestSummary)
    }
  }

  private detectOnce(): void {
    if (!this.running || !this.videoEl || !this.poseLandmarker) return
    if (this.videoEl.readyState < 2) return

    const nowMs = Math.max(this.lastTimestampMs + 1, Math.floor(performance.now()))
    this.lastTimestampMs = nowMs

    try {
      const poseRes = this.poseLandmarker.detectForVideo(this.videoEl, nowMs)
      const faceRes = this.faceLandmarker
        ? this.faceLandmarker.detectForVideo(this.videoEl, nowMs)
        : null

      const poseLm = (poseRes.landmarks?.[0] ?? null) as LandmarkPoint[] | null
      const faceLm = (faceRes?.faceLandmarks ?? null) as LandmarkPoint[][] | null

      // 同步维护本地追踪器，确保 getScore() 即时返回准确结果
      const evalResult = this.fallbackTracker.recordFrame(poseLm, faceLm)
      const summary = this.fallbackTracker.getSummary()
      this.latestSummary = summary

      // 同步发送给 Web Worker 做离主线程统计更新
      if (!this.postToWorker({ type: 'frame', poseLandmarks: poseLm, faceLandmarksList: faceLm })) {
        if (evalResult) this.onUpdate?.(summary)
      }
    } catch {
      // 单帧推理异常跳过，保持已有统计诚实
    }
  }

  attachPreview(videoElement: HTMLVideoElement | null): void {
    this.previewEl = videoElement
    if (!videoElement) return
    if (this.stream) {
      videoElement.srcObject = this.stream
      videoElement.play().catch(() => {})
    } else {
      videoElement.srcObject = null
    }
  }

  getScore(): PostureResult {
    const summary = this.fallbackTracker.getSummary()
    if (!summary.available && this.lastError) {
      return { ...summary, error: this.lastError }
    }
    return summary
  }

  getStatus(): PostureResult {
    return this.latestSummary
  }

  isRunning(): boolean {
    return this.running
  }

  stop(): void {
    this.running = false
    if (this.timer !== null) {
      window.clearInterval(this.timer)
      this.timer = null
    }
    if (this.previewEl) {
      this.previewEl.srcObject = null
    }
    if (this.videoEl) {
      this.videoEl.srcObject = null
      this.videoEl = null
    }
    if (this.stream) {
      this.stream.getTracks().forEach((track) => track.stop())
      this.stream = null
    }
  }

  dispose(): void {
    this.stop()
    this.poseLandmarker?.close()
    this.poseLandmarker = null
    this.faceLandmarker?.close()
    this.faceLandmarker = null
    this.worker?.terminate()
    this.worker = null
  }
}

export const browserPosture = new BrowserPostureService()
