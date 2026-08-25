"""P2-9: LearningPathTimeline 硬编码色 → CSS 变量
只改评审指出的 #37352f / #5d5b54，其他色保留。"""
import sys
sys.stdout.reconfigure(encoding='utf-8')

path = '项目代码/frontend/src/components/LearningPath/LearningPathTimeline.tsx'
with open(path, encoding='utf-8') as f:
    text = f.read()

original = text
text = text.replace("'#37352f'", "'var(--color-text)'")
text = text.replace("'#5d5b54'", "'var(--color-text-secondary)'")

if text != original:
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)
    cnt1 = original.count("'#37352f'") - text.count("'#37352f'")
    cnt2 = original.count("'#5d5b54'") - text.count("'#5d5b54'")
    print(f'✅ {path}: 替换 #37352f {cnt1} 处, #5d5b54 {cnt2} 处')
