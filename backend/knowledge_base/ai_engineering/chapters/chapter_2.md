# 第二章：RAG 系统搭建

## 2.1 学习目标

- 能独立搭建"文档加载 → 分块 → 嵌入 → 检索 → 生成"的端到端 RAG 链路
- 能根据场景选择合适的分块策略与重排方式
- 能用 recall@k / MRR / faithfulness 评估 RAG 质量

## 2.2 前置条件

- Python 3.10+（推荐 3.11+）与 pip
- 一个可调用的 embedding API（如 OpenAI text-embedding-3-small 或开源 bge-m3）
- 一个生成模型 API（与第 1 章同源）
- 向量数据库：本地可用 Chroma，集群部署可用 Milvus / Qdrant / Weaviate
- 待检索的领域文档（PDF / Markdown / HTML）

## 2.3 核心概念

- **检索增强生成（Retrieval-Augmented Generation, RAG）**：生成前先从知识库检索相关片段塞进 prompt
- **分块（chunking）**：长文档切成 200-800 token 的小块，影响召回粒度
- **嵌入（embedding）**：把文本映射成高维向量，相似度靠向量距离度量
- **重排序（rerank）**：初筛 top-k 后用更强的模型对片段重排，提升 precision
- **检索评估**：recall@k（top-k 召回率）、MRR（首个相关片段的倒数排名均值）、faithfulness（答案与检索片段的忠实度）

## 2.4 实操步骤：最小可用 RAG 链路

**步骤 1：装依赖**

```bash
pip install langchain-core langchain-community langchain-text-splitters chromadb openai tiktoken
```

（langchain 0.1+ 已拆分核心包与社区包；安装时建议使用官方最新稳定版。）

**步骤 2：文档加载与分块**

- PDF：`from langchain_community.document_loaders import PyPDFLoader` 或 `pymupdf`
- Markdown：`from langchain_community.document_loaders import UnstructuredMarkdownLoader`
- 切块：`RecursiveCharacterTextSplitter(chunk_size=500, chunk_overlap=50)`（单位为字符，如需按 token 计可使用 `tiktoken.get_encoding('cl100k_base')`）

**步骤 3：建向量索引**

```python
import chromadb

client = chromadb.PersistentClient(path="./chroma_db")  # 内存演示可换 EphemeralClient()
collection = client.get_or_create_collection("kb")
collection.add(documents=chunks, ids=[f"id-{i}" for i in range(len(chunks))])
```

**步骤 4：检索 + 拼 prompt**

- 用户问题 → embedding → top-k=4 检索（也可与 BM25 结合做 RRF 倒数秩融合）
- 拼到 system prompt："基于以下材料回答：[片段1] [片段2] ..."
- 调生成模型，限制"只基于材料"

**步骤 5：评估集 + 指标**

- 准备 ≥20 组"问题 + 期望答案"评估集
- 自动算 recall@4、MRR 与 faithfulness
- 人工抽 5 组看答案是否引用正确片段

## 2.5 验证方法

- 端到端 smoke test：丢入 1 个文档，问一个文档里有的问题，答案应引用正确片段
- 检查 retrieval latency p95 < 500ms（本地 Chroma）
- 离线评估集跑分，recall@4 ≥ 0.8 视为可用

## 2.6 常见错误与排查

| 现象 | 原因 | 解决 |
|---|---|---|
| 答非所问 | 检索 top-k 没召回到相关片段 | 改分块策略（句子级 / 段落级）+ 混合检索 / 加大 top-k |
| 编造内容 | prompt 没强约束"只基于材料" | 加 system prompt 显式约束 + 校验答案来源 |
| 检索太慢 | 向量索引规模过大 | Chroma 默认 HNSW；千万级向量可换 Milvus/Qdrant 配合 IVF/PQ 等索引降低内存 |
| 文档解析乱码 | PDF 扫描件无文本层 | 先检测有效文本量，拒绝盲切或经 OCR 质检后再入库 |

## 2.7 安全与合规注意事项

- 知识库文档含个人/企业敏感信息时，embedding 入库前先做 PII 检测与脱敏
- 检索片段不能直接暴露给终端用户（除非合规审核通过）
- RAG 不能完全替代人工审计：高风险领域输出必须人工复核
- 向量数据库本身的访问控制不能省：高敏感领域考虑 embedding inversion 风险
