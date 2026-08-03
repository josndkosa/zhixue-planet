# 第三章：知识表示

## 3.1 知识表示概述

知识表示是人工智能的核心问题之一，涉及如何将人类知识编码为计算机可以处理的形式。

### 3.1.1 知识的类型

1. **事实性知识**：客观存在的事实
2. **过程性知识**：如何做某事的知识
3. **元知识**：关于知识的知识
4. **启发式知识**：经验性的规则

### 3.1.2 知识表示的要求

- **表达能力**：能够表示所需的知识
- **推理效率**：支持高效的推理
- **可理解性**：易于人类理解和维护
- **可扩展性**：便于知识的添加和修改

## 3.2 谓词逻辑表示

### 3.2.1 一阶谓词逻辑

一阶谓词逻辑是一种形式化的知识表示方法，包括：

- **个体常量**：表示特定对象，如John、Mary
- **谓词**：表示对象的性质或关系，如Human(x)、Loves(x,y)
- **量词**：
  - 全称量词∀：表示"对于所有"
  - 存在量词∃：表示"存在"

### 3.2.2 谓词逻辑示例

```prolog
% 事实
human(socrates).
mortal(X) :- human(X).

% 查询
?- mortal(socrates).  % 返回：true
```

### 3.2.3 谓词逻辑的优点与局限

**优点**：
- 精确、无歧义
- 有完善的推理规则
- 表达能力强

**局限**：
- 难以表示不确定知识
- 推理效率较低
- 知识获取困难

## 3.3 产生式系统

### 3.3.1 产生式规则

产生式系统使用IF-THEN规则表示知识：

```
IF 条件 THEN 结论/动作
```

### 3.3.2 产生式系统的组成

1. **规则库**：存储所有产生式规则
2. **工作存储器**：存储当前事实
3. **推理引擎**：执行推理的机制

### 3.3.3 推理方式

- **前向推理**：从已知事实出发，应用规则推导出新事实
- **后向推理**：从目标出发，寻找支持目标的事实

### 3.3.4 产生式系统示例

```python
# 产生式规则
rules = [
    {"if": ["has_fever", "has_cough"], "then": "possible_flu"},
    {"if": ["possible_flu", "has_body_aches"], "then": "likely_flu"},
    {"if": ["likely_flu"], "then": "recommend_rest"}
]

# 前向推理
def forward_chaining(facts, rules):
    new_facts = set(facts)
    changed = True
    
    while changed:
        changed = False
        for rule in rules:
            if all(f in new_facts for f in rule["if"]):
                if rule["then"] not in new_facts:
                    new_facts.add(rule["then"])
                    changed = True
    
    return new_facts
```

## 3.4 语义网络

### 3.4.1 语义网络的概念

语义网络使用图结构表示知识，其中：
- **节点**：表示概念或对象
- **边**：表示概念之间的关系

### 3.4.2 常见关系类型

- **IS-A**：表示继承关系
- **PART-OF**：表示部分-整体关系
- **HAS-A**：表示属性关系
- **CAN**：表示能力关系

### 3.4.3 语义网络示例

```python
# 语义网络表示
semantic_net = {
    "动物": {"is_a": "生物", "has": ["生命", "运动能力"]},
    "鸟": {"is_a": "动物", "has": ["翅膀", "羽毛"], "can": ["飞"]},
    "企鹅": {"is_a": "鸟", "can": ["游泳"], "cannot": ["飞"]},
    "鹦鹉": {"is_a": "鸟", "can": ["飞", "说话"]}
}

# 继承推理
def get_properties(concept, net):
    properties = set()
    
    # 获取直接属性
    if concept in net:
        for key, values in net[concept].items():
            if isinstance(values, list):
                properties.update(values)
            else:
                properties.add(values)
    
    # 递归获取继承属性
    if concept in net and "is_a" in net[concept]:
        parent = net[concept]["is_a"]
        properties.update(get_properties(parent, net))
    
    return properties
```

## 3.5 框架表示

### 3.5.1 框架的概念

框架是一种结构化的知识表示方法，类似于面向对象编程中的类。

### 3.5.2 框架的组成

- **框架名**：标识框架
- **槽（Slot）**：描述属性
- **侧面（Facet）**：槽的属性
- **值**：槽的具体值

### 3.5.3 框架示例

```python
# 框架表示
frames = {
    "学生": {
        "slots": {
            "姓名": {"type": "string", "required": True},
            "年龄": {"type": "integer", "min": 6, "max": 100},
            "专业": {"type": "string"},
            "成绩": {"type": "list", "default": []}
        },
        "methods": {
            "calculate_average": "计算平均成绩"
        }
    },
    "研究生": {
        "inherit": "学生",
        "slots": {
            "研究方向": {"type": "string"},
            "导师": {"type": "string"}
        }
    }
}
```

## 3.6 知识图谱

### 3.6.1 知识图谱的概念

知识图谱是一种大规模的知识表示形式，使用图结构组织实体和关系。

### 3.6.2 知识图谱的组成

- **实体**：现实世界中的对象
- **关系**：实体之间的联系
- **属性**：实体的特征

### 3.6.3 知识图谱示例

```python
# 知识图谱三元组
knowledge_graph = [
    ("爱因斯坦", "出生地", "德国"),
    ("爱因斯坦", "职业", "物理学家"),
    ("爱因斯坦", "成就", "相对论"),
    ("相对论", "类型", "物理理论"),
    ("德国", "位于", "欧洲")
]

# 知识推理
def find_relation(graph, entity, relation):
    return [triple[2] for triple in graph 
            if triple[0] == entity and triple[1] == relation]

def find_path(graph, start, end, max_depth=3):
    # BFS查找两个实体之间的关系路径
    from collections import deque
    queue = deque([(start, [])])
    visited = {start}
    
    while queue:
        current, path = queue.popleft()
        
        if current == end:
            return path
        
        if len(path) >= max_depth:
            continue
        
        for triple in graph:
            if triple[0] == current and triple[2] not in visited:
                visited.add(triple[2])
                queue.append((triple[2], path + [(triple[1], triple[2])]))
    
    return None
```

## 3.7 本章小结

本章介绍了多种知识表示方法，每种方法都有其适用场景：
- 谓词逻辑适合精确推理
- 产生式系统适合规则性知识
- 语义网络适合概念关系
- 框架适合结构化知识
- 知识图谱适合大规模知识

选择合适的知识表示方法需要考虑问题特性和系统需求。

---

## 练习题

### 选择题

1. 以下哪种知识表示方法最适合表示继承关系？
   A. 谓词逻辑
   B. 产生式系统
   C. 语义网络
   D. 框架

   **答案：C**

2. 产生式系统的推理方式包括：
   A. 前向推理
   B. 后向推理
   C. 以上都是
   D. 以上都不是

   **答案：C**

### 编程题

1. 使用谓词逻辑表示"所有哺乳动物都是恒温动物"，并实现推理。
2. 实现一个简单的知识图谱查询系统。

---

## 思考题

1. 比较谓词逻辑和语义网络在知识表示上的优缺点。
2. 知识图谱如何支持智能问答系统？
