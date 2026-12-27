# 智学星球（v2.1）— 个性化多智能体学习与实训平台

## 项目简介

智学星球是一个基于 OpenAI 兼容大模型接口（默认 `DeepSeek Chat`，支持 `main / fast` 大小模型分层路由）的高等教育个性化学习多智能体系统。系统由 **7 个专业化智能体 + 1 个协同编排器** 组成，围绕「画像分析 → 受控生成 → 并行质疑 → 局部补丁修正 → 硬规则终审 → 学情决策」构建完整闭环，覆盖 9 类学习资源、自适应路径规划、页内互动微测验、双画像实时并发对比实验室（`/arena`）、自助知识库质检入库流水线与禁网隔离容器代码沙箱。

## 数据授权声明

仓库中的部分用户数据为团队内部演示数据，仅用于比赛演示，已获相关成员授权；正式部署前应替换为占位或脱敏数据。

## 核心架构特性（v2.1）

### 1. 并行补丁辩论引擎 + 大小模型分层路由
- **7 个智能体 + 1 个协调器**：画像分析师、路径规划师、资源生成师、质疑专家、内容审核裁判、智能导师、评估分析师，统一继承 `BaseAgent` 并按 `tier="main" | "fast"` 分层路由与收紧 `max_tokens`。
- **统一受控生成网关**：对话（`POST /api/chat/send`）与非对话入口（`POST /api/resources/generate`）共同复用 `orchestrator.generate_verified_resource()`，确保所有入口均装载用户 8 维画像、知识库切片与辩论终审硬规则。
- **双维并行核查 + 局部补丁修正（Surgical Patch）**：高风险资源（`document` / `code_case` / `reading_material` / `quiz`）初稿完成后，通过 `asyncio.gather` 并行执行事实核查与学情规范核查；`high <= 3` 时仅生成 JSON 局部补丁并由 Python 确定性替换 + 硬规则毫秒级放行（超限或定位失败自动回退全文重写 + `ReviewAgent` 矛盾检测终审）。

### 2. 前瞻滑动缓冲真流式风控（`SafeStreamBuffer`）
- 彻底移除未使用的 WebSocket 死链路，全站统一收敛至 **SSE**。
- 普通答疑接通真 token 流式输出，并通过 `SafeStreamBuffer(holdback_chars=20)` 对敏感词与学术白名单（如「多臂赌博机」「彩票假设」「诈骗检测」）做前瞻缓冲延迟判定：学术词零误杀，违规词触发 `revoke` 撤回协议零上屏。
- 后台 `asyncio.Queue` 实时推送 `pipeline_step`（含各阶段真实毫秒耗时），资源卡片内展示清爽的条目化修订溯源卡。

### 3. 自助知识库质检入库流水线 + BM25 / Embedding RRF 混合检索
- 支持在 `/admin/knowledge-base` 上传 `.md`、`.txt`、`.docx` 及原生文本型 `.pdf`（严格拦截纯图片扫描件），经过 **「解析切片（400~900 字）→ 确定性质量评分（`good/warn/bad`）→ 预览微调/考点抽取 → 一键发布（`Draft → Published`）」** 闸门上线。
- 当前已启用 **3 个领域共 14 章内置知识库**：`ai_intro`（人工智能导论 8 章）、`ai_engineering`（AI 工程应用技能 3 章，合计 AI 领域 **11 章**）与跨学科 `industrial_iot`（工业互联网与设备预测性维护实训 3 章 + 15 道考题种子）。
- `kb.search()` 支持按 `domain_id` 严格隔离检索（仅检索 `published` 领域），采用 **中文 2-gram BM25 + OpenAI 兼容 Embedding 向量 RRF（$k=60$）混合检索**；未配置 Embedding 接口或网络不可达时自动无感退化为纯 BM25。

### 4. 学习留存闭环与双画像实时并发对比实验室（`/arena`）
- **数据库单源真相（SSOT）**：课程、课时、题库、考试记录、学习活动与已完成学习路径统一以后端数据库为准；内置 `lmc`（P1 本科 CS）、`zxl`（P2 零基础跨专业）、`cyc`（P3 在职转岗）三类典型画像演示种子。
- **页内互动测验卡**：`quiz` / `exercises` 资源支持卡片内直接点选作答、即时判分展开解析、自动回流更新掌握度，并按阈值（`<60%` / `>=85%`）一键触发降维重讲或进阶挑战。
- **资源中心（`/resources`）与画像手动校准**：支持 9 类历史资源聚合检索/导出；学习路径节点直接挂接定制资源生成；`PUT /api/profile/calibrate` 支持手动校准画像并标记 `evidence="用户手动校准"`。
- **`/arena` 双画像实时并发对比实验室**：通过 `POST /api/chat/arena-compare`（双路独立 `trace_scope` SSE）并发生成同一命题的左右对比产物，并提供标注时间戳与模型签名的历史基准归档（`/api/chat/arena-gallery`）。

