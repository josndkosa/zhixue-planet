# 后台管理系统重构 · A 阶段 — 设计 spec

日期：2026-08-23
状态：待用户审阅
阶段：A（重构）/ 后续 B（批量 + 导出 + 操作日志）按 A 跑完单独规划

## 1. 背景

后台管理系统存在两个代码组织问题：

1. **后端**：`backend/app/api/admin.py` **873 行单文件**，31 个 endpoint 横跨 8 个领域（用户/题库/课程/资源/统计/考试记录/对话/画像）。新加 endpoint 必冲突，单文件膨胀。
2. **前端**：`frontend/src/pages/Admin/UsersPage.tsx` **327 行单文件**，列表 + 4 个独立 modal + 雷达图 + 趋势图全揉一起。"考试记录"modal 126 行可独立。

附加技术债：
- `admin.py` **没有任何 try/except**，IntegrityError 直接 500（隐藏 bug：重复 username 应是 409）
- 后端 8 个域零异常处理规范

A 阶段只做**重构**（不改业务行为），保持外部 API 响应格式不变（前端 0 改动）。

## 2. 决策记录

### 决策 1 — 装饰器 catch 范围 ✅ 已 grep 验证
**选择**：装饰器只 catch `HTTPException`（透传） + `IntegrityError`（→409），其他异常自然冒泡。

**验证证据**：`admin.py` 873 行 `grep -E "except"` 结果 0 个 try/except（只有手抛 `raise HTTPException(...)`）。所以装饰器不干扰任何现有 catch 模式。

**净改进**：把当前 IntegrityError 500 → 409（修隐藏 bug：重复 username 创建变 409 而不是 500）。

### 决策 2 — schema 命名 vs 前端类型对齐
**选择**：跳过。后端 schema 内部类名调整是安全区，运行时无影响。前端 `api.ts` admin 部分基本 untyped。

### 决策 3 — Swagger 分组
**选择**：(a) 保持扁平。子文件 `router = APIRouter()` 不带 prefix/tags。

**理由**：
- 0 行为变化（与现状一致）
- B 阶段如果需要分组，**只加 tags**即可（tags 只影响 Swagger UI，URL 不变），成本低

## 3. 设计

### 3.1 后端：目录结构

```
backend/app/api/
  admin.py                 # < 20 行（仅 re-export，保持外部导入路径不变）
  admin/
    __init__.py            # 聚合 8 个子 router（for 循环 include_router）
    _deps.py               # get_or_404 通用依赖
    _errors.py             # admin_endpoint 装饰器 + AdminError 类
    stats.py               # 5 个统计（overview/exam/learning/trends/exam-detail）
    profiles.py            # 1 个画像接口
    sessions.py            # 2 个会话接口（list + list messages）
    records.py             # 2 个考试记录接口（create + list by user）
    resources.py           # 2 个资源接口（list + delete）
    users.py               # 5 个用户接口
    questions.py           # 4 个题库接口
    courses.py             # 7 个课程接口（含课时嵌套）
```

### 3.2 关键文件代码

#### `admin/__init__.py`

```python
from fastapi import APIRouter
from .stats import router as stats_router
from .profiles import router as profiles_router
from .sessions import router as sessions_router
from .records import router as records_router
from .resources import router as resources_router
from .users import router as users_router
from .questions import router as questions_router
from .courses import router as courses_router

router = APIRouter()
for r in [stats_router, profiles_router, sessions_router,
          records_router, resources_router, users_router,
          questions_router, courses_router]:
    router.include_router(r)
```

#### `admin.py`（主入口 ~5 行）

```python
from app.api.admin import router  # noqa: F401
```

外部 `from app.api.admin import router` 导入路径不变，`app/main.py` 无需改动。

#### `admin/_deps.py`

```python
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import HTTPException


async def get_or_404(db: AsyncSession, model, *where):
    result = await db.execute(select(model).where(*where))
    obj = result.scalar_one_or_none()
    if not obj:
        raise HTTPException(status_code=404, detail=f"{model.__name__} 不存在")
    return obj
```

#### `admin/_errors.py`

```python
from functools import wraps
from sqlalchemy.exc import IntegrityError
from fastapi import HTTPException


def admin_endpoint(func):
    """统一把 IntegrityError 转 409，其他异常透传 FastAPI 处理"""
    @wraps(func)
    async def wrapper(*args, **kwargs):
        try:
            return await func(*args, **kwargs)
        except HTTPException:
            raise
        except IntegrityError as e:
            msg = str(e.orig)[:200] if e.orig else "数据约束冲突"
            raise HTTPException(status_code=409, detail=f"数据约束冲突：{msg}")
    return wrapper


class AdminError(HTTPException):
    """业务异常快捷方式，预留 code 字段供 B 阶段使用"""
    def __init__(self, status_code: int, message: str, code: str | None = None):
        headers = {"X-Admin-Code": code} if code else None
        super().__init__(status_code=status_code, detail=message, headers=headers)
```

### 3.3 子文件结构模板

每个子文件统一骨架（按域调整 model/schema/endpoint）：

```python
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, or_, and_, func, desc
from sqlalchemy.orm import selectinload
from pydantic import BaseModel, Field
from typing import Optional, Literal
from datetime import datetime, timedelta

from app.db import get_db
from app.core.security import get_current_admin
from app.models.xxx import XxxModel

from ._deps import get_or_404
from ._errors import admin_endpoint

router = APIRouter()


# Schemas 留在此文件
class XxxCreate(BaseModel):
    ...


# 复制原 admin.py 对应域 endpoint，套上 @admin_endpoint
@router.get("/xxx")
@admin_endpoint
async def list_xxx(...):
    ...
```

### 3.4 拆分顺序（低风险→高风险）

