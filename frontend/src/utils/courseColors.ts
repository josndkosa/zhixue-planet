// 课程识别色（按语言生态/学科区分，不进入品牌色板）
//
// 为什么是硬编码 hex 而不是 token：
// - 这 8 个色相承担"不同课程=不同识别"的语义区分度，色相差异比品牌统一更重要
//   （8 个色相压进 5 色板会导致相邻课程辨识度坍塌，影响学习路径/考试页的扫读体验）
// - 品牌色板（--color-primary 等）只用于强调；课程色块面积大、语义独立，不混入
// - 新增课程时按"主流语言/学科的视觉惯例"取色（例：Python=蓝、ML=橙），不要复用品牌紫
//
// 与 §1 反 AI 感清单的关系：saturated colors 全家桶是禁忌，但"饱和色块作为内容识别"
//   是合理的——这里每个色块都承载独立语义，不属于装饰性饱和色铺底。
//
// 与 Agent 身份色（--agent-*）的色相关系：
// 课程色只出现在 LearningCenter / ExamPage，Agent 色只出现在 ChatPage /
// MessageBubble / ResourceCard，两系统从不同屏进入，色相重叠（橙/青/
// 绿/红/紫均撞 Agent 身份色）无用户可见冲突，故不强制互斥。
// 若未来某页同时渲染 Agent 徽章 + 课程色块，须在此重新评估课程色，
// 避免同屏撞色导致用户把"知识图谱节点"误读为"AI 智能体头像"。
// ai-basics: '#5645d4' 是品牌紫（--color-primary）的旗舰课程穿法，归为
// 有意为之——与品牌色强绑定，区别于其余 7 门"按生态取色"。

export const courseColors: Record<string, string> = {
  'ai-basics': '#5645d4',
  'python-basics': '#3572A5',
  'data-structures': '#e80542',
  'machine-learning': '#cc785c',
  'deep-learning': '#2a9d99',
  'nlp': '#1aae39',
  'computer-vision': '#d4a035',
  'recommend-search': '#e05090',
  'ai-engineering': '#00b4d8',
}

export function getCourseColor(courseId: string): string {
  return courseColors[courseId] ?? '#5645d4'
}
