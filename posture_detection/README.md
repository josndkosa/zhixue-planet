# 坐姿检测旧版独立进程（已归档退役）

> **状态**：**已于 Round 2（P0-3 公网云原生升级）正式退役归档。**

## 退役原因

旧版 `posture_detection.py` 依赖运行 Python 的宿主机调用 `cv2.VideoCapture(0)` 打开本地硬件摄像头，并在 `http://localhost:5050` 暴露 HTTP 接口。该方案在公网部署场景下存在两大不可克服缺陷：

1. **云端服务器无用户摄像头**：`cv2.VideoCapture(0)` 无法访问远端学生/评委的本地设备；
2. **HTTPS Mixed Content 阻断**：前端部署至公网 HTTPS 域名后，浏览器会直接阻止向 `http://localhost:5050` 的非安全请求。

## 现行替代方案（纯浏览器本地推理）

现已由前端 `frontend/src/services/browserPosture.ts`（基于 `@mediapipe/tasks-vision` + `frontend/src/services/postureGeometry.ts` + `frontend/src/workers/posture.worker.ts`）完全替代：

- 直接通过浏览器原生 `navigator.mediaDevices.getUserMedia({ video: true })` 获取本地画面；
- **纯浏览器本地推理，视频帧绝不上传服务器**；
- 等价移植原有肩膀水平度、头部偏移、身体弯曲与面部朝向专注度 0~100 几何评分公式与多帧平滑逻辑；
- 无摄像头/未授权/模型加载失败时严格诚实降级为 `N/A`（综合分 = 考试分），绝不伪造分数；
- 同源静态资源准备命令（位于 `项目代码/frontend/`）：
  ```bash
  node scripts/setup-mediapipe-assets.mjs           # 复制本地 WASM 至 public/mediapipe/wasm
  node scripts/setup-mediapipe-assets.mjs --models  # 可选：同时缓存轻量 .task 模型至 public/mediapipe/models
  ```

本目录仅作历史方案存档保留，日常开发与公网部署均无需启动此进程。
