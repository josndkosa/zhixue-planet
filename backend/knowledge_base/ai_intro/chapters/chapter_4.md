# 第四章：机器学习基础

## 4.1 机器学习概述

### 4.1.1 什么是机器学习

机器学习是人工智能的一个分支，它使计算机能够从数据中学习，而无需显式编程。

### 4.1.2 机器学习的类型

1. **监督学习**：使用带标签的数据进行学习
2. **无监督学习**：从无标签数据中发现模式
3. **强化学习**：通过与环境交互进行学习

## 4.2 监督学习

### 4.2.1 线性回归

线性回归用于预测连续值，模型形式为：

```
y = w₁x₁ + w₂x₂ + ... + wₙxₙ + b
```

**Python实现**：
```python
import numpy as np

class LinearRegression:
    def __init__(self, learning_rate=0.01, n_iterations=1000):
        self.learning_rate = learning_rate
        self.n_iterations = n_iterations
        self.weights = None
        self.bias = None
    
    def fit(self, X, y):
        n_samples, n_features = X.shape
        self.weights = np.zeros(n_features)
        self.bias = 0
        
        for _ in range(self.n_iterations):
            y_pred = np.dot(X, self.weights) + self.bias
            
            # 计算梯度
            dw = (1/n_samples) * np.dot(X.T, (y_pred - y))
            db = (1/n_samples) * np.sum(y_pred - y)
            
            # 更新参数
            self.weights -= self.learning_rate * dw
            self.bias -= self.learning_rate * db
    
    def predict(self, X):
        return np.dot(X, self.weights) + self.bias
```

### 4.2.2 逻辑回归

逻辑回归用于二分类问题，使用sigmoid函数将输出映射到[0,1]：

```python
def sigmoid(z):
    return 1 / (1 + np.exp(-z))

class LogisticRegression:
    def __init__(self, learning_rate=0.01, n_iterations=1000):
        self.learning_rate = learning_rate
        self.n_iterations = n_iterations
        self.weights = None
        self.bias = None
    
    def fit(self, X, y):
        n_samples, n_features = X.shape
        self.weights = np.zeros(n_features)
        self.bias = 0
        
        for _ in range(self.n_iterations):
            linear_model = np.dot(X, self.weights) + self.bias
            y_pred = sigmoid(linear_model)
            
            dw = (1/n_samples) * np.dot(X.T, (y_pred - y))
            db = (1/n_samples) * np.sum(y_pred - y)
            
            self.weights -= self.learning_rate * dw
            self.bias -= self.learning_rate * db
    
    def predict(self, X):
        linear_model = np.dot(X, self.weights) + self.bias
        y_pred = sigmoid(linear_model)
        return (y_pred >= 0.5).astype(int)
```

### 4.2.3 决策树

决策树通过递归地选择最优特征进行分裂：

```python
class DecisionTree:
    def __init__(self, max_depth=10):
        self.max_depth = max_depth
        self.tree = None
    
    def fit(self, X, y):
        self.tree = self._build_tree(X, y, depth=0)
    
    def _build_tree(self, X, y, depth):
        n_samples, n_features = X.shape
        n_classes = len(np.unique(y))
        
        # 停止条件
        if depth >= self.max_depth or n_classes == 1:
            return {"leaf": True, "class": np.bincount(y).argmax()}
        
        # 找最佳分裂
        best_feature, best_threshold = self._find_best_split(X, y)
        
        # 分裂数据
        left_mask = X[:, best_feature] <= best_threshold
        right_mask = ~left_mask
        
        # 递归构建子树
        left_tree = self._build_tree(X[left_mask], y[left_mask], depth + 1)
        right_tree = self._build_tree(X[right_mask], y[right_mask], depth + 1)
        
        return {
            "leaf": False,
            "feature": best_feature,
            "threshold": best_threshold,
            "left": left_tree,
            "right": right_tree
        }
    
    def _find_best_split(self, X, y):
        # 使用信息增益或基尼系数选择最佳分裂
        best_gain = -1
        best_feature = None
        best_threshold = None
        
        for feature in range(X.shape[1]):
            thresholds = np.unique(X[:, feature])
            for threshold in thresholds:
                gain = self._information_gain(X, y, feature, threshold)
                if gain > best_gain:
                    best_gain = gain
                    best_feature = feature
                    best_threshold = threshold
        
        return best_feature, best_threshold
    
    def _information_gain(self, X, y, feature, threshold):
        # 计算信息增益
        parent_entropy = self._entropy(y)
        
        left_mask = X[:, feature] <= threshold
        right_mask = ~left_mask
        
        if np.sum(left_mask) == 0 or np.sum(right_mask) == 0:
            return 0
        
        n = len(y)
        n_left = np.sum(left_mask)
        n_right = np.sum(right_mask)
        
        left_entropy = self._entropy(y[left_mask])
        right_entropy = self._entropy(y[right_mask])
        
        child_entropy = (n_left/n) * left_entropy + (n_right/n) * right_entropy
        
        return parent_entropy - child_entropy
    
    def _entropy(self, y):
        _, counts = np.unique(y, return_counts=True)
        probabilities = counts / len(y)
        return -np.sum(probabilities * np.log2(probabilities + 1e-10))
```

