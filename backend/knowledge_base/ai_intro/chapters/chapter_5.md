# 第五章：深度学习

## 5.1 神经网络基础

### 5.1.1 人工神经元

人工神经元是神经网络的基本单元，模拟生物神经元的工作方式：

```python
import numpy as np

class Neuron:
    def __init__(self, n_inputs):
        self.weights = np.random.randn(n_inputs) * 0.01
        self.bias = 0
    
    def forward(self, x):
        z = np.dot(x, self.weights) + self.bias
        return self.activation(z)
    
    def activation(self, z):
        # ReLU激活函数
        return max(0, z)
```

### 5.1.2 激活函数

常用的激活函数：

```python
def sigmoid(z):
    return 1 / (1 + np.exp(-z))

def tanh(z):
    return np.tanh(z)

def relu(z):
    return np.maximum(0, z)

def leaky_relu(z, alpha=0.01):
    return np.where(z > 0, z, alpha * z)

def softmax(z):
    exp_z = np.exp(z - np.max(z))
    return exp_z / exp_z.sum(axis=0)
```

## 5.2 前馈神经网络

### 5.2.1 网络结构

```python
class NeuralNetwork:
    def __init__(self, layer_sizes):
        self.layers = []
        for i in range(len(layer_sizes) - 1):
            layer = {
                'weights': np.random.randn(layer_sizes[i], layer_sizes[i+1]) * 0.01,
                'bias': np.zeros(layer_sizes[i+1])
            }
            self.layers.append(layer)
    
    def forward(self, X):
        current = X
        for layer in self.layers:
            z = np.dot(current, layer['weights']) + layer['bias']
            current = relu(z)
        return current
```

### 5.2.2 反向传播算法

```python
class NeuralNetworkWithBP:
    def __init__(self, layer_sizes, learning_rate=0.01):
        self.layers = []
        self.learning_rate = learning_rate
        
        for i in range(len(layer_sizes) - 1):
            layer = {
                'weights': np.random.randn(layer_sizes[i], layer_sizes[i+1]) * 0.01,
                'bias': np.zeros(layer_sizes[i+1])
            }
            self.layers.append(layer)
    
    def forward(self, X):
        self.activations = [X]
        self.z_values = []
        
        current = X
        for layer in self.layers:
            z = np.dot(current, layer['weights']) + layer['bias']
            self.z_values.append(z)
            current = relu(z)
            self.activations.append(current)
        
        return current
    
    def backward(self, y_true, y_pred):
        m = y_true.shape[0]
        
        # 输出层梯度
        delta = y_pred - y_true
        
        # 反向传播
        for i in range(len(self.layers) - 1, -1, -1):
            # 计算梯度
            dW = np.dot(self.activations[i].T, delta) / m
            db = np.sum(delta, axis=0) / m
            
            # 更新参数
            self.layers[i]['weights'] -= self.learning_rate * dW
            self.layers[i]['bias'] -= self.learning_rate * db
            
            # 传播到上一层
            if i > 0:
                delta = np.dot(delta, self.layers[i]['weights'].T) * relu_derivative(self.z_values[i-1])
```

## 5.3 卷积神经网络（CNN）

### 5.3.1 卷积层

```python
class Conv2D:
    def __init__(self, in_channels, out_channels, kernel_size, stride=1, padding=0):
        self.in_channels = in_channels
        self.out_channels = out_channels
        self.kernel_size = kernel_size
        self.stride = stride
        self.padding = padding
        
        # 初始化卷积核
        self.filters = np.random.randn(
            out_channels, in_channels, kernel_size, kernel_size
        ) * 0.01
    
    def forward(self, X):
        # X shape: (batch, channels, height, width)
        batch_size, _, h, w = X.shape
        
        # 添加padding
        if self.padding > 0:
            X = np.pad(X, ((0,), (0,), (self.padding,), (self.padding,)))
        
        # 计算输出尺寸
        out_h = (h + 2 * self.padding - self.kernel_size) // self.stride + 1
        out_w = (w + 2 * self.padding - self.kernel_size) // self.stride + 1
        
        # 卷积操作
        output = np.zeros((batch_size, self.out_channels, out_h, out_w))
        
        for i in range(out_h):
            for j in range(out_w):
                h_start = i * self.stride
                h_end = h_start + self.kernel_size
                w_start = j * self.stride
                w_end = w_start + self.kernel_size
                
                X_slice = X[:, :, h_start:h_end, w_start:w_end]
                
                for f in range(self.out_channels):
                    output[:, f, i, j] = np.sum(
                        X_slice * self.filters[f], axis=(1, 2, 3)
                    )
        
        return output
```

### 5.3.2 池化层

```python
class MaxPool2D:
    def __init__(self, pool_size=2, stride=2):
        self.pool_size = pool_size
        self.stride = stride
    
    def forward(self, X):
        batch_size, channels, h, w = X.shape
        
        out_h = (h - self.pool_size) // self.stride + 1
        out_w = (w - self.pool_size) // self.stride + 1
        
        output = np.zeros((batch_size, channels, out_h, out_w))
        
        for i in range(out_h):
            for j in range(out_w):
                h_start = i * self.stride
                h_end = h_start + self.pool_size
                w_start = j * self.stride
                w_end = w_start + self.pool_size
                
                X_slice = X[:, :, h_start:h_end, w_start:w_end]
                output[:, :, i, j] = np.max(X_slice, axis=(2, 3))
        
        return output
```

