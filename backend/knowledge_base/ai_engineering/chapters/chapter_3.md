# 第三章：模型微调流程

## 3.1 学习目标

- 能判断一个任务"该不该微调"（vs 提示词工程 vs RAG）
- 能合理规划单卡显存并配置 LoRA / QLoRA 微调 7B 量级基座模型
- 能用 held-out 评测集 + 人工抽检验证微调效果

## 3.2 前置条件

- 1 张 ≥24G 显存的 GPU：7B **QLoRA** 在 24G 显存上可安全训练；7B **full LoRA** 推荐 40G+（如 A100 80G / A6000 48G）；RTX 3090 24G 显存约束与 RTX 4090 接近
- Python 3.10+（推荐 3.11+）、PyTorch 2.1+（推荐 2.4+）、CUDA 11.8+（推荐 12.x）
- 训练框架：LLaMA-Factory / Axolotl / ms-swift 任一
- 基座模型（如 Qwen2-7B、Llama-3-8B、ChatGLM3-6B）
- 训练数据 ≥1k 高质量指令样本（场景化标注）

## 3.3 核心概念

- **全量微调（full fine-tuning）**：更新全部参数，效果好但显存大、易灾难性遗忘
- **LoRA（Low-Rank Adaptation）**：冻结原参数，注入低秩矩阵训练，大幅降低可训练参数量与优化器显存
- **QLoRA**：4-bit 量化基座 + LoRA，7B/13B 在 24G 显存安全；33B 通常需 48G+ 显存
- **指令微调（SFT）**：用 (instruction, response) 对训练，让模型学会遵循指令
- **过拟合 / 灾难性遗忘**：数据少 / 轮数多会让模型丢掉通用能力，需要 early stopping + 通用能力评测

## 3.4 实操步骤：LoRA 微调 7B 基座

**步骤 1：判断是否需要微调**

- 先用 Prompt 工程 + RAG 跑通 → 仍不达标 → 再考虑微调
- 微调成本高（数据 + 算力 + 评测），不是首选

**步骤 2：数据准备**

- 格式：JSONL，每行 `{"instruction": "...", "input": "...", "output": "..."}`
- 质量 > 数量：1k 高质量 > 100k 噪声
- 划分：train 80% / eval 10% / test 10%（test 不能进训练）
- 去重：相似度 > 0.9 的样本合并或删除

**步骤 3：选框架 + 写配置**

- LLaMA-Factory：单卡友好，YAML 配 LoRA `r=16, alpha=32, target_modules=q_proj, k_proj, v_proj, o_proj`（资源充足时可扩展至全部 attention 与 MLP 投影层）
- 训练参数：`epochs=3, lr=2e-4`（实际需 sweep，常用 `1e-4` 到 `5e-4`）, `batch_size=4, grad_accum=4`（等效 `batch=16`）

**步骤 4：启动训练 + 监控**

- 监控 loss 曲线：train loss 平滑下降、eval loss 在 1-2 epoch 后开始回升 = 过拟合信号
- 显存监控：`nvidia-smi` 看 peak 显存 < 90% 卡容量
- 训练时长估算：7B + LoRA + 1k 样本 + 3 epoch ≈ 30-90 分钟（A100 80G）

**步骤 5：评测 + 上线**

- 自动评测：跑 held-out test 集，算 ROUGE-L / 任务特定指标
- 人工评测：抽 20 组比对微调前后答案
- 通用能力回归：跑 MMLU / C-Eval 子集，确认没有明显灾难性遗忘
- 合并 LoRA 权重到基座（可选，看部署框架支持）

## 3.5 验证方法

- 训练 loss 收敛、eval loss 不爆炸
- held-out test 集任务指标比基座 + Prompt 高 ≥10%
- 通用能力退化幅度 < 5%
- 抽 5 组让领域专家盲评"基座 vs 微调"，微调胜率 ≥70%

## 3.6 常见错误与排查

| 现象 | 原因 | 解决 |
|---|---|---|
| 显存 OOM | batch 太大或序列太长 | 减小 batch、启用 gradient checkpointing、QLoRA |
| loss 不下降 | lr 太小 / 数据格式错 | 验证 JSONL schema 正确；lr 可上调至 5e-4 尝试 |
| eval loss 上升 | 过拟合 | 早停、加大数据、降低 epochs |
| 模型"忘掉"通用能力 | 微调数据太窄 / 轮数多 | 混入 5-10% 通用指令数据、3 epoch 内 |
| 输出还是基座风格 | LoRA rank 太小 / 没训够 | rank 可尝试提到 32-64（实际需 sweep）、增加 epochs |

## 3.7 安全与合规注意事项

- 微调数据若含用户隐私，训练前必须脱敏（删除姓名/手机/身份证等）
- 微调后的模型若用于医疗/金融/法律，必须做红队测试（对抗性输入）和合规审查
- 训练数据来源必须有合法授权（用户授权 / 公开数据集 / 自有数据）
- 部署上线前做 model card：训练数据来源、已知偏差、适用与不适用场景
- 微调需遵守厂商内容政策（主流厂商如 OpenAI、Anthropic 允许合规微调，但严禁用于违法、有害或侵犯隐私的内容）
