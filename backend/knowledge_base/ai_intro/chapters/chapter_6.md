# 第六章：自然语言处理

## 6.1 自然语言处理概述

### 6.1.1 什么是自然语言处理

自然语言处理（NLP）是人工智能的一个分支，致力于让计算机理解、生成和处理人类语言。

### 6.1.2 NLP的主要任务

1. **文本分类**：情感分析、垃圾邮件检测
2. **信息抽取**：命名实体识别、关系抽取
3. **机器翻译**：自动翻译
4. **问答系统**：自动回答问题
5. **文本生成**：自动写作、摘要生成

## 6.2 文本预处理

### 6.2.1 分词

```python
# 英文分词
def tokenize_english(text):
    return text.lower().split()

# 中文分词（使用jieba）
import jieba

def tokenize_chinese(text):
    return list(jieba.cut(text))
```

### 6.2.2 停用词过滤

```python
def remove_stopwords(tokens, stopwords):
    return [token for token in tokens if token not in stopwords]

# 常用英文停用词
english_stopwords = {'the', 'a', 'an', 'is', 'are', 'was', 'were', 'in', 'on', 'at', 'to', 'for', 'of', 'with', 'by'}
```

### 6.2.3 词干提取和词形还原

```python
# 简单的词干提取
def simple_stemmer(word):
    suffixes = ['ing', 'ly', 'ed', 'ious', 'ies', 'ive', 'es', 's', 'ment']
    for suffix in suffixes:
        if word.endswith(suffix) and len(word) > len(suffix) + 2:
            return word[:-len(suffix)]
    return word
```

## 6.3 词向量表示

### 6.3.1 词袋模型（Bag of Words）

```python
class BagOfWords:
    def __init__(self):
        self.vocabulary = {}
        self.word_count = 0
    
    def fit(self, documents):
        for doc in documents:
            for word in doc:
                if word not in self.vocabulary:
                    self.vocabulary[word] = self.word_count
                    self.word_count += 1
    
    def transform(self, document):
        vector = np.zeros(self.word_count)
        for word in document:
            if word in self.vocabulary:
                vector[self.vocabulary[word]] += 1
        return vector
```

### 6.3.2 TF-IDF

```python
class TFIDF:
    def __init__(self):
        self.vocabulary = {}
        self.idf = {}
    
    def fit(self, documents):
        # 构建词汇表
        word_doc_count = {}
        for doc in documents:
            unique_words = set(doc)
            for word in unique_words:
                if word not in self.vocabulary:
                    self.vocabulary[word] = len(self.vocabulary)
                word_doc_count[word] = word_doc_count.get(word, 0) + 1
        
        # 计算IDF
        n_docs = len(documents)
        for word, count in word_doc_count.items():
            self.idf[word] = np.log(n_docs / (count + 1))
    
    def transform(self, document):
        vector = np.zeros(len(self.vocabulary))
        
        # 计算TF
        word_count = {}
        for word in document:
            word_count[word] = word_count.get(word, 0) + 1
        
        # 计算TF-IDF
        for word, count in word_count.items():
            if word in self.vocabulary:
                tf = count / len(document)
                tfidf = tf * self.idf.get(word, 0)
                vector[self.vocabulary[word]] = tfidf
        
        return vector
```

### 6.3.3 Word2Vec

```python
class Word2Vec:
    def __init__(self, vocabulary_size, embedding_dim):
        self.vocabulary_size = vocabulary_size
        self.embedding_dim = embedding_dim
        
        # 词嵌入矩阵
        self.W_embed = np.random.randn(vocabulary_size, embedding_dim) * 0.01
        
        # 输出权重
        self.W_output = np.random.randn(embedding_dim, vocabulary_size) * 0.01
    
    def skip_gram(self, center_word, context_words, learning_rate=0.01):
        # 前向传播
        h = self.W_embed[center_word]
        
        # 计算输出
        u = np.dot(h, self.W_output)
        y_pred = softmax(u)
        
        # 计算损失
        loss = 0
        for context_word in context_words:
            loss -= np.log(y_pred[context_word] + 1e-10)
        
        # 反向传播
        dy = y_pred.copy()
        for context_word in context_words:
            dy[context_word] -= 1
        
        dW_output = np.outer(h, dy)
        dh = np.dot(dy, self.W_output.T)
        
        # 更新权重
        self.W_output -= learning_rate * dW_output
        self.W_embed[center_word] -= learning_rate * dh
        
        return loss
```

