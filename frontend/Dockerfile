# 构建阶段
FROM node:20-alpine AS builder

WORKDIR /app

COPY package*.json ./
RUN npm ci --no-audit --no-fund

COPY . .
# 将 @mediapipe/tasks-vision 的 WASM 资源复制至 public/mediapipe/wasm 实现同源托管
RUN node scripts/setup-mediapipe-assets.mjs || true
RUN npm run build

# 运行阶段（Nginx 静态托管 + 反向代理 + SSE 禁用缓冲）
FROM nginx:1.27-alpine

COPY --from=builder /app/dist /usr/share/nginx/html
EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
