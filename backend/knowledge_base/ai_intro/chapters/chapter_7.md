# 第七章：计算机视觉

## 7.1 计算机视觉概述

### 7.1.1 什么是计算机视觉

计算机视觉是人工智能的一个分支，致力于让计算机理解和分析图像和视频。

### 7.1.2 主要任务

1. **图像分类**：识别图像中的物体类别
2. **目标检测**：定位并识别图像中的多个物体
3. **图像分割**：将图像分割成不同区域
4. **图像生成**：生成新的图像

## 7.2 图像处理基础

### 7.2.1 图像表示

```python
import numpy as np

# 灰度图像
gray_image = np.random.randint(0, 256, (28, 28), dtype=np.uint8)

# 彩色图像 (RGB)
color_image = np.random.randint(0, 256, (28, 28, 3), dtype=np.uint8)
```

### 7.2.2 图像预处理

```python
def normalize_image(image):
    return image.astype(np.float32) / 255.0

def resize_image(image, target_size):
    # 简单的双线性插值
    h, w = image.shape[:2]
    th, tw = target_size
    
    # 计算缩放比例
    scale_h = h / th
    scale_w = w / tw
    
    resized = np.zeros((th, tw) + image.shape[2:])
    
    for i in range(th):
        for j in range(tw):
            # 计算原图坐标
            y = int(i * scale_h)
            x = int(j * scale_w)
            
            # 边界检查
            y = min(y, h - 1)
            x = min(x, w - 1)
            
            resized[i, j] = image[y, x]
    
    return resized
```

### 7.2.3 数据增强

```python
def random_flip(image, horizontal=True):
    if horizontal:
        return np.fliplr(image)
    return np.flipud(image)

def random_rotation(image, max_angle=15):
    angle = np.random.uniform(-max_angle, max_angle)
    # 简化版本，实际需要使用旋转矩阵
    return image

def random_crop(image, crop_size):
    h, w = image.shape[:2]
    ch, cw = crop_size
    
    y = np.random.randint(0, h - ch)
    x = np.random.randint(0, w - cw)
    
    return image[y:y+ch, x:x+cw]
```

## 7.3 图像分类

### 7.3.1 CNN图像分类器

```python
class ImageClassifier:
    def __init__(self, num_classes):
        self.num_classes = num_classes
        
        # 简化的CNN架构
        self.conv1 = Conv2D(3, 32, kernel_size=3, padding=1)
        self.pool1 = MaxPool2D(2, 2)
        
        self.conv2 = Conv2D(32, 64, kernel_size=3, padding=1)
        self.pool2 = MaxPool2D(2, 2)
        
        # 全连接层
        self.fc1 = Dense(64 * 8 * 8, 128)
        self.fc2 = Dense(128, num_classes)
    
    def forward(self, x):
        # 卷积层
        x = relu(self.conv1(x))
        x = self.pool1(x)
        
        x = relu(self.conv2(x))
        x = self.pool2(x)
        
        # 展平
        x = x.reshape(x.shape[0], -1)
        
        # 全连接层
        x = relu(self.fc1(x))
        x = softmax(self.fc2(x))
        
        return x
```

### 7.3.2 经典CNN架构

```python
# VGG风格的网络
class VGGBlock:
    def __init__(self, in_channels, out_channels, num_convs):
        self.convs = []
        for i in range(num_convs):
            in_ch = in_channels if i == 0 else out_channels
            self.convs.append(Conv2D(in_ch, out_channels, kernel_size=3, padding=1))
        self.pool = MaxPool2D(2, 2)
    
    def forward(self, x):
        for conv in self.convs:
            x = relu(conv(x))
        x = self.pool(x)
        return x

# ResNet残差块
class ResidualBlock:
    def __init__(self, channels):
        self.conv1 = Conv2D(channels, channels, kernel_size=3, padding=1)
        self.conv2 = Conv2D(channels, channels, kernel_size=3, padding=1)
    
    def forward(self, x):
        residual = x
        
        x = relu(self.conv1(x))
        x = self.conv2(x)
        
        # 残差连接
        x = x + residual
        x = relu(x)
        
        return x
```

## 7.4 目标检测

### 7.4.1 滑动窗口检测

```python
def sliding_window(image, window_size, step_size):
    windows = []
    h, w = image.shape[:2]
    wh, ww = window_size
    
    for y in range(0, h - wh + 1, step_size):
        for x in range(0, w - ww + 1, step_size):
            window = image[y:y+wh, x:x+ww]
            windows.append((x, y, window))
    
    return windows
```

### 7.4.2 非极大值抑制（NMS）

