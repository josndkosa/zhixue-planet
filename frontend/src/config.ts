/**
 * 前端配置（Round 2 已彻底移除原本地 5050 Python 坐姿服务地址）
 */
export const MEDIAPIPE_LOCAL_BASE = import.meta.env.VITE_MEDIAPIPE_BASE || '/mediapipe'
export const POSTURE_PRIVACY_NOTE = '纯浏览器本地推理，视频帧绝不上传服务器'
