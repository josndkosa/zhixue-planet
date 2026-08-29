# 智学星球 - 基于大模型的个性化资源生成与学习多智能体系统

## 项目简介

智学星球是一个基于大语言模型（DeepSeek Chat，OpenAI 兼容接口）的高等教育个性化学习多智能体系统。系统通过5个专业化智能体的协作，为学生提供对话式画像构建、7类资源生成、个性化路径规划、苏格拉底式智能辅导、AI姿态检测考试等功能，真正实现"因材施教"的数字化落地。

## 数据授权声明

仓库中的部分用户数据为团队内部演示数据，仅用于比赛演示，已获相关成员授权；正式部署前应替换为占位或脱敏数据。

## 核心功能

### 1. 对话式学习画像自主构建
- 通过自然语言对话自动抽取特征
- 构建包含8个维度的动态学生画像
- 支持画像的随学随新

### 2. 多智能体协同的资源生成
- **画像分析师**：构建和更新学生学习画像
- **资源生成师**：生成7种类型学习资源（讲解文档 / 思维导图 / 练习题目 / 拓展阅读 / 教学视频脚本 / 代码实操案例 / HTML5 教学动画）
- **路径规划师**：规划个性化学习路径
- **智能导师**：解答学习问题
- **评估分析师**：评估学习效果

### 3. 个性化学习路径规划
- 基于学生画像规划最优学习路径
- 明确学习步骤和顺序
- 支持动态调整和进度追踪

### 4. RAG知识库检索（防幻觉）
- 内置8章人工智能导论知识库
- BM25关键词检索，内容注入Agent prompt
- 回答标注引用来源，确保内容准确
- 无真实学习数据时评估智能体明确说明，不编造评分

### 5. 内容安全过滤
- 输入 / 输出双向敏感词检测
- 覆盖对话、资源生成、路径规划、分层提示、WebSocket 全部入口
- 对课程术语（如多臂赌博机、反诈骗模型）设白名单，避免误杀教学内容

### 6. 智能辅导（加分项）
- 苏格拉底式引导教学
- 三层渐进提示（方向→线索→近答案）
- 多模态解答（文字、Mermaid图解、Python代码）

### 7. 考试系统与AI姿态检测（加分项）
- 多题型考试（选择/判断/简答）
- MediaPipe姿态检测实时评分
- 综合分 = 考试分×0.7 + 姿态分×0.3

### 8. 学习效果评估（加分项）
- 基于真实学习记录与测验成绩分析（跨次按知识维度聚合，定位薄弱点）
- 知识掌握度评估、优势/薄弱点/改进建议
- 在「学习仪表盘」点击「生成评估报告」触发

## 技术栈

### 前端
- **框架**：React 18 + TypeScript
- **构建工具**：Vite
- **UI框架**：Tailwind CSS
- **状态管理**：Zustand
- **路由**：React Router
- **Markdown渲染**：react-markdown

### 后端
- **框架**：FastAPI
- **语言**：Python 3.11+
- **数据库**：SQLite + SQLAlchemy
- **AI模型**：DeepSeek Chat（OpenAI兼容接口）
- **姿态检测**：MediaPipe（姿态+面部关键点）

## 项目结构

```
zhixue-planet/
├── frontend/                    # 前端项目
│   ├── src/
│   │   ├── components/         # UI组件
│   │   ├── pages/              # 页面
│   │   ├── services/           # API服务
│   │   ├── store/              # 状态管理
│   │   └── utils/              # 工具函数
│   ├── package.json
│   └── vite.config.ts
│
├── backend/                     # 后端项目
│   ├── app/
│   │   ├── api/                # API路由
│   │   ├── agents/             # 多智能体系统
│   │   ├── models/             # 数据模型
│   │   ├── services/           # 业务服务
│   │   └── db/                 # 数据库配置
│   ├── knowledge_base/         # 知识库
│   ├── requirements.txt
│   └── main.py
│
├── posture_detection/           # AI 姿态检测（独立进程，考试时启动）
│
└── ../项目文档/                 # 配套文档
```

## 快速开始

### 1. 环境准备

**后端环境：**
```bash
cd backend
python -m venv venv
# Windows
venv\Scripts\activate
# Linux/Mac
source venv/bin/activate

pip install -r requirements.txt
```

**前端环境：**
```bash
cd frontend
npm install
```

### 2. 配置环境变量

复制 `backend/.env.example` 为 `backend/.env`，填入DeepSeek API配置：

```
DEEPSEEK_API_KEY=your_api_key
DEEPSEEK_MODEL=deepseek-chat
```

