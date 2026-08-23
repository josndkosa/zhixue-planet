# 后台管理系统重构 · A 阶段 — 实施 Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 后端 `admin.py` 873 行拆为 8 个模块；前端 `UsersPage.tsx` 抽出 `UserExamRecordsModal`。外部 API 响应格式保持不变（前端 0 行为改动）。

**Architecture:** 后端采用 package 模式（`admin/` 目录聚合 8 个子 router；`admin.py` 改为 ~5 行 re-export）；新加 `admin_endpoint` 装饰器统一处理 `IntegrityError → 409`（同时修复隐藏 bug：重复 username 现在是 500 应为 409）。前端 `UsersPage` 把"考试记录 modal"（127 行 JSX + 3 个 state）抽出为独立组件，状态由 modal 自管。

**Tech Stack:** Python 3.11+ / FastAPI 0.109+ / SQLAlchemy 2.0 async / Pydantic v2 / `functools.wraps` / React 18 + TypeScript / Recharts / 已有 `AdminModal` 组件。

**Spec:** `docs/superpowers/specs/2026-08-23-admin-refactor-phase-A-design.md`

---

## File Structure

**新增 11 个文件 + 改 2 个文件**：

```
backend/app/api/
  admin.py                       # 873 行 → ~5 行 (re-export)
  admin/
    __init__.py                  # 聚合 8 个 router（spec §3.2）
    _deps.py                     # get_or_404（spec §3.2）
    _errors.py                   # admin_endpoint 装饰器 + AdminError（spec §3.2）
    stats.py                     # 5 个
    profiles.py                  # 1 个
    sessions.py                  # 2 个
    records.py                   # 2 个
    resources.py                 # 2 个
    users.py                     # 5 个
    questions.py                 # 4 个
    courses.py                   # 7 个

frontend/src/components/Admin/
  UserExamRecordsModal.tsx       # 新建（从 UsersPage 抽出 ~127 行 JSX + 3 state）

frontend/src/pages/Admin/
  UsersPage.tsx                  # 327 行 → ~200 行（删 modal + Recharts import）
```

---

## Commit 策略

按 "one logical change per commit"，**2 个 commit**（后端 1 + 前端 1）：

| # | 类型 | 内容 | 文件数 |
|---|---|---|---|
| 1 | `refactor(backend)` | admin.py 873 行拆为 8 模块（phase A 完成）| 13 文件（12 新增 + 1 改）|
| 2 | `refactor(frontend)` | UsersPage 抽 UserExamRecordsModal（spec §3.6）| 2 文件（1 新增 + 1 改）|

**理由**（与用户对齐后决策）：

1. 符合 AGENTS.md "one logical change per commit"——后端拆子文件本身就是 1 个 logical change（"把 admin.py 拆为模块"），中间步骤不是独立 commit 单位
2. 后端 commit 之间用 `python -c "from app.api.admin import router; print(len(router.routes))"` 验证即可，**不 commit**——见每步通用验证
3. 2 个 commit 足够小（不像 10 commit 琐碎，也不像 1 commit 过大），便于 bisect 和回滚
4. 实施过程中 admin.py 与 admin/ 包**同时存在会 broken**（Python 优先加载 package 而子文件未就绪）——所以 admin.py re-export 必须在 commit 1 同步提交

db 文件按 `86eb1ce0` 授权跟随 commit。

**重要**："每步验证 routes 数 = 31" 保留作为**检查点**，但只在 commit 1 **完成后**才跑（中间 working tree broken）。

---

## 每步通用验证

### 后端**中间检查点**（实施过程中，working tree 可能 broken）

```bash
cd backend
python -c "from app.api.admin import router; print(len(router.routes))"
# 中间可能 ImportError（admin/ 包正在构建中），属预期
# commit 1 完成后必须输出 31（endpoint 累计）
```

### 后端**commit 1 后**（必跑，spec §5 验收）

```bash
cd backend
python -c "from app.api.admin import router; print(len(router.routes))"
# 必须输出 31

# 启动后端验证
python main.py &
PID=$!
sleep 3
curl http://127.0.0.1:8000/docs  # 应返回 HTML
kill $PID
# 检查启动日志无未捕获异常
```

### 前端**commit 2 后**（必跑，spec §5 验收）

```bash
cd frontend
npx tsc --noEmit       # 0 errors
npm run build          # exit 0
```

---

## Task 1: 后端基础设施层

新建 `backend/app/api/admin/` 目录，创建 3 个文件。