## 6.4 语言模型

### 6.4.1 N-gram语言模型

```python
class NGramModel:
    def __init__(self, n=2):
        self.n = n
        self.ngrams = {}
        self.context_counts = {}
    
    def train(self, corpus):
        for sentence in corpus:
            tokens = ['<s>'] * (self.n - 1) + sentence + ['</s>']
            
            for i in range(len(tokens) - self.n + 1):
                ngram = tuple(tokens[i:i+self.n])
                context = tuple(tokens[i:i+self.n-1])
                
                self.ngrams[ngram] = self.ngrams.get(ngram, 0) + 1
                self.context_counts[context] = self.context_counts.get(context, 0) + 1
    
    def probability(self, word, context):
        context = tuple(context)
        ngram = context + (word,)
        
        if context in self.context_counts:
            return self.ngrams.get(ngram, 0) / self.context_counts[context]
        return 0
    
    def generate(self, max_length=20):
        tokens = ['<s>'] * (self.n - 1)
        
        for _ in range(max_length):
            context = tuple(tokens[-(self.n-1):])
            
            # 选择概率最高的词
            candidates = {}
            for ngram, count in self.ngrams.items():
                if ngram[:-1] == context:
                    candidates[ngram[-1]] = count / self.context_counts[context]
            
            if not candidates:
                break
            
            next_word = max(candidates, key=candidates.get)
            
            if next_word == '</s>':
                break
            
            tokens.append(next_word)
        
        return tokens[self.n-1:]
```

### 6.4.2 神经网络语言模型

```python
class NeuralLanguageModel:
    def __init__(self, vocab_size, embed_dim, hidden_dim):
        self.vocab_size = vocab_size
        self.embed_dim = embed_dim
        self.hidden_dim = hidden_dim
        
        # 词嵌入
        self.embedding = np.random.randn(vocab_size, embed_dim) * 0.01
        
        # 隐藏层
        self.W1 = np.random.randn(embed_dim * 3, hidden_dim) * 0.01
        self.b1 = np.zeros(hidden_dim)
        
        # 输出层
        self.W2 = np.random.randn(hidden_dim, vocab_size) * 0.01
        self.b2 = np.zeros(vocab_size)
    
    def forward(self, context_words):
        # 获取词嵌入
        embeds = [self.embedding[word] for word in context_words]
        x = np.concatenate(embeds)
        
        # 隐藏层
        h = relu(np.dot(x, self.W1) + self.b1)
        
        # 输出层
        y = softmax(np.dot(h, self.W2) + self.b2)
        
        return y
```

## 6.5 文本分类

### 6.5.1 情感分析

```python
class SentimentAnalyzer:
    def __init__(self, model):
        self.model = model
        self.vectorizer = TFIDF()
    
    def train(self, texts, labels):
        # 文本向量化
        self.vectorizer.fit(texts)
        X = np.array([self.vectorizer.transform(text) for text in texts])
        
        # 训练模型
        self.model.fit(X, labels)
    
    def predict(self, text):
        X = self.vectorizer.transform(text).reshape(1, -1)
        return self.model.predict(X)[0]
```

## 6.6 注意力机制与Transformer

### 6.6.1 Seq2Seq的问题：信息瓶颈

