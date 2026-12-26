/// <reference lib="webworker" />
import {
  PostureScoreTracker,
  type LandmarkPoint,
  type PostureResult,
} from '../services/postureGeometry'

export type PostureWorkerRequest =
  | { type: 'reset'; maxWindowSize?: number }
  | {
      type: 'frame'
      poseLandmarks: LandmarkPoint[] | null
      faceLandmarksList: LandmarkPoint[][] | null
    }
  | { type: 'summary' }
  | { type: 'error'; error: string | null }

export type PostureWorkerResponse = {
  type: 'summary'
  result: PostureResult
}

let tracker = new PostureScoreTracker(60)

self.onmessage = (event: MessageEvent<PostureWorkerRequest>) => {
  const msg = event.data
  if (!msg) return

  if (msg.type === 'reset') {
    tracker = new PostureScoreTracker(msg.maxWindowSize ?? 60)
    self.postMessage({ type: 'summary', result: tracker.getSummary() } satisfies PostureWorkerResponse)
    return
  }

  if (msg.type === 'error') {
    tracker.setError(msg.error)
    self.postMessage({ type: 'summary', result: tracker.getSummary() } satisfies PostureWorkerResponse)
    return
  }

  if (msg.type === 'frame') {
    tracker.recordFrame(msg.poseLandmarks, msg.faceLandmarksList)
    self.postMessage({ type: 'summary', result: tracker.getSummary() } satisfies PostureWorkerResponse)
    return
  }

  if (msg.type === 'summary') {
    self.postMessage({ type: 'summary', result: tracker.getSummary() } satisfies PostureWorkerResponse)
  }
}