- [ ] **Step 1.1**: 创建 `backend/app/api/admin/_deps.py`，内容见 spec §3.2。
- [ ] **Step 1.2**: 创建 `backend/app/api/admin/_errors.py`，内容见 spec §3.2。
- [ ] **Step 1.3**: 创建 `backend/app/api/admin/__init__.py`，内容见 spec §3.2（包含 8 个 import + for 循环；stats/profiles/sessions/records/resources/users/questions/courses 8 个 router）。
- [ ] **Step 1.4**: 验证 — 预期 ImportError（子文件还不存在）
  ```bash
  cd backend && python -c "from app.api.admin import router"
  # 预期：ImportError: cannot import name 'stats_router' from partially initialized module
  ```
- [ ] **Step 1.5**: **不改 admin.py**——commit 1 时统一改（避免 Python module/package 同名冲突导致 working tree broken）

---

## Task 2: stats.py（5 个统计接口）

- [ ] **Step 2.1**: 读 `backend/app/api/admin.py` line 466-629（`stats_overview` / `stats_exam` / `stats_learning` / `stats_trends` / `stats_exam_detail`）原函数体。
- [ ] **Step 2.2**: 创建 `backend/app/api/admin/stats.py`，套用 spec §3.3 子文件结构模板：
  - imports（含 `_deps` / `_errors` / `get_current_admin` / `get_db` / 必要的 models + sqlalchemy + pydantic）
  - `router = APIRouter()`
  - 复制 5 个 endpoint 函数体，**每个套上 `@admin_endpoint`**
  - schemas 留在此文件
- [ ] **Step 2.3**: 验证 routes 数（应该 5 个 endpoint）
  ```bash
  cd backend && python -c "from app.api.admin.stats import router; print(len(router.routes))"
  # 预期：5
  ```

**Commit 2**:
```bash
git add backend/app/api/admin/stats.py
git commit -m "refactor(backend): admin stats 模块拆分

- 从 admin.py 抽出 5 个 stats 接口到 admin/stats.py
- 每个 endpoint 套 @admin_endpoint 装饰器（IntegrityError → 409）
- schemas 就地放置（无外部 import）

验证: admin.stats.router 有 5 个 routes"
```

---

## Task 3: profiles.py（1 个接口）

- [ ] **Step 3.1**: 读 `backend/app/api/admin.py` line 842-870（`list_profiles`）原函数体。
- [ ] **Step 3.2**: 创建 `backend/app/api/admin/profiles.py`，套模板。
- [ ] **Step 3.3**: 验证 routes 数（1 个）。

**Commit 3**:
```bash
git add backend/app/api/admin/profiles.py
git commit -m "refactor(backend): admin profiles 模块拆分

- 抽出 GET /admin/profiles 到 admin/profiles.py
- 套 @admin_endpoint"
```

---

## Task 4: sessions.py（2 个接口）

- [ ] **Step 4.1**: 读 `backend/app/api/admin.py` line 754-841（`list_chat_sessions` / `get_session_messages`）原函数体。
- [ ] **Step 4.2**: 创建 `backend/app/api/admin/sessions.py`，套模板。
- [ ] **Step 4.3**: 验证 routes 数（2 个）。

**Commit 4**:
```bash
git add backend/app/api/admin/sessions.py
git commit -m "refactor(backend): admin sessions 模块拆分

- 抽出 GET /admin/chat-sessions + GET /admin/chat-sessions/{id}/messages 到 admin/sessions.py
- 套 @admin_endpoint"
```

---

## Task 5: records.py（2 个接口）

- [ ] **Step 5.1**: 读 `backend/app/api/admin.py` line 696-752（`save_exam_record` / `get_user_exam_records`）原函数体。
- [ ] **Step 5.2**: 创建 `backend/app/api/admin/records.py`，套模板。
- [ ] **Step 5.3**: 验证 routes 数（2 个）。

**Commit 5**:
```bash
git add backend/app/api/admin/records.py
git commit -m "refactor(backend): admin records 模块拆分

- 抽出 POST /admin/exam-records + GET /admin/exam-records/{user_id} 到 admin/records.py
- 套 @admin_endpoint"
```

---

## Task 6: resources.py（2 个接口）

- [ ] **Step 6.1**: 读 `backend/app/api/admin.py` line 631-694（`list_resources` / `delete_resource_admin`）原函数体。
- [ ] **Step 6.2**: 创建 `backend/app/api/admin/resources.py`，套模板。
- [ ] **Step 6.3**: 验证 routes 数（2 个）。

**Commit 6**:
```bash
git add backend/app/api/admin/resources.py
git commit -m "refactor(backend): admin resources 模块拆分

- 抽出 GET /admin/resources + DELETE /admin/resources/{id} 到 admin/resources.py
- 套 @admin_endpoint"
```

---

## Task 7: users.py（5 个接口）

- [ ] **Step 7.1**: 读 `backend/app/api/admin.py` line 108-214（5 个用户接口）原函数体。
- [ ] **Step 7.2**: 创建 `backend/app/api/admin/users.py`，套模板。
  - schemas：`UserUpdate` / `PasswordReset` 留在此文件
  - 注意：原 admin.py 没有用户重复 username 的 catch（spec §决策1 已确认 0 冲突），装饰器是净改进
