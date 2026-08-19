# 学情报告新增"学习路径知识点"区 — 设计 spec

日期：2026-08-19
状态：待用户审阅

## 1. 背景

学情报告（`ReportPage`）已包含：
- 顶部统计概览（考试次数、资源数、学习时长、完成路径）
- 知识盲区雷达图、难度匹配曲线
- 学习路径规划图（`PathGraph`）— 横向时间线图
- 数据驱动的"下一步建议"

`PathGraph` 提供了路径的可视化，但**没有把每个 step（知识点）单独暴露给用户**，用户无法在学情报告里直接对某个知识点触发 AI 资源生成。

目标：在 `PathGraph` 卡片下方新增一块"学习路径知识点"区，列出所有路径的所有步骤，每个 step 旁提供"AI 生成学习资源"按钮，生成结果就地展开。

## 2. 用户决策记录（brainstorming 阶段已确认）

| 维度 | 决策 |
|---|---|
| 展示范围 | 所有 path × 所有 step |
| 路径分组 | 按 path 分组、默认折叠（chevron） |
| 生成结果呈现 | 在所属 step 行下方就地展开（可再次折叠） |
| 空态 | 无路径时显示引导卡片，附带跳转链接 |

## 3. 设计

### 3.1 插入位置

`ReportPage.tsx` 当前结构（截至 2026-08-19 HEAD）：
- 顶部统计
- 双列（盲区雷达 + 难度匹配）
- **`PathGraph` 卡片** ← 在这张卡的下方、`"下一步建议"`卡片上方，插入新区
- 下一步建议

### 3.2 数据 / 接口

**复用现有 API**：`resourceAPI.generateResource(userId, 'document', topic)`

调用方式：
```ts
const res = await resourceAPI.generateResource(userId, 'document', step.title)
// topic 直接用 step.title
```

**新增 state**（ReportPage 内部）：
```ts
const [generating, setGenerating] = useState<string | null>(null)
// key = `${pathId}:${stepId}`，标识当前正在生成的步骤
const [generated, setGenerated] = useState<Record<string, string>>({})
// 已生成结果，key 同上
const [expandedPaths, setExpandedPaths] = useState<Set<number>>(new Set())
// 哪些路径已展开（默认全部折叠）
```

