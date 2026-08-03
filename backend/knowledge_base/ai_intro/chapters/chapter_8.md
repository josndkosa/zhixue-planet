# 第八章：强化学习

## 8.1 强化学习概述

### 8.1.1 什么是强化学习

强化学习是机器学习的一个分支，智能体通过与环境交互来学习最优策略。

### 8.1.2 强化学习的核心概念

- **智能体（Agent）**：学习和决策的主体
- **环境（Environment）**：智能体交互的外部世界
- **状态（State）**：环境的当前情况
- **动作（Action）**：智能体可以采取的行为
- **奖励（Reward）**：环境对智能体动作的反馈
- **策略（Policy）**：从状态到动作的映射

## 8.2 马尔可夫决策过程（MDP）

### 8.2.1 MDP的定义

MDP是一个五元组 (S, A, P, R, γ)：
- S：状态集合
- A：动作集合
- P：状态转移概率
- R：奖励函数
- γ：折扣因子

### 8.2.2 值函数

```python
# 状态值函数 V(s)
def state_value_function(env, policy, gamma=0.99, theta=1e-6):
    V = {s: 0 for s in env.states}
    
    while True:
        delta = 0
        for s in env.states:
            v = V[s]
            
            # 计算新值
            new_v = 0
            for a in env.actions:
                action_prob = policy[s][a]
                for next_state, prob, reward in env.transitions(s, a):
                    new_v += action_prob * prob * (reward + gamma * V[next_state])
            
            V[s] = new_v
            delta = max(delta, abs(v - V[s]))
        
        if delta < theta:
            break
    
    return V

# 动作值函数 Q(s, a)
def action_value_function(env, V, gamma=0.99):
    Q = {}
    
    for s in env.states:
        for a in env.actions:
            q = 0
            for next_state, prob, reward in env.transitions(s, a):
                q += prob * (reward + gamma * V[next_state])
            Q[(s, a)] = q
    
    return Q
```

## 8.3 动态规划

### 8.3.1 策略迭代

```python
def policy_iteration(env, gamma=0.99):
    # 初始化随机策略
    policy = {s: {a: 1/len(env.actions) for a in env.actions} 
              for s in env.states}
    
    while True:
        # 策略评估
        V = state_value_function(env, policy, gamma)
        
        # 策略改进
        new_policy = {}
        for s in env.states:
            # 找到最优动作
            best_action = None
            best_value = float('-inf')
            
            for a in env.actions:
                q = 0
                for next_state, prob, reward in env.transitions(s, a):
                    q += prob * (reward + gamma * V[next_state])
                
                if q > best_value:
                    best_value = q
                    best_action = a
            
            # 确定性策略
            new_policy[s] = {a: 1 if a == best_action else 0 
                           for a in env.actions}
        
        # 检查策略是否稳定
        if new_policy == policy:
            break
        
        policy = new_policy
    
    return policy, V
```

### 8.3.2 值迭代

```python
def value_iteration(env, gamma=0.99, theta=1e-6):
    V = {s: 0 for s in env.states}
    
    while True:
        delta = 0
        for s in env.states:
            v = V[s]
            
            # 找到最大动作值
            max_q = float('-inf')
            for a in env.actions:
                q = 0
                for next_state, prob, reward in env.transitions(s, a):
                    q += prob * (reward + gamma * V[next_state])
                max_q = max(max_q, q)
            
            V[s] = max_q
            delta = max(delta, abs(v - V[s]))
        
        if delta < theta:
            break
    
    # 提取最优策略
    policy = {}
    for s in env.states:
        best_action = None
        best_value = float('-inf')
        
        for a in env.actions:
            q = 0
            for next_state, prob, reward in env.transitions(s, a):
                q += prob * (reward + gamma * V[next_state])
            
            if q > best_value:
                best_value = q
                best_action = a
        
        policy[s] = {a: 1 if a == best_action else 0 
                    for a in env.actions}
    
    return policy, V
```

## 8.4 Q-Learning

### 8.4.1 算法原理