```python
def non_max_suppression(boxes, scores, threshold=0.5):
    # boxes: [[x1, y1, x2, y2], ...]
    # scores: [score1, score2, ...]
    
    if len(boxes) == 0:
        return []
    
    boxes = np.array(boxes)
    scores = np.array(scores)
    
    # 按分数排序
    indices = np.argsort(scores)[::-1]
    
    selected = []
    while len(indices) > 0:
        # 选择分数最高的框
        current = indices[0]
        selected.append(current)
        
        # 计算与其他框的IoU
        remaining = indices[1:]
        ious = np.array([compute_iou(boxes[current], boxes[i]) for i in remaining])
        
        # 过滤IoU大于阈值的框
        indices = remaining[ious <= threshold]
    
    return selected

def compute_iou(box1, box2):
    # 计算交集
    x1 = max(box1[0], box2[0])
    y1 = max(box1[1], box2[1])
    x2 = min(box1[2], box2[2])
    y2 = min(box1[3], box2[3])
    
    intersection = max(0, x2 - x1) * max(0, y2 - y1)
    
    # 计算并集
    area1 = (box1[2] - box1[0]) * (box1[3] - box1[1])
    area2 = (box2[2] - box2[0]) * (box2[3] - box2[1])
    union = area1 + area2 - intersection
    
    return intersection / union if union > 0 else 0
```

## 7.5 图像分割

### 7.5.1 语义分割

```python
class SemanticSegmentation:
    def __init__(self, num_classes):
        self.num_classes = num_classes
        
        # 编码器
        self.encoder = [
            Conv2D(3, 64, 3, padding=1),
            Conv2D(64, 128, 3, padding=1),
            Conv2D(128, 256, 3, padding=1)
        ]
        
        # 解码器
        self.decoder = [
            Conv2D(256, 128, 3, padding=1),
            Conv2D(128, 64, 3, padding=1),
            Conv2D(64, num_classes, 1)
        ]
    
    def forward(self, x):
        # 编码
        for conv in self.encoder:
            x = relu(conv(x))
            x = MaxPool2D(2, 2)(x)
        
        # 解码
        for conv in self.decoder:
            x = relu(conv(x))
            # 上采样
            x = self.upsample(x, scale_factor=2)
        
        return softmax(x)
    
    def upsample(self, x, scale_factor):
        # 简单的最近邻上采样
        h, w = x.shape[2:]
        new_h, new_w = h * scale_factor, w * scale_factor
        
        output = np.zeros((x.shape[0], x.shape[1], new_h, new_w))
        for i in range(new_h):
            for j in range(new_w):
                output[:, :, i, j] = x[:, :, i//scale_factor, j//scale_factor]
        
        return output
```

## 7.6 图像生成

### 7.6.1 生成对抗网络（GAN）

```python
class Generator:
    def __init__(self, latent_dim, output_channels):
        self.latent_dim = latent_dim
        
        # 全连接层
        self.fc = Dense(latent_dim, 256 * 7 * 7)
        
        # 转置卷积
        self.deconv1 = ConvTranspose2D(256, 128, 4, stride=2, padding=1)
        self.deconv2 = ConvTranspose2D(128, 64, 4, stride=2, padding=1)
        self.deconv3 = ConvTranspose2D(64, output_channels, 4, stride=2, padding=1)
    
    def forward(self, z):
        # 全连接
        x = relu(self.fc(z))
        x = x.reshape(-1, 256, 7, 7)
        
        # 转置卷积
        x = relu(self.deconv1(x))
        x = relu(self.deconv2(x))
        x = tanh(self.deconv3(x))
        
        return x

class Discriminator:
    def __init__(self, input_channels):
        self.conv1 = Conv2D(input_channels, 64, 4, stride=2, padding=1)
        self.conv2 = Conv2D(64, 128, 4, stride=2, padding=1)
        self.conv3 = Conv2D(128, 256, 4, stride=2, padding=1)
        
        self.fc = Dense(256 * 4 * 4, 1)
    
    def forward(self, x):
        x = leaky_relu(self.conv1(x), 0.2)
        x = leaky_relu(self.conv2(x), 0.2)
        x = leaky_relu(self.conv3(x), 0.2)
        
        x = x.reshape(x.shape[0], -1)
        x = sigmoid(self.fc(x))
        
        return x
```

## 7.7 本章小结

本章介绍了计算机视觉的基础知识，包括图像处理、图像分类、目标检测、图像分割和图像生成。计算机视觉是AI领域的重要应用方向，在自动驾驶、医疗影像、安防监控等领域有广泛应用。

---

## 练习题

### 选择题

1. CNN中的卷积层主要作用是什么？
   A. 降维
   B. 特征提取
   C. 分类
   D. 生成

   **答案：B**

2. 目标检测中的NMS用于什么？
   A. 特征提取
   B. 去除重复检测
   C. 图像增强
   D. 模型训练

   **答案：B**

### 编程题

1. 实现一个简单的图像分类器。
2. 实现NMS算法。

---

## 思考题

1. 比较目标检测和图像分割的区别和应用场景。
2. GAN在图像生成中有哪些应用？