### 5. 浏览器端本地 MediaPipe 坐姿推理（已退役 `5050` 独立进程）
- 使用 `@mediapipe/tasks-vision` 在前端 Web Worker（`src/workers/posture.worker.ts` + `src/services/browserPosture.ts`）内本地完成姿态与面部朝向评分，**视频帧绝不上传服务器**，公网 HTTPS 域名即开即用，彻底告别旧版宿主机 `5050` Python 进程。
- 若摄像头未授权/无设备或模型未加载，严格遵循诚实降级原则标记 `postureAvailable = false`（综合分 = 考试分，前端显示 `N/A`，绝不伪造分数）。

### 6. 禁网隔离容器代码沙箱（支持 CPU `torch` / `scikit-learn`）
- 新增 `sandbox/Dockerfile` 与 `backend/app/services/code_sandbox.py`：先经静态 AST 预检拦截危险导入与系统调用，再通过受控 Docker 容器施加 `--network=none`、`--read-only`、`--tmpfs /tmp:rw,noexec,nosuid,size=16m`、`--memory=512m`、`--cpus=0.5`、`--pids-limit=32`、`--cap-drop=ALL`、`--security-opt=no-new-privileges`、UID `65534`、5 秒硬超时与 16KB 合并输出截断。
- 前端 Python 代码块（`InteractivePythonBlock`）支持在线微调、恢复原代码、一键沙箱运行与深色仿真终端展示；**当宿主机未启动 Docker 沙箱容器时，严格返回 `sandbox_unavailable`，绝不在宿主机裸跑用户代码。**

### 7. 公网云原生运维、评测消融与数据合规闭环
- **三段式短事务 + 双驱动兼容**：`POST /api/chat/send` 在 SSE 推理期零数据库连接占用；支持 SQLite（WAL 本地零配置）与 PostgreSQL（`asyncpg` 连接池）双向兼容迁移。
- **公网分级限流**：`app/core/rate_limit.py` 对高消耗 LLM 接口与代码沙箱接口分别执行滑动窗口限流（超限返回 HTTP `429` 与 `Retry-After`）。
- **全链路可观测性**：`GET /api/health/full` 并发探测数据库、知识库、大小模型路由、代码沙箱与 MediaPipe 本地资源五维状态（状态灯公开，耗时/配置明细与 Token/P50/P95/局部补丁命中率限管理员），在 `/admin` 首页实时可视化。
- **评测与消融看板**：已扩容至 **108 例跨三领域评测矩阵**（`backend/data/eval_cases_v2_96.json`，0 幻觉下 95% 单侧置信上界 `2.74% < 3.3%`）及 4 档标准消融引擎（`/admin/evaluation`）。
- **合规治理**：落地 `AdminAuditLog` 操作审计流水（`/admin/audit-logs`）、用户自助 JSON 数据导出（`GET /api/profile/export-my-data`，排除密码哈希）与带内置演示账号防删保护锁的自助注销（`DELETE /api/auth/deactivate-me`）。

## 项目结构

```text
项目代码/
├── docker-compose.yml            # PostgreSQL + FastAPI + Nginx + sandbox-runner 编排
├── deploy/nginx.conf             # 反向代理（SSE 禁用缓冲 + /mediapipe/ 强缓存）
├── sandbox/                      # 禁网限额代码沙箱镜像（CPU torch / sklearn / numpy / pandas）
├── frontend/                     # React 18 + TypeScript + Vite 前端
│   ├── scripts/setup-mediapipe-assets.mjs  # 可选：准备本地同源 WASM 与 .task 模型
│   └── src/
│       ├── components/           # Chat / Resources（含 InteractivePythonBlock）/ Admin / Common
│       ├── pages/                # 公开页 / Arena / Resources / Learning / Exam / Report / Profile / Admin
│       ├── services/             # api.ts / browserPosture.ts / postureGeometry.ts
│       └── workers/              # posture.worker.ts（纯浏览器本地坐姿推理）
├── backend/                      # FastAPI 后端
│   ├── Dockerfile
│   ├── app/
│   │   ├── api/                  # auth / chat / arena / profile / resources / learning / admin* / health
│   │   ├── agents/               # 7 个智能体 + base.py + orchestrator.py
│   │   ├── core/                 # security / safety(SafeStreamBuffer) / rate_limit
│   │   ├── db/                   # SQLite/PG 双驱动连接、dialect-aware 迁移与种子
│   │   ├── models/               # 13 张核心 SQLAlchemy ORM 表（含 AdminAuditLog）
│   │   └── services/             # knowledge_base / kb_ingestion / code_sandbox / observability / eval_metrics / audit / adaptive / xinghuo
│   ├── knowledge_base/           # 已发布：ai_intro(8章) / ai_engineering(3章) / industrial_iot(3章)
│   ├── data/                     # 历史评测报告 + eval_cases_v2_96.json（108 例矩阵）
│   ├── scripts/                  # run_evaluation.py / generate_eval_cases_v2.py
│   └── tests/                    # 28 个回归测试文件（pytest 214 passed）
└── posture_detection/            # 旧版 5050 Python 坐姿进程（已由前端本地推理替代归档）
```