Q-learning是一种无模型的强化学习算法，通过学习动作值函数来找到最优策略。

### 8.4.2 实现

```python
import numpy as np

class QLearningAgent:
    def __init__(self, n_states, n_actions, learning_rate=0.1, 
                 discount_factor=0.99, epsilon=0.1):
        self.n_states = n_states
        self.n_actions = n_actions
        self.lr = learning_rate
        self.gamma = discount_factor
        self.epsilon = epsilon
        
        # Q表
        self.Q = np.zeros((n_states, n_actions))
    
    def choose_action(self, state):
        # ε-贪心策略
        if np.random.random() < self.epsilon:
            return np.random.randint(self.n_actions)
        else:
            return np.argmax(self.Q[state])
    
    def update(self, state, action, reward, next_state, done):
        # Q-learning更新公式
        if done:
            target = reward
        else:
            target = reward + self.gamma * np.max(self.Q[next_state])
        
        # 更新Q值
        self.Q[state, action] += self.lr * (target - self.Q[state, action])
    
    def train(self, env, n_episodes=1000):
        rewards_history = []
        
        for episode in range(n_episodes):
            state = env.reset()
            total_reward = 0
            done = False
            
            while not done:
                action = self.choose_action(state)
                next_state, reward, done, _ = env.step(action)
                
                self.update(state, action, reward, next_state, done)
                
                state = next_state
                total_reward += reward
            
            rewards_history.append(total_reward)
            
            # 衰减探索率
            if self.epsilon > 0.01:
                self.epsilon *= 0.995
        
        return rewards_history
```

## 8.5 策略梯度

### 8.5.1 REINFORCE算法

```python
class PolicyNetwork:
    def __init__(self, state_size, action_size, hidden_size=128):
        self.W1 = np.random.randn(state_size, hidden_size) * 0.01
        self.b1 = np.zeros(hidden_size)
        self.W2 = np.random.randn(hidden_size, action_size) * 0.01
        self.b2 = np.zeros(action_size)
    
    def forward(self, state):
        h = relu(np.dot(state, self.W1) + self.b1)
        logits = np.dot(h, self.W2) + self.b2
        return softmax(logits)
    
    def get_action(self, state):
        probs = self.forward(state)
        return np.random.choice(len(probs), p=probs)

class REINFORCEAgent:
    def __init__(self, state_size, action_size, learning_rate=0.001):
        self.policy = PolicyNetwork(state_size, action_size)
        self.lr = learning_rate
        self.states = []
        self.actions = []
        self.rewards = []
    
    def choose_action(self, state):
        action = self.policy.get_action(state)
        self.states.append(state)
        self.actions.append(action)
        return action
    
    def store_reward(self, reward):
        self.rewards.append(reward)
    
    def update(self):
        # 计算折扣回报
        returns = []
        G = 0
        for r in reversed(self.rewards):
            G = r + 0.99 * G
            returns.insert(0, G)
        
        returns = np.array(returns)
        returns = (returns - returns.mean()) / (returns.std() + 1e-8)
        
        # 策略梯度更新
        for state, action, G in zip(self.states, self.actions, returns):
            probs = self.policy.forward(state)
            
            # 计算梯度
            dlog = -probs.copy()
            dlog[action] += 1
            
            # 更新权重（简化版本）
            # 实际应该使用自动微分
            pass
        
        # 清空轨迹
        self.states = []
        self.actions = []
        self.rewards = []
```

## 8.6 深度强化学习

### 8.6.1 DQN（Deep Q-Network）

