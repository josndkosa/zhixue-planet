# 测试数据交付物（P0-10 / 赛题形式 ③）

## 交付结构

```
deliverable/
├── README.md                 # 本文件（交付索引 + 数据合规声明）
├── kb_slice/                 # 知识库切片
│   └── README.md             #   → 指向 backend/knowledge_base/ai_engineering/
├── profiles.json             # 3 组差异化画像（输入特征）
└── samples/                  # 完整输入输出示例（每画像 1 个）
    - `samples/sample_P1_本科CS.json`（本科CS）
- `samples/sample_P2_非CS工科.json`（非CS工科）
- `samples/sample_P3_在职转岗.json`（在职转岗）
```

## 对照赛题要求

赛题形式 ③ 要求：
- ✅ **1 个垂直领域专业知识库切片**（`kb_slice/`，指向 AI 工程技能 3 章）
- ✅ **≥2 组差异化学习者画像**（3 组：本科 CS /非CS 工科 /在职转岗，差异化明显）
- ✅ **完整输入输出示例**（每个 sample 含输入画像 + 多智能体协同决策中间数据 + 最终资源）

## 数据合规声明（P0-11）

1. **画像数据为合成数据**，由 `scripts/build_eval_dataset.py` 的 `PROFILES` 列表生成，
   非任何真实用户信息，不涉及个人身份、隐私字段。
2. **生成内容为评测产出**，来源 `data/eval_report.json`，仅用于赛题作品展示与演示。
3. **不导出任何 `.env`/API key/真实用户身份字段**——导出脚本只读取评估指标与内容字段。
4. **如需使用真实用户数据**，须先做去标识化 + 用户授权流程；本交付物不含真实数据。

## 方法学

多智能体协同链路：`resource.generate → challenge.critique → resource.rebut → review.verify`
（资源生成师 → 质疑专家 → 答辩修正 → 内容审核裁判）。每个 sample 的
`多智能体协同决策中间数据` 字段包含完整的质疑/答辩/裁决 trace，
可用于演示视频的协同过程可视化。

## 重新生成

```bash
cd backend && python scripts/export_deliverable.py
```
（无需重跑 LLM；读取 `data/eval_report.json` 已有数据。）
