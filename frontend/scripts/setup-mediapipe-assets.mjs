/**
 * 智学星球 · MediaPipe 浏览器端 WASM & 模型资源准备脚本
 *
 * 用法：
 *   node scripts/setup-mediapipe-assets.mjs           # 复制本地 WASM 至 public/mediapipe/wasm
 *   node scripts/setup-mediapipe-assets.mjs --models  # 同时尝试下载轻量 .task 模型至 public/mediapipe/models
 */
import fs from 'node:fs'
import path from 'node:path'
import https from 'node:https'
import { fileURLToPath } from 'node:url'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const frontendRoot = path.resolve(__dirname, '..')
const wasmSrc = path.join(frontendRoot, 'node_modules', '@mediapipe', 'tasks-vision', 'wasm')
const wasmDest = path.join(frontendRoot, 'public', 'mediapipe', 'wasm')
const modelsDest = path.join(frontendRoot, 'public', 'mediapipe', 'models')

const MODEL_FILES = [
  {
    name: 'pose_landmarker_lite.task',
    url: 'https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/latest/pose_landmarker_lite.task',
  },
  {
    name: 'face_landmarker.task',
    url: 'https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/face_landmarker.task',
  },
]

function copyWasm() {
  if (!fs.existsSync(wasmSrc)) {
    console.error(`[ERROR] 未找到 WASM 目录: ${wasmSrc}，请先执行 npm install`)
    process.exit(1)
  }
  fs.mkdirSync(wasmDest, { recursive: true })
  const files = fs.readdirSync(wasmSrc)
  for (const file of files) {
    fs.copyFileSync(path.join(wasmSrc, file), path.join(wasmDest, file))
  }
  console.log(`[OK] 已复制 ${files.length} 个 MediaPipe WASM 文件到 ${wasmDest}`)
}

function downloadFile(url, dest) {
  return new Promise((resolve, reject) => {
    const req = https.get(url, (res) => {
      if (res.statusCode && res.statusCode >= 300 && res.statusCode < 400 && res.headers.location) {
        res.resume()
        downloadFile(res.headers.location, dest).then(resolve).catch(reject)
        return
      }
      if (res.statusCode !== 200) {
        res.resume()
        reject(new Error(`HTTP ${res.statusCode} while downloading ${url}`))
        return
      }
      const stream = fs.createWriteStream(dest)
      res.pipe(stream)
      stream.on('finish', () => {
        stream.close()
        resolve()
      })
      stream.on('error', reject)
    })
    req.on('error', reject)
  })
}

async function downloadModels() {
  fs.mkdirSync(modelsDest, { recursive: true })
  for (const model of MODEL_FILES) {
    const target = path.join(modelsDest, model.name)
    if (fs.existsSync(target) && fs.statSync(target).size > 1000) {
      console.log(`[SKIP] 模型已存在: ${model.name}`)
      continue
    }
    console.log(`[DOWN] 正在下载 ${model.name} ...`)
    try {
      await downloadFile(model.url, target)
      console.log(`[OK] 已保存: ${target}`)
    } catch (err) {
      if (fs.existsSync(target)) fs.unlinkSync(target)
      console.warn(`[WARN] 下载 ${model.name} 失败（运行时将自动尝试回退官方源）: ${err.message}`)
    }
  }
}

async function main() {
  copyWasm()
  if (process.argv.includes('--models')) {
    await downloadModels()
  } else {
    console.log('[INFO] 如需将模型文件托管到同源 public/mediapipe/models，请加参数 --models 运行')
  }
}

main()