## 5.4 循环神经网络（RNN）

### 5.4.1 基本RNN

```python
class RNN:
    def __init__(self, input_size, hidden_size, output_size):
        self.hidden_size = hidden_size
        
        # 权重初始化
        self.Wxh = np.random.randn(input_size, hidden_size) * 0.01
        self.Whh = np.random.randn(hidden_size, hidden_size) * 0.01
        self.Why = np.random.randn(hidden_size, output_size) * 0.01
        self.bh = np.zeros(hidden_size)
        self.by = np.zeros(output_size)
    
    def forward(self, X):
        batch_size, seq_length, _ = X.shape
        h = np.zeros((batch_size, self.hidden_size))
        
        self.hidden_states = [h]
        
        for t in range(seq_length):
            x = X[:, t, :]
            h = np.tanh(np.dot(x, self.Wxh) + np.dot(h, self.Whh) + self.bh)
            self.hidden_states.append(h)
        
        # 输出层
        y = np.dot(h, self.Why) + self.by
        return y
```

### 5.4.2 LSTM

```python
class LSTM:
    def __init__(self, input_size, hidden_size):
        self.hidden_size = hidden_size
        
        # 门控单元权重
        # 遗忘门
        self.Wf = np.random.randn(input_size + hidden_size, hidden_size) * 0.01
        self.bf = np.zeros(hidden_size)
        
        # 输入门
        self.Wi = np.random.randn(input_size + hidden_size, hidden_size) * 0.01
        self.bi = np.zeros(hidden_size)
        
        # 候选记忆
        self.Wc = np.random.randn(input_size + hidden_size, hidden_size) * 0.01
        self.bc = np.zeros(hidden_size)
        
        # 输出门
        self.Wo = np.random.randn(input_size + hidden_size, hidden_size) * 0.01
        self.bo = np.zeros(hidden_size)
    
    def forward(self, X):
        batch_size, seq_length, _ = X.shape
        h = np.zeros((batch_size, self.hidden_size))
        c = np.zeros((batch_size, self.hidden_size))
        
        for t in range(seq_length):
            x = X[:, t, :]
            combined = np.concatenate([x, h], axis=1)
            
            # 遗忘门
            f = sigmoid(np.dot(combined, self.Wf) + self.bf)
            
            # 输入门
            i = sigmoid(np.dot(combined, self.Wi) + self.bi)
            
            # 候选记忆
            c_tilde = np.tanh(np.dot(combined, self.Wc) + self.bc)
            
            # 更新记忆
            c = f * c + i * c_tilde
            
            # 输出门
            o = sigmoid(np.dot(combined, self.Wo) + self.bo)
            
            # 更新隐藏状态
            h = o * np.tanh(c)
        
        return h, c
```

## 5.5 Transformer

### 5.5.1 自注意力机制

```python
def self_attention(Q, K, V, d_k):
    # 计算注意力分数
    scores = np.dot(Q, K.T) / np.sqrt(d_k)
    
    # Softmax归一化
    attention_weights = softmax(scores)
    
    # 加权求和
    output = np.dot(attention_weights, V)
    
    return output, attention_weights
```

### 5.5.2 多头注意力

```python
class MultiHeadAttention:
    def __init__(self, d_model, n_heads):
        self.d_model = d_model
        self.n_heads = n_heads
        self.d_k = d_model // n_heads
        
        # 权重矩阵
        self.Wq = np.random.randn(d_model, d_model) * 0.01
        self.Wk = np.random.randn(d_model, d_model) * 0.01
        self.Wv = np.random.randn(d_model, d_model) * 0.01
        self.Wo = np.random.randn(d_model, d_model) * 0.01
    
    def forward(self, Q, K, V):
        batch_size = Q.shape[0]
        
        # 线性变换
        Q = np.dot(Q, self.Wq)
        K = np.dot(K, self.Wk)
        V = np.dot(V, self.Wv)
        
        # 分割多头
        Q = Q.reshape(batch_size, -1, self.n_heads, self.d_k).transpose(0, 2, 1, 3)
        K = K.reshape(batch_size, -1, self.n_heads, self.d_k).transpose(0, 2, 1, 3)
        V = V.reshape(batch_size, -1, self.n_heads, self.d_k).transpose(0, 2, 1, 3)
        
        # 计算注意力
        attention_output, _ = self_attention(Q, K, V, self.d_k)
        
        # 拼接多头
        attention_output = attention_output.transpose(0, 2, 1, 3).reshape(batch_size, -1, self.d_model)
        
        # 输出线性变换
        output = np.dot(attention_output, self.Wo)
        
        return output
```

## 5.6 本章小结

本章介绍了深度学习的基础知识，包括神经网络、CNN、RNN和Transformer。深度学习是当前AI领域最活跃的研究方向之一，在图像识别、语音处理、自然语言处理等领域取得了突破性进展。

---

## 练习题

### 选择题

1. 以下哪种网络结构最适合处理图像数据？
   A. RNN
   B. CNN
   C. LSTM
   D. Transformer

   **答案：B**

2. Transformer的核心机制是什么？
   A. 卷积
   B. 池化
   C. 自注意力
   D. 循环

   **答案：C**

### 编程题

1. 实现一个简单的CNN用于MNIST手写数字识别。
2. 实现一个基本的LSTM用于序列分类。

---

## 思考题

1. 比较CNN和RNN在处理不同类型数据时的优缺点。
2. Transformer为什么能够取代RNN成为主流的序列模型？