- [ ] **Step 7.3**: 验证 routes 数（5 个）。

**Commit 7**:
```bash
git add backend/app/api/admin/users.py
git commit -m "refactor(backend): admin users 模块拆分

- 抽出 5 个用户接口到 admin/users.py（list/detail/update/reset-password/toggle-active）
- UserUpdate/PasswordReset schemas 就地放置
- 套 @admin_endpoint（净改进：重复 username 创建现在变 409 而非 500）"
```

---

## Task 8: questions.py（4 个接口）

- [ ] **Step 8.1**: 读 `backend/app/api/admin.py` line 216-313（4 个题库接口 + `_question_to_dict` helper）原函数体。
- [ ] **Step 8.2**: 创建 `backend/app/api/admin/questions.py`，套模板。
  - schemas：`QuestionCreate` / `QuestionUpdate` 留在此文件
  - `_question_to_dict` helper 一并搬入
- [ ] **Step 8.3**: 验证 routes 数（4 个）。

**Commit 8**:
```bash
git add backend/app/api/admin/questions.py
git commit -m "refactor(backend): admin questions 模块拆分

- 抽出 4 个题库接口到 admin/questions.py（list/create/update/delete）
- _question_to_dict helper 一并搬入
- QuestionCreate/Update schemas 就地放置
- 套 @admin_endpoint"
```

---

## Task 9: courses.py（7 个接口）

- [ ] **Step 9.1**: 读 `backend/app/api/admin.py` line 315-464（7 个课程 + 课时接口）原函数体。
- [ ] **Step 9.2**: 创建 `backend/app/api/admin/courses.py`，套模板。
  - schemas：`CourseCreate` / `CourseUpdate` / `PathData` 留在此文件
- [ ] **Step 9.3**: 验证 routes 数（7 个）。

**Commit 9**:
```bash
git add backend/app/api/admin/courses.py
git commit -m "refactor(backend): admin courses 模块拆分

- 抽出 7 个课程 + 课时接口到 admin/courses.py（list/detail/create/update/delete + lessons CRUD）
- CourseCreate/Update/PathData schemas 就地放置
- 套 @admin_endpoint"
```

---

## Task 10: admin.py 改为 re-export（合入 commit 1）

- [ ] **Step 10.1**: 完整验证 8 个子文件都创建 + admin/__init__.py 聚合成功
  ```bash
  cd backend && python -c "from app.api.admin import router; print(len(router.routes))"
  # 必须输出 31
  ```
- [ ] **Step 10.2**: 重写 `backend/app/api/admin.py` 为 5 行 re-export（spec §3.2）：
  ```python
  from app.api.admin import router  # noqa: F401
  ```
- [ ] **Step 10.3**: 验证外部导入路径不变（再次跑 routes 数 = 31）
- [ ] **Step 10.4**: 启动后端 + 看启动日志无未捕获异常
  ```bash
  cd backend && python main.py &
  PID=$!
  sleep 3
  curl http://127.0.0.1:8000/docs  # 应返回 HTML
  kill $PID
  # 检查启动日志无未捕获异常
  ```

**Commit 1（最终）**:
```bash
# 一次性提交 13 文件（12 新增 + 1 改 admin.py）
git add backend/app/api/admin.py backend/app/api/admin/
git commit -m "refactor(backend): admin.py 873 行拆为 8 模块（phase A 完成）

- 新增 admin/ 目录聚合 8 个子 router（stats/profiles/sessions/records/resources/users/questions/courses）
- 新增 _deps.py: get_or_404 通用依赖
- 新增 _errors.py: admin_endpoint 装饰器（IntegrityError → 409）+ AdminError 类
- admin.py 改为 5 行 re-export，外部导入路径不变

每域拆分按 spec §3.4 顺序（低风险→高风险）：
  stats → profiles → sessions → records → resources → users → questions → courses

净效果: admin.py 873 → 5 行；admin/ 模块 12 个新文件（+ admin.py 1 个改）
验证: from app.api.admin import router; len(router.routes) == 31
净改进: 重复 username 创建现在变 409 而非 500

spec: docs/superpowers/specs/2026-08-23-admin-refactor-phase-A-design.md"
```

> **注**：Task 2-9 是**检查点**（每步验证 routes 数），**不 commit**——按用户决策 "2-commit 策略"。实施过程中 admin.py 与 admin/ 包同名冲突（Python 优先加载 package），working tree 中间 broken 是预期，commit 1 完成后才修复。

---

## Task 11: 前端 — UsersPage 抽 UserExamRecordsModal（commit 2）