## 4.3 无监督学习

### 4.3.1 K-Means聚类

K-Means是一种经典的聚类算法：

```python
class KMeans:
    def __init__(self, n_clusters=3, max_iterations=100):
        self.n_clusters = n_clusters
        self.max_iterations = max_iterations
        self.centroids = None
    
    def fit(self, X):
        # 随机初始化质心
        idx = np.random.choice(X.shape[0], self.n_clusters, replace=False)
        self.centroids = X[idx]
        
        for _ in range(self.max_iterations):
            # 分配样本到最近的质心
            labels = self._assign_clusters(X)
            
            # 更新质心
            new_centroids = np.array([
                X[labels == i].mean(axis=0) 
                for i in range(self.n_clusters)
            ])
            
            # 检查收敛
            if np.allclose(self.centroids, new_centroids):
                break
            
            self.centroids = new_centroids
        
        return labels
    
    def _assign_clusters(self, X):
        distances = np.array([
            np.linalg.norm(X - centroid, axis=1) 
            for centroid in self.centroids
        ])
        return np.argmin(distances, axis=0)
    
    def predict(self, X):
        return self._assign_clusters(X)
```

### 4.3.2 主成分分析（PCA）

PCA用于降维，通过找到数据方差最大的方向：

```python
class PCA:
    def __init__(self, n_components=2):
        self.n_components = n_components
        self.components = None
        self.mean = None
    
    def fit(self, X):
        # 中心化数据
        self.mean = np.mean(X, axis=0)
        X_centered = X - self.mean
        
        # 计算协方差矩阵
        cov_matrix = np.cov(X_centered.T)
        
        # 特征值分解
        eigenvalues, eigenvectors = np.linalg.eigh(cov_matrix)
        
        # 选择前n_components个特征向量
        idx = np.argsort(eigenvalues)[::-1]
        self.components = eigenvectors[:, idx[:self.n_components]]
    
    def transform(self, X):
        X_centered = X - self.mean
        return X_centered @ self.components
```

## 4.4 模型评估

### 4.4.1 评估指标

```python
def accuracy_score(y_true, y_pred):
    return np.sum(y_true == y_pred) / len(y_true)

def precision_score(y_true, y_pred):
    tp = np.sum((y_true == 1) & (y_pred == 1))
    fp = np.sum((y_true == 0) & (y_pred == 1))
    return tp / (tp + fp) if (tp + fp) > 0 else 0

def recall_score(y_true, y_pred):
    tp = np.sum((y_true == 1) & (y_pred == 1))
    fn = np.sum((y_true == 1) & (y_pred == 0))
    return tp / (tp + fn) if (tp + fn) > 0 else 0

def f1_score(y_true, y_pred):
    precision = precision_score(y_true, y_pred)
    recall = recall_score(y_true, y_pred)
    return 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0
```

### 4.4.2 交叉验证

```python
def cross_validation(model, X, y, k=5):
    fold_size = len(X) // k
    scores = []
    
    for i in range(k):
        # 划分训练集和验证集
        val_start = i * fold_size
        val_end = val_start + fold_size
        
        X_val = X[val_start:val_end]
        y_val = y[val_start:val_end]
        X_train = np.concatenate([X[:val_start], X[val_end:]])
        y_train = np.concatenate([y[:val_start], y[val_end:]])
        
        # 训练和评估
        model.fit(X_train, y_train)
        y_pred = model.predict(X_val)
        score = accuracy_score(y_val, y_pred)
        scores.append(score)
    
    return np.mean(scores), np.std(scores)
```

## 4.5 特征工程

### 4.5.1 特征缩放

```python
def standardize(X):
    mean = np.mean(X, axis=0)
    std = np.std(X, axis=0)
    return (X - mean) / std

def normalize(X):
    min_val = np.min(X, axis=0)
    max_val = np.max(X, axis=0)
    return (X - min_val) / (max_val - min_val)
```

### 4.5.2 特征选择

```python
def select_features_by_correlation(X, y, threshold=0.5):
    correlations = np.array([np.corrcoef(X[:, i], y)[0, 1] 
                            for i in range(X.shape[1])])
    selected = np.abs(correlations) > threshold
    return X[:, selected], np.where(selected)[0]
```

## 4.6 本章小结

本章介绍了机器学习的基础知识，包括监督学习、无监督学习、模型评估和特征工程。掌握这些基础知识对于理解和应用更高级的机器学习算法至关重要。

---

## 练习题

### 选择题

1. 以下哪个是监督学习算法？
   A. K-Means
   B. PCA
   C. 逻辑回归
   D. 以上都不是

   **答案：C**

2. 交叉验证的目的是什么？
   A. 增加训练数据
   B. 评估模型泛化能力
   C. 减少过拟合
   D. 提高训练速度

   **答案：B**

### 编程题

1. 实现一个简单的KNN分类器。
2. 使用决策树实现一个分类任务。

---

## 思考题

1. 比较监督学习和无监督学习的应用场景。
2. 特征工程为什么重要？如何进行有效的特征工程？
