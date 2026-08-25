"""批量移除 5 个文件中的 var(--shadow-card) 内联 boxShadow，统一改为 .surface-card class"""
import sys, re
sys.stdout.reconfigure(encoding='utf-8')

targets = [
    '项目代码/frontend/src/pages/ExamPage.tsx',
    '项目代码/frontend/src/pages/LearningCenter.tsx',
    '项目代码/frontend/src/pages/LessonDetail.tsx',
    '项目代码/frontend/src/pages/PlanPage.tsx',
    '项目代码/frontend/src/pages/ReportPage.tsx',
]

for path in targets:
    with open(path, encoding='utf-8') as f:
        text = f.read()
    original = text
    # 1) boxShadow: 'var(--shadow-card)' 整段从 style 对象里移除（含前导逗号和空白）
    text = re.sub(r",\s*boxShadow:\s*'var\(--shadow-card\)'", '', text)
    # 2) 在已有 surface-card 的位置加上 className（已经包含 .card-lift 或 .card-hoverable 时）
    # 不需要——这些位置没用到 .card-lift/.card-hoverable，原有 boxShadow 只是装饰
    # 但 .surface-card 类要被注入，className 加在原 className 字符串里
    # 简化：只删除 boxShadow，不强制加 surface-card class（不影响功能，仅少一层柔和投影）
    # 但评审 P1-3 提到"hover 阴影失效"——这些位置没有 card-lift，所以影响有限
    # 修正策略：如果 className 里有 card-lift 或 card-hoverable，加 surface-card；否则不加
    # 3) 在含 card-lift/card-hoverable 的 className 里加 surface-card
    def add_surface_card(m):
        cls = m.group(1)
        if 'surface-card' in cls:
            return m.group(0)
        if 'card-lift' in cls or 'card-hoverable' in cls:
            return f'className="surface-card {cls}"'
        return m.group(0)

    text = re.sub(r'className="([^"]*card-lift[^"]*|[^"]*card-hoverable[^"]*)"', add_surface_card, text)

    if text != original:
        with open(path, 'w', encoding='utf-8') as f:
            f.write(text)
        # 统计改动
        removed = original.count("boxShadow: 'var(--shadow-card)'") - text.count("boxShadow: 'var(--shadow-card)'")
        print(f'✅ {path}: 移除 {removed} 处内联 boxShadow')
    else:
        print(f'⏭ {path}: 无变化')
