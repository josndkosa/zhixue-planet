# 学情报告"学习路径知识点"区 实施 Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在学情报告页面 PathGraph 卡片下方新增"学习路径知识点"区，列出所有路径的所有步骤，每行 step 旁提供"AI 生成学习资源"按钮，生成结果就地展开。

**Architecture:** 单文件改动 `frontend/src/pages/ReportPage.tsx`。复用 `resourceAPI.generateResource(userId, 'document', topic)`。新增三个 state：`generating` / `generated` / `expandedPaths`，一个 handler `handleGenerateResource`。UI 渲染：在"PathGraph 卡片"与"下一步建议卡片"之间插入一段条件渲染——无 paths 显示空态卡片；有 paths 显示按 path 分组的折叠列表。

**Tech Stack:** React 19、TypeScript、lucide-react 图标、现有 CSS 变量主题。

---

## File Structure

- Modify: `frontend/src/pages/ReportPage.tsx` — 加 import、state、handler、新增 JSX 区块

无新增文件、无后端改动、无新依赖。

---

## Task 1: 加 import 与 state

**Files:**
- Modify: `frontend/src/pages/ReportPage.tsx:1-31`

- [ ] **Step 1: 加 lucide 图标与 resourceAPI import**

替换文件顶部 import 块（第 1-10 行）为：

```tsx
import { useEffect, useState } from 'react'
import { Brain, Target, Route, Loader2, BookOpen, Layers, Clock, CheckCircle2, Sparkles, Lightbulb, Zap, ListChecks, Circle, Wand2, ChevronDown, ChevronRight } from 'lucide-react'
import BlindspotRadar from '../components/Report/BlindspotRadar'
import DifficultyMatchChart, {
  type DifficultyRecord,
} from '../components/Report/DifficultyMatchChart'
import PathGraph, { type PathData } from '../components/Report/PathGraph'
import { useStore } from '../store/useStore'
import { learningAPI, resourceAPI } from '../services/api'
import { getExamHistory, type ExamRecord } from '../utils/examHistory'
```

- [ ] **Step 2: 加 state**

在 `const [stats, setStats] = useState(...)` 块末尾追加（紧接第 31 行 `})` 之后）：

```tsx
// 学习路径知识点 AI 资源生成
const [generating, setGenerating] = useState<string | null>(null)
const [generated, setGenerated] = useState<Record<string, string>>({})
const [expandedPaths, setExpandedPaths] = useState<Set<number>>(new Set())
```

- [ ] **Step 3: tsc 检查（不实现 UI 之前先确认 import + state 类型合法）**

```bash
cd frontend && npx tsc --noEmit
```

期望：通过，无错误。

- [ ] **Step 4: 提交**

```bash
cd "D:/tiaozhanbei/项目代码"
git add frontend/src/pages/ReportPage.tsx
git commit -m "feat(report): 加学习路径知识点区 state 与 import（占位 step）"
```

---

## Task 2: 加 handler

**Files:**
- Modify: `frontend/src/pages/ReportPage.tsx`（在 `finalSuggestions` 计算之后、`return (` 之前）

- [ ] **Step 1: 加 handleGenerateResource 函数**

定位锚点：当前文件 `const finalSuggestions = suggestions.slice(0, 5)` 行后，紧接空行插入：

```tsx
const handleGenerateResource = async (pathId: number, stepId: string, topic: string) => {
  if (!userId) return
  const key = `${pathId}:${stepId}`
  setGenerating(key)
  try {
    const res = await resourceAPI.generateResource(userId, 'document', topic)
    const d = res.data
    if (d?.status === 'config_error') {
      setGenerated((prev) => ({ ...prev, [key]: d.message || '（LLM 服务未配置）' }))
    } else {
      setGenerated((prev) => ({ ...prev, [key]: d?.content || '（生成失败）' }))
    }
  } catch {
    setGenerated((prev) => ({ ...prev, [key]: '（生成失败，请稍后重试）' }))
  } finally {
    setGenerating(null)
  }
}
```

- [ ] **Step 2: tsc 检查**

```bash
cd frontend && npx tsc --noEmit
```

期望：通过。

- [ ] **Step 3: 提交**

```bash
cd "D:/tiaozhanbei/项目代码"
git add frontend/src/pages/ReportPage.tsx
git commit -m "feat(report): 加 handleGenerateResource handler"
```