```python
class DQN:
    def __init__(self, state_size, action_size, hidden_size=128):
        self.state_size = state_size
        self.action_size = action_size
        
        # 神经网络
        self.W1 = np.random.randn(state_size, hidden_size) * 0.01
        self.b1 = np.zeros(hidden_size)
        self.W2 = np.random.randn(hidden_size, hidden_size) * 0.01
        self.b2 = np.zeros(hidden_size)
        self.W3 = np.random.randn(hidden_size, action_size) * 0.01
        self.b3 = np.zeros(action_size)
    
    def forward(self, state):
        h1 = relu(np.dot(state, self.W1) + self.b1)
        h2 = relu(np.dot(h1, self.W2) + self.b2)
        return np.dot(h2, self.W3) + self.b3
    
    def predict(self, state):
        return self.forward(state)

class DQNAgent:
    def __init__(self, state_size, action_size):
        self.state_size = state_size
        self.action_size = action_size
        
        self.q_network = DQN(state_size, action_size)
        self.target_network = DQN(state_size, action_size)
        
        self.memory = []
        self.batch_size = 32
        self.gamma = 0.99
        self.epsilon = 1.0
        self.epsilon_min = 0.01
        self.epsilon_decay = 0.995
    
    def choose_action(self, state):
        if np.random.random() < self.epsilon:
            return np.random.randint(self.action_size)
        
        q_values = self.q_network.predict(state)
        return np.argmax(q_values)
    
    def store_experience(self, state, action, reward, next_state, done):
        self.memory.append((state, action, reward, next_state, done))
        if len(self.memory) > 10000:
            self.memory.pop(0)
    
    def replay(self):
        if len(self.memory) < self.batch_size:
            return
        
        # 随机采样
        batch = np.random.choice(len(self.memory), self.batch_size, replace=False)
        
        for idx in batch:
            state, action, reward, next_state, done = self.memory[idx]
            
            if done:
                target = reward
            else:
                target = reward + self.gamma * np.max(
                    self.target_network.predict(next_state)
                )
            
            # 更新Q网络（简化版本）
            q_values = self.q_network.predict(state)
            q_values[action] = target
            
            # 反向传播更新权重...
        
        # 衰减探索率
        if self.epsilon > self.epsilon_min:
            self.epsilon *= self.epsilon_decay
    
    def update_target_network(self):
        # 复制Q网络权重到目标网络
        self.target_network.W1 = self.q_network.W1.copy()
        self.target_network.b1 = self.q_network.b1.copy()
        self.target_network.W2 = self.q_network.W2.copy()
        self.target_network.b2 = self.q_network.b2.copy()
        self.target_network.W3 = self.q_network.W3.copy()
        self.target_network.b3 = self.q_network.b3.copy()
```

## 8.7 强化学习应用

### 8.7.1 游戏AI

```python
class GameAI:
    def __init__(self, game):
        self.game = game
        self.agent = QLearningAgent(
            n_states=game.state_size,
            n_actions=game.action_size
        )
    
    def train(self, n_episodes=10000):
        for episode in range(n_episodes):
            state = self.game.reset()
            done = False
            
            while not done:
                action = self.agent.choose_action(state)
                next_state, reward, done = self.game.step(action)
                self.agent.update(state, action, reward, next_state, done)
                state = next_state
    
    def play(self):
        state = self.game.reset()
        done = False
        
        while not done:
            action = np.argmax(self.agent.Q[state])
            state, _, done = self.game.step(action)
            self.game.render()
```

## 8.8 本章小结

本章介绍了强化学习的基础知识，包括MDP、动态规划、Q-learning、策略梯度和深度强化学习。强化学习在游戏AI、机器人控制、自动驾驶等领域有广泛应用。

---

## 练习题

### 选择题

1. Q-learning属于哪种强化学习方法？
   A. 基于模型
   B. 无模型、基于值
   C. 无模型、基于策略
   D. 以上都不是

   **答案：B**

2. 强化学习中的折扣因子γ的作用是什么？
   A. 控制学习率
   B. 平衡即时和未来奖励
   C. 控制探索程度
   D. 调整网络参数

   **答案：B**

### 编程题

1. 实现Q-learning解决简单的网格世界问题。
2. 实现REINFORCE算法解决CartPole问题。

---

## 思考题

1. 比较基于值的方法（如Q-learning）和基于策略的方法（如REINFORCE）的优缺点。
2. 深度强化学习面临哪些挑战？如何解决？
