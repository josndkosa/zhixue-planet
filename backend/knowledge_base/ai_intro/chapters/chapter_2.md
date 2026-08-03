# 第二章：搜索算法

## 2.1 状态空间搜索

### 2.1.1 状态空间表示

状态空间是描述问题所有可能状态的集合。一个状态空间通常由以下要素组成：

- **初始状态**：问题的起始状态
- **目标状态**：期望达到的最终状态
- **操作符**：从一个状态转换到另一个状态的规则
- **路径代价**：从一个状态到另一个状态的代价

### 2.1.2 问题求解的搜索过程

```
初始状态 → 应用操作符 → 新状态 → 检查是否为目标 → 继续搜索或返回结果
```

## 2.2 盲目搜索算法

### 2.2.1 广度优先搜索（BFS）

**算法思想**：逐层扩展节点，先访问所有深度为n的节点，再访问深度为n+1的节点。

**特点**：
- 完备性：是（如果解存在，一定能找到）
- 最优性：是（如果所有操作符代价相同）
- 时间复杂度：O(b^d)
- 空间复杂度：O(b^d)

其中b是分支因子，d是解的深度。

**Python实现**：
```python
from collections import deque

def bfs(graph, start, goal):
    queue = deque([(start, [start])])
    visited = {start}
    
    while queue:
        node, path = queue.popleft()
        
        if node == goal:
            return path
        
        for neighbor in graph[node]:
            if neighbor not in visited:
                visited.add(neighbor)
                queue.append((neighbor, path + [neighbor]))
    
    return None
```

### 2.2.2 深度优先搜索（DFS）

**算法思想**：沿着一条路径尽可能深地探索，直到达到目标或无法继续，然后回溯。

**特点**：
- 完备性：否（可能陷入无限深的路径）
- 最优性：否
- 时间复杂度：O(b^m)
- 空间复杂度：O(bm)

其中m是最大深度。

**Python实现**：
```python
def dfs(graph, start, goal, visited=None):
    if visited is None:
        visited = set()
    
    visited.add(start)
    
    if start == goal:
        return [start]
    
    for neighbor in graph[start]:
        if neighbor not in visited:
            path = dfs(graph, neighbor, goal, visited)
            if path:
                return [start] + path
    
    return None
```

### 2.2.3 迭代加深搜索（IDDFS）

**算法思想**：结合BFS和DFS的优点，逐步增加搜索深度限制。

**特点**：
- 完备性：是
- 最优性：是（如果所有操作符代价相同）
- 时间复杂度：O(b^d)
- 空间复杂度：O(bd)

## 2.3 启发式搜索算法

### 2.3.1 启发式函数

启发式函数h(n)估计从节点n到目标的最小代价。好的启发式函数应该：
- 可采纳性：不高估实际代价
- 一致性：满足三角不等式

### 2.3.2 A*搜索算法

**算法思想**：使用评估函数f(n) = g(n) + h(n)选择节点扩展，其中g(n)是从起点到n的实际代价，h(n)是从n到目标的启发式估计。

**特点**：
- 完备性：是
- 最优性：是（如果h(n)可采纳）
- 时间复杂度：指数级，但比BFS高效

**Python实现**：
```python
import heapq

def astar(graph, start, goal, h):
    open_set = [(0, start)]
    came_from = {}
    g_score = {start: 0}
    f_score = {start: h(start, goal)}
    
    while open_set:
        _, current = heapq.heappop(open_set)
        
        if current == goal:
            return reconstruct_path(came_from, current)
        
        for neighbor, cost in graph[current]:
            tentative_g = g_score[current] + cost
            
            if neighbor not in g_score or tentative_g < g_score[neighbor]:
                came_from[neighbor] = current
                g_score[neighbor] = tentative_g
                f_score[neighbor] = tentative_g + h(neighbor, goal)
                heapq.heappush(open_set, (f_score[neighbor], neighbor))
    
    return None

def reconstruct_path(came_from, current):
    path = [current]
    while current in came_from:
        current = came_from[current]
        path.append(current)
    return path[::-1]
```