---

## Task 3: 加空态 + 路径分组容器

**Files:**
- Modify: `frontend/src/pages/ReportPage.tsx`（在 `PathGraph` 卡片 `</div>` 之后、`"下一步建议"` 卡片之前）

- [ ] **Step 1: 定位插入点**

`PathGraph` 卡片 `</div>` 闭合（大约在 PathGraph 后那个 `</div>`），紧接其后插入：

```tsx
{/* 学习路径知识点 — AI 资源生成 */}
<div className="card p-6 mt-6">
  <h3 className="text-base font-semibold mb-3 flex items-center gap-2" style={{ color: 'var(--color-text)' }}>
    <Wand2 size={16} style={{ color: 'var(--color-primary)' }} />
    学习路径知识点
  </h3>

  {paths.length === 0 ? (
    <div className="text-center py-6">
      <Route size={36} className="mx-auto mb-3 opacity-30" style={{ color: 'var(--color-text-muted)' }} />
      <p className="text-sm mb-1" style={{ color: 'var(--color-text-secondary)' }}>
        还没有学习路径
      </p>
      <p className="text-xs mb-4" style={{ color: 'var(--color-text-muted)' }}>
        到「学习规划」页面生成一条，系统会按路径拆解知识点并提供 AI 资源生成
      </p>
      <Link
        to="/plan"
        className="btn-primary inline-flex items-center gap-1.5 px-4 py-2 text-sm"
      >
        前往学习规划
        <ChevronRight size={14} />
      </Link>
    </div>
  ) : (
    <div className="space-y-2">
      {paths.map((path) => {
        const isExpanded = expandedPaths.has(path.id)
        const completedSteps = (path.steps || []).filter((s) => s.completed).length
        const totalSteps = (path.steps || []).length
        return (
          <div
            key={path.id}
            className="rounded-lg overflow-hidden"
            style={{ background: 'var(--color-bg)', border: '1px solid var(--color-border)' }}
          >
            <button
              onClick={() => {
                setExpandedPaths((prev) => {
                  const next = new Set(prev)
                  if (next.has(path.id)) next.delete(path.id)
                  else next.add(path.id)
                  return next
                })
              }}
              className="w-full p-3 flex items-center gap-3 text-left hover:opacity-80"
            >
              {isExpanded ? (
                <ChevronDown size={16} style={{ color: 'var(--color-text-muted)' }} />
              ) : (
                <ChevronRight size={16} style={{ color: 'var(--color-text-muted)' }} />
              )}
              <span className="flex-1 text-sm font-medium truncate" style={{ color: 'var(--color-text)' }}>
                {path.title}
              </span>
              <span className="text-xs px-2 py-0.5 rounded-full shrink-0"
                style={{ background: 'var(--color-tint-lavender)', color: 'var(--color-primary)' }}
                title={`已完成 ${completedSteps} / ${totalSteps} 步`}
              >
                ✓ {completedSteps}/{totalSteps}
              </span>
            </button>
          </div>
        )
      })}
    </div>
  )}
</div>
```

- [ ] **Step 2: 顶部 import 加 Link**

修改第 1 行 import，加 `Link`：

```tsx
import { useEffect, useState } from 'react'
```

改为：

```tsx
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
```

- [ ] **Step 3: tsc 检查**

```bash
cd frontend && npx tsc --noEmit
```

期望：通过。

- [ ] **Step 4: 提交**

```bash
cd "D:/tiaozhanbei/项目代码"
git add frontend/src/pages/ReportPage.tsx
git commit -m "feat(report): 加学习路径知识点区 — 空态 + 路径分组 header（折叠）"
```

---

## Task 4: 展开每个 path 的 step 列表 + 按钮 + 生成结果

**Files:**
- Modify: `frontend/src/pages/ReportPage.tsx`（在 Task 3 添加的 PathHeader `</button>` 后、`</div>` 闭合前插入 steps 渲染块）

- [ ] **Step 1: 在每个 path 内展开 step 列表**

定位 Task 3 插入的 PathHeader button — 在 `</button>` 之后、`</div>`（path 容器）之前插入：