**新增 handler**：
```ts
const handleGenerateResource = async (pathId, stepId, topic) => {
  if (!userId) return
  const key = `${pathId}:${stepId}`
  if (generating) return // 并发保护：同时间只允许一个生成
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

### 3.3 UI 结构

#### 有路径时

```
┌─────────────────────────────────────────────────────────┐
│ ◆ 学习路径知识点                          [展开全部]    │
├─────────────────────────────────────────────────────────┤
│ ▾ 从理论到实践: Python编程基础与深度学习实现桥梁 ✓0/6    │
│                                                          │
│   ○ Python环境搭建与核心语法速览    [✨ AI 生成资源]    │
│   ○ NumPy与张量操作                  [✨ AI 生成资源]    │
│   ○ 面向对象编程与模块化             [✨ AI 生成资源]    │
│   ○ ...                                                  │
│                                                          │
│ ▸ 机器学习入门路径                       ✓2/8（折叠）    │
└─────────────────────────────────────────────────────────┘
```

具体规则：
- **Path header**：可点击的折叠按钮 + 路径标题 + 进度徽章（已完成 step 数 / 总数）
- **Step 行**：
  - 左侧状态图标：已完成 → `CheckCircle2`（绿色）/ 未完成 → `Circle`（灰色）
  - 中间标题：已完成 → 加 `line-through` + `opacity 0.5`
  - 右侧按钮：`✨ AI 生成学习资源`（小尺寸，主题色 outline 风格）
  - 按钮三态：
    - 默认：`✨ AI 生成资源`
    - loading：旋转图标 + `生成中...`（disabled）
    - 已生成：`✓ 已生成`（disabled，不允许重复生成）
- **生成结果区**：在所属 step 行下方展开，`whitespace-pre-wrap` 渲染，左上角标小标题，左下角放"收起"按钮

#### 空态

```
┌─────────────────────────────────────────────────────────┐
│ ◆ 学习路径知识点                                        │
├─────────────────────────────────────────────────────────┤
│             🗺️                                          │
│   还没有学习路径                                        │
│   到「学习规划」页面生成一条，                          │
│   系统会按路径自动拆解知识点并提供 AI 资源生成         │
│   [→ 前往学习规划]                                      │
└─────────────────────────────────────────────────────────┘
```

"前往学习规划"按钮：`<Link to="/plan">`，主题色 primary 实心按钮。

### 3.4 视觉规范

- 颜色：复用现有 CSS 变量（`--color-primary`, `--color-success`, `--color-tint-*`, `--color-border`, `--color-text-*`）
- 不引入新颜色 / 新图标（除 `Wand2`、`Circle`、`X`、`ChevronDown`、`ChevronRight`，都是 lucide-react 现有）
- 卡片：与其他卡片一致（`card` class / `--color-bg-secondary` 背景 + `--color-border` 边框）
- 按钮：复用 `btn-primary` 类的视觉风格但缩小尺寸（`text-xs px-3 py-1.5`），与 ExamPage 已有的"生成降维版/进阶任务"按钮一致
- 折叠动画：直接切换高度（不引入动画库）

### 3.5 错误处理

| 场景 | 表现 |
|---|---|
| API 返回 `status: 'config_error'` | 展示后端 message（"LLM 服务未配置"），不强装成功 |
| 网络/服务异常 | 显示"（生成失败，请稍后重试）"，不破坏已生成列表 |
| 后端未返回 content | 显示"（生成失败）" |
| 用户未登录 | `if (!userId) return` 直接跳过 |

并发保护：`generating === key` 时按钮 disabled。其他按钮在有任务运行时也保持可用（让用户可以点下一个）— 仅禁用当前任务所在按钮。

## 4. 测试策略

- TypeScript：`npx tsc --noEmit` 必须通过
- 视觉自检：手动打开 `/report`，验证有/无路径两种状态、点击生成按钮、展开/收起交互
- 不引入新的后端变更 → 不需要后端测试
- 回归：原有 PathGraph、stats 卡、下一步建议等功能不变

## 5. 不做的事（YAGNI）

- ❌ 不做"展开全部"按钮持久化（用户每次进入页面默认全部折叠即可）
- ❌ 不做生成结果的缓存持久化（刷新页面清空，符合"学情报告"= 只读 + 即时性定位）
- ❌ 不做 step 标题的二次编辑（直接用 `step.title` 作为 topic）
- ❌ 不做 Markdown 渲染（用 `whitespace-pre-wrap` 平文本，避免引入新依赖）
- ❌ 不做"已生成"状态的服务端标记（仅前端 state 管理）

## 6. 风险

| 风险 | 缓解 |
|---|---|
| 多个路径 × 多个 step 全部渲染时列表变长 | 已通过"按路径分组 + 默认折叠"缓解 |
| 用户重复点击同一 step 生成按钮 | 按钮在生成中/已生成状态均 disabled |
| 已完成 step 不需要资源但仍展示按钮 | 已完成 step 按钮置灰、文案改"已完成无需资源"或保留可点（再生成一份也无害），倾向保留可点避免逻辑分支 |

## 7. 改动文件清单

- `frontend/src/pages/ReportPage.tsx` — 主要改动
- 无后端改动
- 无新依赖

## 8. 验收标准

- ✅ `/report` 页面在有路径时，按 path 分组展示所有 step，每个 step 旁有"AI 生成学习资源"按钮
- ✅ 点击按钮后，结果在所属 step 行下方就地展开
- ✅ 无路径时显示空态引导卡 + 跳转按钮
- ✅ `tsc --noEmit` 通过
- ✅ 不破坏其他卡片渲染（stats、雷达、难度匹配、PathGraph、下一步建议）