经典Seq2Seq模型将整个输入序列压缩为一个固定长度的向量（编码器最后隐藏状态），这导致：
- 长序列信息丢失严重
- 解码器"忘记"输入的前半部分
- 性能随序列长度增加急剧下降

注意力机制的核心思想：解码器每一步都能直接"看到"编码器的所有输出，根据不同权重选择性地关注输入序列的不同部分。

### 6.6.2 注意力机制原理

**缩放点积注意力**（Scaled Dot-Product Attention）：

Attention(Q, K, V) = softmax(Q·K^T / √d_k) · V

其中：
- Q（Query）：当前解码位置的查询向量，询问"哪些输入与我现在相关？"
- K（Key）：每个输入位置的键向量，用于与Query匹配
- V（Value）：每个输入位置的值向量，作为实际被聚合的信息
- d_k：键向量的维度，除以√d_k是为了防止点积过大导致softmax梯度消失

```python
import numpy as np

def scaled_dot_product_attention(Q, K, V, mask=None):
    """缩放点积注意力"""
    d_k = K.shape[-1]
    scores = np.dot(Q, K.T) / np.sqrt(d_k)  # (seq_len_q, seq_len_k)
    
    if mask is not None:
        scores = np.where(mask == 0, -1e9, scores)
    
    attention_weights = softmax(scores)  # (seq_len_q, seq_len_k)
    output = np.dot(attention_weights, V)  # (seq_len_q, d_v)
    
    return output, attention_weights

def softmax(x, axis=-1):
    exp_x = np.exp(x - np.max(x, axis=axis, keepdims=True))
    return exp_x / np.sum(exp_x, axis=axis, keepdims=True)
```

**多头注意力**（Multi-Head Attention）：

核心思想：不只用一组Q/K/V进行注意力计算，而是并行使用多组（头），每组关注不同的表示子空间。

MultiHead(Q, K, V) = Concat(head_1, ..., head_h) · W_O

其中每个 head_i = Attention(Q·W_Qi, K·W_Ki, V·W_Vi)

h=8的意思是将d_model=512拆分为8个64维的子空间，分别做注意力。不同的头可以关注不同的语言现象——有的头专注射程远距离的语法关系，有的头捕捉局部搭配，有的头关注语义相关词。

### 6.6.3 Transformer架构

2017年，Google提出Transformer（论文标题"Attention is All You Need"），完全摒弃了RNN结构，成为后续所有大语言模型的基础架构。

**编码器**（Encoder）：
每个编码器层包含两个子层：
1. 多头自注意力（Self-Attention）：Q=K=V=输入序列自己的表示，建立序列内部任意两位置之间的直接联系
2. 前馈网络（Feed-Forward Network）：两层全连接+ReLU激活，对每个位置独立进行非线性变换
每个子层后接残差连接和层归一化（Add & Norm）。

**解码器**（Decoder）：
每个解码器层包含三个子层：
1. 掩码多头自注意力：与编码器相同，但加入因果掩码（causal mask），确保位置i只能关注位置1到i-1
2. 交叉注意力：Q来自解码器，K和V来自编码器输出，实现输入到输出的信息传递
3. 前馈网络：同编码器

**位置编码**（Positional Encoding）：
由于Transformer不含RNN的顺序处理，需要显式注入位置信息。原始论文使用正弦位置编码：

PE(pos, 2i) = sin(pos / 10000^(2i/d_model))
PE(pos, 2i+1) = cos(pos / 10000^(2i/d_model))

这种设计使得模型能够:
- 轻松学习相对位置关系
- 处理训练时未见过长度的序列
- 不同频率的正弦波编码不同粒度的位置信息

**Transformer相比RNN的优势**：
- 并行计算：所有位置同时处理，训练效率大幅提升
- 长距离依赖：每一层任意两位置之间距离为O(1)，RNN为O(n)
- 可解释性：注意力权重可视化，便于分析模型"在看哪里"
- 可扩展性：参数量可以从数十万到数千亿，几乎没有架构瓶颈