### 2.3.3 贪心最佳优先搜索

**算法思想**：只使用启发式函数f(n) = h(n)，选择离目标最近的节点。

**特点**：
- 不一定最优
- 速度快，但可能找不到解

## 2.4 博弈搜索

### 2.4.1 极小极大算法

**算法思想**：在博弈树中，最大化玩家选择最大值，最小化玩家选择最小值。

**Python实现**：
```python
def minimax(game_state, depth, maximizing_player):
    if depth == 0 or game_state.is_terminal():
        return evaluate(game_state)
    
    if maximizing_player:
        max_eval = float('-inf')
        for move in game_state.get_moves():
            eval = minimax(game_state.make_move(move), depth - 1, False)
            max_eval = max(max_eval, eval)
        return max_eval
    else:
        min_eval = float('inf')
        for move in game_state.get_moves():
            eval = minimax(game_state.make_move(move), depth - 1, True)
            min_eval = min(min_eval, eval)
        return min_eval
```

### 2.4.2 Alpha-Beta剪枝

**算法思想**：在极小极大算法基础上，通过维护alpha和beta值来剪枝，减少搜索节点数。

**Python实现**：
```python
def alphabeta(state, depth, alpha, beta, maximizing):
    if depth == 0 or state.is_terminal():
        return evaluate(state)
    
    if maximizing:
        value = float('-inf')
        for move in state.get_moves():
            value = max(value, alphabeta(state.make_move(move), depth-1, alpha, beta, False))
            alpha = max(alpha, value)
            if alpha >= beta:
                break  # Beta剪枝
        return value
    else:
        value = float('inf')
        for move in state.get_moves():
            value = min(value, alphabeta(state.make_move(move), depth-1, alpha, beta, True))
            beta = min(beta, value)
            if alpha >= beta:
                break  # Alpha剪枝
        return value
```

**优化效果**：
- 最佳情况（完美排序）：从O(b^d)降至O(b^(d/2))
- 实际效果取决于节点排序质量
- 配合移动排序启发式（如历史启发式）可大幅提升效率
- 示例：在象棋中，无剪枝需搜索约35^6≈18亿个节点，Alpha-Beta可将有效分支因子降至约6，仅需约4.6万个节点

## 2.5 高级搜索算法

### 2.5.1 IDA*算法

IDA*（迭代加深A*）结合了迭代加深的深度优先搜索和A*的启发式评估。

**算法思想**：以深度优先方式搜索，但使用f(n) = g(n) + h(n)作为深度限制的阈值。每次迭代将阈值设为上一轮超出阈值的最小f值。

```python
def ida_star(start, goal, h):
    bound = h(start, goal)
    path = [start]
    
    while True:
        result, new_bound = depth_limited_search(path, 0, bound, goal, h)
        if isinstance(result, list):
            return result  # 找到解
        if new_bound == float('inf'):
            return None  # 无解
        bound = new_bound

def depth_limited_search(path, g, bound, goal, h):
    node = path[-1]
    f = g + h(node, goal)
    
    if f > bound:
        return None, f
    if node == goal:
        return path, bound
    
    min_exceed = float('inf')
    for neighbor in get_neighbors(node):
        if neighbor not in path:  # 避免环
            path.append(neighbor)
            result, new_bound = depth_limited_search(path, g + 1, bound, goal, h)
            if isinstance(result, list):
                return result, bound
            min_exceed = min(min_exceed, new_bound)
            path.pop()
    
    return None, min_exceed
```

**IDA* vs A* 对比**：
- IDA*空间复杂度O(bd)远优于A*的O(b^d)
- IDA*不需要维护open/closed表，实现更简洁
- IDA*对启发式函数的一致性要求低
- 适合状态空间巨大且内存受限的场景（如15数码问题）
- 缺点：需要重新生成已经访问过的节点

### 2.5.2 启发式函数设计

好的启发式函数是搜索算法效率的关键。启发式函数的性质：

**可采纳性（Admissibility）**：h(n)永远不会高估从n到目标的实际代价。满足可采纳性时，A*保证找到最优解。