### 3. 启动服务

**启动后端：**
```bash
cd backend
python main.py
```

后端服务将在 http://localhost:8000 启动

**启动前端：**
```bash
cd frontend
npm run dev
```

前端服务将在 http://localhost:5173 启动

### 4. 访问系统

打开浏览器，访问 http://localhost:5173

## 使用说明

### 开始学习
1. 访问首页，了解系统功能
2. 点击"开始学习"进入对话页面
3. 与AI助手对话，告诉它你想学什么
4. 系统会自动构建你的学习画像
5. 请求生成各种学习资源
6. 在"学习中心"查看学习路径和资源

### 生成资源
在对话中直接请求：
- "帮我生成一份机器学习的学习文档"
- "给我出几道练习题"
- "生成一个思维导图"
- "给我一个代码案例"

### 查看画像
点击"个人中心"查看你的学习画像，包含8个维度的学习特征分析。

## 知识库

系统内置人工智能导论课程知识库，包含8个章节：
1. 人工智能概述
2. 搜索算法
3. 知识表示
4. 机器学习基础
5. 深度学习
6. 自然语言处理
7. 计算机视觉
8. 强化学习

## 文档

配套文档见 `../项目文档/` 目录：
- 需求分析.docx
- 系统设计.docx
- 测试报告.docx
- 用户手册.docx
- 竞赛技术文档.docx
- 智学星球_作品设计实现方案.docx

## 开发工具说明

本项目使用以下AI辅助工具：
- **Claude Code**：用于代码生成、调试和优化
- **DeepSeek Chat**：核心AI能力提供（LLM）
- **MediaPipe**：姿态检测（计算机视觉）

## 开源项目与许可协议声明

本项目使用了以下开源项目，均遵循其各自的许可协议：

### 后端

| 项目 | 来源 | 协议 |
|------|------|------|
| FastAPI | https://github.com/fastapi/fastapi | MIT |
| Uvicorn | https://github.com/encode/uvicorn | BSD-3-Clause |
| SQLAlchemy | https://github.com/sqlalchemy/sqlalchemy | MIT |
| aiosqlite | https://github.com/omnilib/aiosqlite | MIT |
| Pydantic | https://github.com/pydantic/pydantic | MIT |
| aiohttp | https://github.com/aio-libs/aiohttp | Apache-2.0 |
| httpx | https://github.com/encode/httpx | BSD-3-Clause |
| python-jose | https://github.com/mpdavis/python-jose | MIT |
| bcrypt | https://github.com/pyca/bcrypt | Apache-2.0 |
| python-dotenv | https://github.com/theskumar/python-dotenv | BSD-3-Clause |

### 前端

| 项目 | 来源 | 协议 |
|------|------|------|
| React | https://github.com/facebook/react | MIT |
| Vite | https://github.com/vitejs/vite | MIT |
| TypeScript | https://github.com/microsoft/TypeScript | Apache-2.0 |
| Tailwind CSS | https://github.com/tailwindlabs/tailwindcss | MIT |
| Zustand | https://github.com/pmndrs/zustand | MIT |
| React Router | https://github.com/remix-run/react-router | MIT |
| axios | https://github.com/axios/axios | MIT |
| react-markdown | https://github.com/remarkjs/react-markdown | MIT |
| remark-gfm | https://github.com/remarkjs/remark-gfm | MIT |
| Mermaid | https://github.com/mermaid-js/mermaid | MIT |
| Recharts | https://github.com/recharts/recharts | MIT |
| react-syntax-highlighter | https://github.com/react-syntax-highlighter/react-syntax-highlighter | MIT |
| lucide-react | https://github.com/lucide-icons/lucide | ISC |
| clsx | https://github.com/lukeed/clsx | MIT |
| tailwind-merge | https://github.com/dcastil/tailwind-merge | MIT |

### AI / 计算机视觉

| 项目 | 来源 | 协议 |
|------|------|------|
| MediaPipe | https://github.com/google-ai-edge/mediapipe | Apache-2.0 |

### 需团队按官方条款复核的依赖

| 项目 | 来源 | 说明 |
|------|------|------|
| GSAP / @gsap/react | https://github.com/greensock/GSAP | 采用 GreenSock 自有许可协议（非 MIT），使用前请按官网条款确认适用范围 |
| Geist 字体 | https://github.com/vercel/geist-font | 字体文件采用 SIL Open Font License，请确认随包分发要求 |

## 许可证

本项目仅供学习和比赛使用。

---

**智学星球** - 让学习更智能，让教育更个性化