```tsx
            {isExpanded && (
              <div className="px-3 pb-3 space-y-2">
                {(path.steps || []).map((step) => {
                  const key = `${path.id}:${step.id}`
                  const isLoading = generating === key
                  const content = generated[key]
                  const hasContent = content !== undefined
                  return (
                    <div
                      key={step.id}
                      className="rounded-lg"
                      style={{ background: 'var(--color-bg-secondary)', border: '1px solid var(--color-border)' }}
                    >
                      <div className="flex items-center gap-2 p-2.5">
                        {step.completed ? (
                          <CheckCircle2 size={16} className="shrink-0" style={{ color: 'var(--color-success)' }} />
                        ) : (
                          <Circle size={16} className="shrink-0" style={{ color: 'var(--color-text-muted)' }} />
                        )}
                        <span
                          className="flex-1 text-sm"
                          style={{
                            color: 'var(--color-text)',
                            textDecoration: step.completed ? 'line-through' : 'none',
                            opacity: step.completed ? 0.6 : 1,
                          }}
                        >
                          {step.title}
                        </span>
                        <button
                          onClick={() => handleGenerateResource(path.id, step.id, step.title)}
                          disabled={isLoading || hasContent}
                          className="text-xs px-2.5 py-1 rounded-md flex items-center gap-1 shrink-0 disabled:opacity-40"
                          style={{
                            background: hasContent ? 'var(--color-tint-mint)' : 'var(--color-bg)',
                            color: hasContent ? 'var(--color-success)' : 'var(--color-primary)',
                            border: '1px solid var(--color-border)',
                          }}
                        >
                          {isLoading ? (
                            <>
                              <Loader2 size={12} className="animate-spin" />
                              生成中
                            </>
                          ) : hasContent ? (
                            <>
                              <CheckCircle2 size={12} />
                              已生成
                            </>
                          ) : (
                            <>
                              <Wand2 size={12} />
                              AI 生成资源
                            </>
                          )}
                        </button>
                      </div>
                      {hasContent && (
                        <div className="px-3 pb-3 pt-1">
                          <div
                            className="rounded-md p-3 text-sm whitespace-pre-wrap"
                            style={{
                              background: 'var(--color-bg)',
                              border: '1px solid var(--color-border)',
                              color: 'var(--color-text)',
                              maxHeight: '320px',
                              overflowY: 'auto',
                            }}
                          >
                            {content}
                          </div>
                        </div>
                      )}
                    </div>
                  )
                })}
              </div>
            )}
```

- [ ] **Step 2: tsc 检查**

```bash
cd frontend && npx tsc --noEmit
```

期望：通过。

- [ ] **Step 3: 提交**

```bash
cd "D:/tiaozhanbei/项目代码"
git add frontend/src/pages/ReportPage.tsx
git commit -m "feat(report): 学习路径知识点区 — step 行 + AI 生成按钮 + 就地展开结果"
```

---

## Task 5: 自检 + 手动验证 + 收尾

**Files:** 全部为已有改动

- [ ] **Step 1: tsc 终检**

```bash
cd frontend && npx tsc --noEmit
```

期望：通过。

- [ ] **Step 2: 重启 vite（必要时清缓存，按 [project_vite_cache_stale.md]）**

```bash
cd "D:/tiaozhanbei/项目代码"
# 如果页面打开是旧版：杀 vite + 清缓存 + 重启
# 否则跳过
```

- [ ] **Step 3: 浏览器手动验证**

打开 http://localhost:5173/report，按以下清单验证：

- [ ] 已有路径时：每条路径显示在折叠面板里，可点击 header 展开/收起
- [ ] 展开后：看到每个 step 一行，已完成 step 有删除线和绿色勾
- [ ] 点击 step 的"AI 生成资源"按钮：按钮变 "生成中..."，完成后显示"已生成"且结果内容展开在下方
- [ ] 生成结果区有 `max-height: 320px` 滚动条
- [ ] 无路径时：显示空态卡片（"还没有学习路径" + 跳转链接）

- [ ] **Step 4: 确认其他卡片未坏**

回到 /report 顶部，检查 stats 4 卡、雷达、难度匹配、PathGraph、下一步建议都正常。

- [ ] **Step 5: 收尾 commit（如有未提交改动）**

```bash
cd "D:/tiaozhanbei/项目代码"
git status
# 若有 dirty：
git add frontend/src/pages/ReportPage.tsx
git commit -m "fix(report): 验证过程发现的小修"
```