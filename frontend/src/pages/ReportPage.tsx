export default function ReportPage() {
  const slots = [
    { title: '知识盲区定位', desc: '按知识维度掌握度雷达/热力，标注 <60% 盲区' },
    { title: '资源难度匹配曲线', desc: 'X=难度等级，Y=正确率/掌握度，叠加推荐难度带' },
    { title: '学习路径规划图', desc: '节点-连线图：当前步高亮、下一步推荐' },
  ]
  return (
    <div className="p-6 max-w-6xl mx-auto">
      <h1 className="text-2xl font-semibold mb-2" style={{ color: 'var(--color-text)' }}>学情报告</h1>
      <p className="text-sm mb-8" style={{ color: 'var(--color-text-secondary)' }}>
        个人学情与资源匹配度可视化报告
      </p>
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {slots.map((s) => (
          <div key={s.title} className="card p-6">
            <h3 className="text-base font-semibold mb-2" style={{ color: 'var(--color-text)' }}>{s.title}</h3>
            <p className="text-sm" style={{ color: 'var(--color-text-muted)' }}>{s.desc}</p>
          </div>
        ))}
      </div>
      <div className="card mt-6 p-6 text-sm" style={{ color: 'var(--color-text-muted)' }}>
        ⏳ 本页为占位：图表组件随 P0（学情报告、审核 Agent、协同可视化）上线后填入。
      </div>
    </div>
  )
}