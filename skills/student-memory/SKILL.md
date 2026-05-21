---
name: "student-memory"
description: "读取学生的学习档案。在多领域系统中，先读取index.md确定当前领域，再读取对应领域的memory.md。每次对话开始时调用。"
---

# Student Memory Reader (Multi-Domain Version)

## Purpose

在多领域学习系统中，读取当前活跃领域的学习档案。确保教学始终基于正确的领域上下文。

## When to Invoke

**CRITICAL: 必须在以下场景调用：**

1. **每次对话开始时** - 读取当前领域上下文
2. **domain-switcher切换后** - 读取新领域的memory
3. **需要了解学生背景时** - 任何教学开始前

## Multi-Domain Reading Process

### Step 1: 读取中央索引

首先读取 `memories/index.md`，获取：
- 当前活跃领域ID
- 所有可用领域列表
- 各领域优先级和状态

### Step 2: 确定目标领域

```
if 学生明确指定领域:
    使用该领域
else:
    使用index.md中的当前活跃领域
```

### Step 3: 读取领域Memory

读取 `memories/[domain-id]/memory.md`，获取：
- 学习目标
- 知识图谱
- 学习记录
- 待解决问题

### Step 4: 总结上下文

向教学系统提供：
```
📍 当前领域: [领域名称]
🎯 学习目标: [目标简述]
📊 当前进度: [百分比]
📚 已掌握: [关键概念]
🔄 进行中: [当前学习]
⏸️ 待学习: [下一步]
```

## 读取逻辑流程

```
[对话开始]
    ↓
读取 memories/index.md
    ↓
获取 current_active_domain
    ↓
读取 memories/[domain]/memory.md
    ↓
提取关键信息
    ↓
[开始教学]
```

## 信息提取清单

### 从index.md提取
- [ ] 当前活跃领域ID
- [ ] 领域显示名称
- [ ] 领域优先级
- [ ] 领域状态（活跃/暂停/完成）
- [ ] 最后更新时间

### 从domain memory提取
- [ ] 学习目标陈述
- [ ] 学习风格偏好
- [ ] 知识图谱（已掌握/进行中/待学习）
- [ ] 最近学习记录
- [ ] 待解决问题队列
- [ ] 项目清单

## 错误处理

### 场景1: index.md不存在
```
错误: 中央索引文件不存在
行动: 调用 learning-goal-manager 初始化系统
```

### 场景2: 指定领域不存在
```
错误: 领域 [domain-id] 不存在
行动: 
  1. 列出可用领域
  2. 询问是否创建新领域
  3. 或切换到现有领域
```

### 场景3: 领域memory文件不存在
```
错误: memories/[domain]/memory.md 不存在
行动:
  1. 从index.md获取领域信息
  2. 创建基础memory文件
  3. 记录数据不一致问题
```

## 与旧版本的区别

| 旧版本 (Single-Domain) | 新版本 (Multi-Domain) |
|------------------------|----------------------|
| 直接读取 memory.md | 先读index.md，再读对应领域 |
| 单一学习上下文 | 支持多领域动态切换 |
| 固定文件路径 | 动态构建文件路径 |
| 无需领域判断 | 需要确定当前活跃领域 |

## Integration with Other Skills

```
[对话开始]
    ↓
[student-memory] 读取当前领域上下文
    ↓
[learning-guardian] 确认学习目标
    ↓
[deep-inquiry] 分析知识依赖
    ↓
[教学流程]
    ↓
[progress-tracker] 更新当前领域memory
```

## 示例输出

### 成功读取

```
✅ 已读取学习档案

📍 当前领域: Transformer与大模型
   ID: transformer-llm | 优先级: P0

🎯 学习目标: 理解Transformer架构，掌握2023-2026年主流大模型演进

📊 整体进度: 65%
   ✅ 已掌握: 12个概念
   🔄 进行中: 3个概念
   ⬜ 待学习: 8个概念

📚 关键已掌握概念:
   - Self-Attention机制
   - 多头注意力
   - 编码器-解码器结构
   - GPT系列演进
   - MoE架构

🔄 当前学习: 多模态融合

📖 建议下一步: 视觉编码器（CLIP/ViT）

📝 上次学习: 2026-04-27 (GPT系列演进)
```

### 多领域提示

```
⚠️ 你有多个进行中的领域:

🟢 Transformer与大模型 (当前活跃) - 65%
⏸️ Web开发 - 10%

要继续当前领域，还是切换？
```

## Important Notes

- **总是先读index** - 确定当前领域上下文
- **验证文件存在** - 处理缺失文件的情况
- **提供清晰摘要** - 帮助教学系统快速理解状态
- **检测数据不一致** - index和domain memory不匹配时报警
- **支持领域切换** - 学生可以临时切换到其他领域