### 6.6.4 从BERT到GPT：预训练范式的确立

**BERT**（Bidirectional Encoder Representations from Transformers，2018）：
- 仅使用Transformer编码器部分
- 掩码语言模型（MLM）：随机遮盖15%的token让模型预测，实现双向上下文理解
- 下一句预测（NSP）：判断两个句子是否连续
- 训练数据：BooksCorpus（8亿词）+ 英文维基百科（25亿词）
- 下游使用：微调（Fine-tuning），在BERT之上加一个简单分类层，利用少量标注数据即可达到SOTA
- BERT-base：110M参数，12层，768维；BERT-large：340M参数，24层，1024维

**GPT系列**（Generative Pre-trained Transformer）：
- 使用Transformer解码器部分（带因果掩码）
- 自回归语言模型：从左到右预测下一个token
- GPT-1（2018）：117M参数，预训练后在12个NLP任务中9个取得SOTA
- GPT-2（2019）：1.5B参数，论文因"对社会潜在影响"推迟发布完整模型
- GPT-3（2020）：175B参数，展示了few-shot甚至zero-shot能力，确立了"上游预训练+下游提示"的新范式
- GPT-4（2023）：多模态（文本+图像），在各种专业和学术基准上达到人类水平

**BERT vs GPT的关键差异**：
- BERT走编码器路径，擅长理解的判别式任务（分类、抽取、问答）
- GPT走解码器路径，擅长生成的创造式任务（写作、对话、编程）
- BERT看双向上下文，GPT只看单向（从左到右）
- BERT需要下游微调才能用，GPT可通过提示词直接完成任务

### 6.6.5 现代NLP技术栈

**Prompt工程**：通过精心构造输入提示来引导大模型完成特定任务，无需训练或微调。常用技巧包括：
- Few-shot提示：给出2-5个任务示例
- 思维链：要求模型分步骤推理，最后给出答案
- 角色设定：赋予模型特定身份和专业领域

**指令微调（Instruction Tuning）**：在多样化的人类指令数据上微调模型，使其更好理解和执行自然语言指令。代表性模型包括InstructGPT、ChatGPT、Alpaca等。核心思想是从单一任务微调扩展到"遵循任何指令"的通用能力。

**RLHF（基于人类反馈的强化学习）**：三步流程——
1. 收集人类偏好数据（对同一提示的多个回答排序）
2. 训练奖励模型（Reward Model）来预测人类偏好
3. 使用PPO算法微调语言模型以最大化奖励
这是ChatGPT等对话模型实现"有用、无害、诚实"目标的关键技术。

**检索增强生成（RAG）**：将信息检索与大模型生成结合：
- 当用户提问时，先检索相关知识库文档
- 将检索到的文档片段连同用户问题一起输入大模型
- 大模型基于检索到的精确信息而非仅靠参数记忆来生成答案
- 有效降低幻觉，提高答案的事实准确性
- 本系统的智能辅导模块即采用此架构

## 6.7 本章小结

本章介绍了自然语言处理的基础知识，包括文本预处理、词向量表示、语言模型、文本分类和机器翻译。NLP是AI领域的重要应用方向，随着大模型的发展，NLP技术正在快速进步。

---

## 练习题

### 选择题

1. TF-IDF的主要作用是什么？
   A. 文本分词
   B. 特征提取
   C. 情感分析
   D. 机器翻译

   **答案：B**

2. Word2Vec的两种训练方式是什么？
   A. CBOW和Skip-gram
   B. CNN和RNN
   C. 编码器和解码器
   D. 监督和无监督

   **答案：A**

### 编程题

1. 实现一个简单的情感分析系统。
2. 实现一个基于N-gram的语言模型。

---

## 思考题

1. 词袋模型和词向量模型各有什么优缺点？
2. 大语言模型如何改变了NLP的发展？