| # | 文件 | 关键 endpoint |
|---|---|---|
| 1 | `_deps.py` + `_errors.py` | 无（基础设施） |
| 2 | `stats.py` | 5 个统计 |
| 3 | `profiles.py` | GET `/profiles` |
| 4 | `sessions.py` | GET `/chat-sessions` + `/{id}/messages` |
| 5 | `records.py` | POST `/exam-records` + GET `/exam-records/{user_id}` |
| 6 | `resources.py` | GET `/resources` + DELETE |
| 7 | `users.py` | 5 个用户接口 |
| 8 | `questions.py` | 4 个题库接口 |
| 9 | `courses.py` | 7 个课程+课时接口 |
| 10 | `admin.py` 改 re-export | 仅 5 行 |

每步完成后验证：
```bash
python -c "from app.api.admin import router; print(len(router.routes))"
# 必须输出 31
```

### 3.5 Schemas 放置规则

Pydantic schemas 按使用 endpoint 所在的子文件就地放置（避免跨文件 import schemas）：

- `QuestionCreate/Update` → `questions.py`
- `CourseCreate/Update`、`PathData` → `courses.py`
- `UserUpdate`、`PasswordReset` → `users.py`

### 3.6 前端：抽出 UserExamRecordsModal

**新文件**：`frontend/src/components/Admin/UserExamRecordsModal.tsx`

从 `UsersPage.tsx` line 8-13（`ExamRecordItem` interface）+ line 33-35（3 个 state）+ line 78-90（`handleViewExam`）+ line 198-324（modal JSX ~127 行）整体抽出。

**Props**：
```tsx
interface Props {
  user: UserItem | null  // 只用 id + username
  onClose: () => void
}
```

**内部 state**：`records` / `loading` / `selectedIdx`（modal 自己管数据）。

**UsersPage 改造**：
- 删 line 1：`Radar, RadarChart, PolarGrid, ...` Recharts imports
- 删 `ExamRecordItem` interface（移到新文件）
- 删 4 个 state 中的 3 个：`examRecords` / `examLoading` / `selectedRecordIdx`（保留 `examUser` 控制开关）
- 删 `handleViewExam` 函数（原逻辑改为 `setExamUser(user)`，数据拉取由 modal 自己处理）
- 删 line 198-324 `<AdminModal ... examUser>` JSX 块（~127 行）
- 加 import `UserExamRecordsModal`
- 在原 modal 位置改为：
```tsx
<UserExamRecordsModal
  user={examUser}
  onClose={() => setExamUser(null)}
/>
```

## 4. 改动文件清单

**新增**（12 个文件）：
- `backend/app/api/admin/__init__.py`
- `backend/app/api/admin/_deps.py`
- `backend/app/api/admin/_errors.py`
- `backend/app/api/admin/stats.py`
- `backend/app/api/admin/profiles.py`
- `backend/app/api/admin/sessions.py`
- `backend/app/api/admin/records.py`
- `backend/app/api/admin/resources.py`
- `backend/app/api/admin/users.py`
- `backend/app/api/admin/questions.py`
- `backend/app/api/admin/courses.py`
- `frontend/src/components/Admin/UserExamRecordsModal.tsx`

**修改**（2 个文件）：
- `backend/app/api/admin.py`（873 行 → ~5 行 re-export）
- `frontend/src/pages/Admin/UsersPage.tsx`（327 行 → ~200 行）

**删除**：0

## 5. 验收清单

### 后端
- [ ] `python -c "from app.api.admin import router; print(len(router.routes))"` 输出 `31`
- [ ] `GET /docs` Swagger 显示所有 31 个 endpoint，路径前缀都是 `/admin`
- [ ] 启动后端无未捕获异常日志
- [ ] `curl http://127.0.0.1:8000/admin/stats/overview -H "Authorization: Bearer $TOKEN"` 返回原 JSON 结构
- [ ] **IntegrityError → 409**：尝试重复创建 username 应得 409 而不是 500（手动测或写一个测试）

### 前端
- [ ] `npx tsc --noEmit` 0 错
- [ ] 登录 admin → 7 个 tab（统计/用户/对话/画像/题库/课程/资源）切换正常
- [ ] UsersPage：搜索 → 分页 → 编辑 → 重置密码 → 查看考试记录 → 启用/禁用 6 个功能都还能用
- [ ] 点"查看考试"弹窗显示雷达图 + 趋势图（说明 modal 抽离正确）
- [ ] 其他 6 个 admin 页面 CRUD 操作正常
- [ ] 浏览器 console 无 React error

## 6. 风险与缓解

| 风险 | 缓解 |
|---|---|
| 路由前缀错乱 | 子文件 `APIRouter()` 不带 prefix；主 `__init__.py` 统一 include，外部 URL 仍是 `/admin/xxx` |
| Schema 跨文件引用 | schemas 留在使用 endpoint 所在的子文件 |
| 装饰器吞有用异常 | 已 grep 验证 0 个现有 try/except 冲突；只 catch IntegrityError + HTTPException |
| 前端 modal 抽离漏 state | 实施前 git diff 识别所有 exam 相关 state |
| Schema 命名 vs 前端类型 | 决策2已确认：跳过（前端 api.ts admin 部分 untyped） |
| Swagger 分组丢失 | 决策3已确认：保持扁平（0 行为变化） |

## 7. 不做的事（YAGNI）

- ❌ B 阶段工作（批量 + 导出 + 操作日志）— A 跑完单独规划
- ❌ Swagger 按域分组 — 保持现状扁平，B 阶段再决定
- ❌ 重构同时顺手改业务逻辑 — A 阶段只做组织重构
- ❌ 全局异常 handler（main.py）— A 阶段只加装饰器局部处理
- ❌ API 版本化（v1/v2 prefix）— 不在范围