**一致性（Consistency/Monotonicity）**：h(n) ≤ c(n,n') + h(n')，即三角不等式。一致性比可采纳性更强，保证A*在第一次遇到一个节点时就已经找到了到达它的最优路径。

**支配关系（Dominance）**：h₁支配h₂若对所有n有h₁(n) ≥ h₂(n)。越接近真实代价的启发式函数搜索效率越高。

**常见启发式设计方法**：
- 松弛问题法：去掉原问题的某些约束，求解松弛后的问题。例如8数码问题中，曼哈顿距离来自"棋子可以穿越其他棋子"的松弛。
- 模式数据库：预先计算子问题的精确解，供搜索时查表。
- 学习型启发式：运用机器学习从历史搜索数据中学习启发式函数。
- 组合启发式：取多个可采纳启发式的最大值，h(n) = max(h₁(n), h₂(n), ...)

### 2.5.3 蒙特卡洛树搜索（MCTS）

MCTS是AlphaGo的核心搜索算法，广泛应用于博弈和规划问题。它不依赖领域知识（可以不使用启发式函数），通过随机模拟评估状态价值。

**MCTS的四个步骤**：
1. **选择**：从根节点开始，按UCB1公式选择最有潜力的子节点，直到到达未完全扩展的节点
2. **扩展**：添加一个新的子节点
3. **模拟**：从新节点开始随机走子直到终局
4. **反向传播**：将模拟结果沿路径向上更新所有祖先节点的统计信息

```python
import math

class MCTSNode:
    def __init__(self, state, parent=None):
        self.state = state
        self.parent = parent
        self.children = []
        self.visits = 0
        self.wins = 0
    
    def ucb1(self, explore_weight=1.4):
        if self.visits == 0:
            return float('inf')
        exploitation = self.wins / self.visits
        exploration = explore_weight * math.sqrt(math.log(self.parent.visits) / self.visits)
        return exploitation + exploration

def mcts(root_state, iterations=1000):
    root = MCTSNode(root_state)
    
    for _ in range(iterations):
        node = root
        # 1. 选择
        if node.children:
            node = max(node.children, key=lambda n: n.ucb1())
        # 2. 扩展
        if not node.state.is_terminal() and not node.children:
            for move in node.state.get_moves():
                child = MCTSNode(node.state.make_move(move), parent=node)
                node.children.append(child)
            node = node.children[0]
        # 3. 模拟
        result = random_simulation(node.state)
        # 4. 反向传播
        while node:
            node.visits += 1
            if node.state.current_player == result:
                node.wins += 1
            node = node.parent
    
    return max(root.children, key=lambda n: n.visits).state.last_move
```

**MCTS的优势**：
- 无需领域评价函数，只需知道规则和终局判断
- 任何时候可以停止并返回当前最佳走法（随时终止性）
- 搜索自然地集中在更有潜力的分支上
- 可以融入神经网络作为先验（如AlphaGo的策略网络和价值网络），形成"直觉+搜索"的混合系统

## 2.6 本章小结

本章介绍了状态空间搜索的基本概念和各种搜索算法。盲目搜索适用于状态空间较小的问题，启发式搜索能够更高效地找到解，博弈搜索则用于对抗性环境。选择合适的搜索算法需要考虑问题特性和性能要求。

---

## 练习题

### 选择题

1. 以下哪种搜索算法保证能找到最优解？
   A. 深度优先搜索
   B. 广度优先搜索
   C. 贪心最佳优先搜索
   D. 以上都不是

   **答案：B**

2. A*算法的评估函数是什么？
   A. f(n) = g(n)
   B. f(n) = h(n)
   C. f(n) = g(n) + h(n)
   D. f(n) = g(n) * h(n)

   **答案：C**

### 编程题

1. 实现一个解决8数码问题的A*算法。
2. 实现Alpha-Beta剪枝算法用于井字棋游戏。

---

## 思考题

1. 在什么情况下，深度优先搜索比广度优先搜索更合适？
2. 如何设计一个好的启发式函数？