## 快速开始

### 方式一：本地开发启动

**1. 准备后端环境与配置**

```bash
cd backend
python -m venv venv
# Windows: venv\Scripts\activate  |  Linux/Mac: source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # 填入 DEEPSEEK_API_KEY 与 SECRET_KEY
```

可选配置（留空自动优雅降级，不影响主链路启动）：
- 大小模型分层：`LLM_MAIN_MODEL`、`LLM_FAST_MODEL`（留空回退 `DEEPSEEK_*`）
- 混合检索向量：`EMBEDDING_API_KEY`、`EMBEDDING_BASE_URL`、`EMBEDDING_MODEL`（留空回退纯 BM25）
- 代码沙箱：宿主机直跑后端时，如需激活在线 Python 沙箱，请先构建镜像：
  ```bash
  docker build -t zhixue-sandbox:latest ./sandbox
  ```
  未构建或未启动 Docker 时，前端点击运行将诚实返回 `sandbox_unavailable`。

**2. 启动后端与前端**

```bash
# 终端 1：后端（http://localhost:8000）
cd backend
python main.py

# 终端 2：前端（http://localhost:5173）
cd frontend
npm install
# 可选：准备本地同源 MediaPipe WASM 与轻量模型
node scripts/setup-mediapipe-assets.mjs --models
npm run dev
```

### 方式二：Docker Compose 公网一键部署

```bash
cp backend/.env.example backend/.env
# 编辑 backend/.env：填写 DEEPSEEK_API_KEY、SECRET_KEY 与生产参数

docker compose up -d --build
```

默认编排 `postgres:16-alpine`、`backend`（PostgreSQL + 三段式短事务 + 限流）、`frontend`（Nginx 已对 `/api/chat/send` 与 `/api/chat/arena-compare` 关闭 SSE 缓冲）与 `sandbox-runner` 镜像服务。

> **安全说明**：全容器 `docker-compose` 模式下，为防止容器逃逸风险，默认**未**向 `backend` Web 容器挂载宿主机 `/var/run/docker.sock`，因此沙箱调用会自动走诚实降级（返回 `sandbox_unavailable`）；如需在全容器生产环境启用代码沙箱，请通过受限权限的 Docker Socket Proxy 接入或改用独立隔离执行节点。

### 自动化测试与评测命令

```bash
# 后端全量回归测试（28 个测试文件，214 用例）
cd backend && pytest -v

# 前端单测与生产打包
cd frontend
node src/services/browserPosture.test.mjs
node src/components/Resources/badgeLogic.test.mjs
npm run build

# 108 例评测矩阵离线统计核算（无需 API Key）
cd backend && python scripts/run_evaluation.py --dry-verify
```

## 默认演示账号

| 账号 | 密码 | 角色 / 画像类型 |
|---|---|---|
| `lmc` | `123` | 学生（P1 本科 CS 就业进阶型） |
| `zxl` | `123` | 学生（P2 非 CS 工科零基础型） |
| `cyc` | `123` | 学生（P3 在职转岗实操型） |
| `admin` | `123` | 管理员（内置演示账号均受防自助注销保护） |

## 开源项目与许可协议声明

- **后端**：FastAPI (MIT)、Uvicorn (BSD-3-Clause)、SQLAlchemy (MIT)、aiosqlite (MIT)、asyncpg (Apache-2.0)、Pydantic (MIT)、aiohttp (Apache-2.0)、httpx (BSD-3-Clause)、numpy (BSD-3-Clause)、PyMuPDF (AGPL/Commercial，注意合规选型)、python-docx (MIT)、python-jose (MIT)、bcrypt (Apache-2.0)、python-dotenv (BSD-3-Clause)
- **前端**：React (MIT)、Vite (MIT)、TypeScript (Apache-2.0)、Tailwind CSS (MIT)、Zustand (MIT)、React Router (MIT)、axios (MIT)、react-markdown (MIT)、remark-gfm (MIT)、Mermaid (MIT)、Recharts (MIT)、react-syntax-highlighter (MIT)、@mediapipe/tasks-vision (Apache-2.0)、lucide-react (ISC)、GSAP / @gsap/react（GreenSock 自有许可协议，请按官网条款复核）
- **沙箱镜像**：PyTorch CPU (BSD-3-Clause)、scikit-learn (BSD-3-Clause)、pandas (BSD-3-Clause)、numpy (BSD-3-Clause)

## 许可证

本项目仅供学习和比赛使用。