- [ ] **Step 11.1**: 读 `frontend/src/pages/Admin/UsersPage.tsx` 完整（327 行）——重点是 line 8-13 (`ExamRecordItem`)、line 33-35 (3 state)、line 78-90 (`handleViewExam`)、line 198-324 (modal JSX)。
- [ ] **Step 11.2**: 创建 `frontend/src/components/Admin/UserExamRecordsModal.tsx`，按 spec §3.6 结构：
  - imports（含 `Radar/RadarChart/...` Recharts + `adminAPI` + `AdminModal`）
  - interfaces: `ExamRecordItem` / `UserItem` / `Props`
  - 内部 state: `records` / `loading` / `selectedIdx`
  - `useEffect` 监听 `user` 变化拉数据
  - 复用原 line 207-323 渲染逻辑
- [ ] **Step 11.3**: 改 `UsersPage.tsx`：
  - 删 line 1 的 Recharts imports
  - 删 `ExamRecordItem` interface
  - 删 3 个 state（`examRecords` / `examLoading` / `selectedRecordIdx`）
  - 改 `handleViewExam` 为 `setExamUser(user)`（保留）
  - 删 line 198-324 modal JSX
  - 加 import `UserExamRecordsModal`
  - 替换为 `<UserExamRecordsModal user={examUser} onClose={() => setExamUser(null)} />`
- [ ] **Step 11.4**: 验证 tsc + build pass

**Commit 2（最终）**:
```bash
git add frontend/src/components/Admin/UserExamRecordsModal.tsx frontend/src/pages/Admin/UsersPage.tsx
git commit -m "refactor(frontend): UsersPage 抽 UserExamRecordsModal（spec §3.6）

- 新增 components/Admin/UserExamRecordsModal.tsx（~127 行 JSX + 3 state）
- UsersPage.tsx 327 行 → ~200 行
- 删除 Recharts imports（移到 modal）
- 删除 ExamRecordItem interface / 3 state / handleViewExam 数据逻辑
- 保留 examUser state（控制 modal 开关）+ handleViewExam setExamUser
- modal 自管 records/loading/selectedIdx 状态

spec: docs/superpowers/specs/2026-08-23-admin-refactor-phase-A-design.md §3.6
验证: tsc --noEmit pass + npm run build pass"
```

---

## 验收清单（按 spec §5 一次性回归）

### 后端
- [ ] `python -c "from app.api.admin import router; print(len(router.routes))"` 输出 31
- [ ] `GET /docs` Swagger 显示 31 个 endpoint，路径前缀都是 `/admin`
- [ ] 启动后端无未捕获异常日志
- [ ] `curl /admin/stats/overview -H "Authorization: Bearer $TOKEN"` 返回原 JSON 结构
- [ ] **IntegrityError → 409**：尝试重复创建 username 应得 409（手测）

### 前端
- [ ] `npx tsc --noEmit` 0 errors
- [ ] 登录 admin → 7 个 tab 切换正常
- [ ] UsersPage：搜索 → 分页 → 编辑 → 重置密码 → 查看考试记录 → 启用/禁用 6 个功能都能用
- [ ] 点"查看考试"弹窗显示雷达图 + 趋势图
- [ ] 其他 6 个 admin 页面 CRUD 正常
- [ ] 浏览器 console 无 React error

---

## 实施模式选择（按 using-superpowers）

| 模式 | 适用 | 决策 |
|---|---|---|
| subagent-driven-development | 大 plan + 独立 task + 隔离上下文 | **不选** —— 用户希望"一次性跑完所有改动"看过程 |
| executing-plans | 自己跑 plan | **选** —— inline 实施，用户实时看改动 |

实施过程不派独立 reviewer（按 reviewer 分级）：
- 后端 8 个域拆分 = 跨文件 + 含 API 行为 → 表面判断/集成，但**装饰器逻辑在 _errors.py 已锁定** + 每个域仅 copy-paste 原代码 → **机械 task 边界**
- 前端 modal 抽出 = 单文件 < 50 行有效改动 → **机械 task**

按之前的 project memory："纯 refactor / 单文件 < 30 行 implementer 自审"。

---

## 风险与缓解（与 spec §6 一致）

| 风险 | 缓解 |
|---|---|
| 路由前缀错乱 | 子文件 `APIRouter()` 不带 prefix；主 `__init__.py` include |
| Schema 跨文件引用 | schemas 留使用 endpoint 所在的子文件 |
| 装饰器吞有用异常 | 已 grep 验证 0 个现有 try/except 冲突 |
| 前端 modal 抽离漏 state | Task 11 实施前先 git diff 识别所有 exam 相关 state |
| Swagger 分组丢失 | 决策3确认保持扁平 |
| 跨 commit 中间状态 | 每个 commit 后跑验证；Task 10 终验 routes = 31 |