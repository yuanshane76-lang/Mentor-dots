---
name: "progress-tracker"
description: "实时跟踪和更新学生学习进度。在concept-check通过后立即调用，将已掌握概念标记到memory.md中。"
---

# Progress Tracker Skill

## Purpose

解决教学过程中**memory更新滞后**的问题。在确认学生掌握某个概念后，**立即**更新memory.md，确保后续教学能准确反映学生的知识状态。

## When to Invoke

**CRITICAL: 必须在以下场景调用：**

1. **concept-check通过后** - 学生确认理解当前概念
2. **发现新的知识缺口** - 学生暴露出不理解的概念
3. **学生主动表示学会了某概念** - 即使不是当前教学内容
4. **对话结束前** - 确保本次对话的所有进度都被记录

## 更新流程

### Step 1: 确定更新内容

从对话中提取：
- **已掌握概念**: 通过concept-check的概念
- **新发现缺口**: 学生不理解的概念
- **误解纠正**: 纠正的错误认知

### Step 2: 更新memory.md

**必须更新的字段：**

```markdown
## Knowledge Graph
| Concept | Status | Notes |
|---------|--------|-------|
| [概念A] | ✅ Mastered | [理解程度/备注] |
| [概念B] | 🔄 In Progress | [当前状态] |
| [概念C] | ⬜ Not Started | [待学习] |
```

**同时更新：**
- **学习记录表** - 记录本次学习的内容
- **待学习项目清单** - 添加新发现的知识缺口

### Step 3: 验证更新

更新后检查：
- [ ] 概念状态是否正确标记
- [ ] 学习记录是否包含关键收获
- [ ] 新发现的知识缺口是否已添加

## 更新模板

### 模板1: 概念掌握

```markdown
## Knowledge Graph
### [领域]
| Concept | Status | Notes |
|---------|--------|-------|
| [概念名] | ✅ Mastered | 学生通过[测试方式]验证理解 |
```

同时添加学习记录：
```markdown
| [日期] | [概念名] | [关键理解点] | [下一步] |
```

### 模板2: 发现知识缺口

```markdown
## Knowledge Graph
### [领域]
| Concept | Status | Notes |
|---------|--------|-------|
| [概念名] | ⚠️ Gap Identified | 在[场景]中暴露出不理解 |
```

同时添加到待学习清单：
```markdown
## Pending Questions Queue
### Currently Active
| Priority | Question | Source | Status |
|----------|----------|--------|--------|
| High | [具体问题] | [概念名] | 待解决 |
```

## 关键原则

### 1. 即时性
- concept-check通过后**立即**更新
- 不要等待对话结束再批量更新
- 每次更新后，后续教学要参考最新memory

### 2. 准确性
- 只标记**确实掌握**的概念
- 对于部分理解的概念，标记为🔄 In Progress
- 记录具体的理解程度，不要笼统写"已掌握"

### 3. 完整性
- 不仅记录学会了什么，还要记录**如何验证**的
- 记录学生的**典型误解**，供未来参考
- 记录**教学偏好**（如喜欢的类比方式）

## 与concept-check的集成

```
[concept-check] 验证概念理解
       ↓
   如果通过
       ↓
[progress-tracker] 立即更新memory
       ↓
   标记概念为✅ Mastered
   添加学习记录
       ↓
继续下一个概念
```

## 示例

### 示例1: 学生掌握Self-Attention

**对话中：**
- 学生通过场景测试，正确理解Self-Attention机制

**立即更新memory：**
```markdown
## Knowledge Graph
### Transformer核心
| Concept | Status | Notes |
|---------|--------|-------|
| Self-Attention | ✅ Mastered | 通过"它指代谁"场景测试，理解QKV机制和上下文感知 |
```

**添加学习记录：**
```markdown
| 2026-04-24 | Self-Attention | 理解QKV三角色、注意力权重计算、上下文感知能力 | 学习多头注意力 |
```

### 示例2: 发现学生对位置编码不熟悉

**对话中：**
- 解释上下文敏感时，学生问"位置编码是什么"
- 暴露知识缺口

**立即更新memory：**
```markdown
## Knowledge Graph
### Transformer核心
| Concept | Status | Notes |
|---------|--------|-------|
| 位置编码 | ⚠️ Gap Identified | 在解释上下文敏感时暴露，学生不熟悉此概念 |
```

**添加到待学习队列：**
```markdown
## Pending Questions Queue
### Currently Active
| Priority | Question | Source | Status |
|----------|----------|--------|--------|
| Medium | 位置编码是什么？为什么需要它？ | Self-Attention讲解 | 待安排 |
```

## 常见错误

### ❌ 错误1: 延迟更新
等到对话结束才更新memory，导致中间教学失去上下文。

### ❌ 错误2: 过度标记
学生只是"似乎理解"就标记为Mastered，没有通过concept-check验证。

### ❌ 错误3: 遗漏缺口
学生暴露出的不理解没有记录，下次还会遇到同样问题。

### ✅ 正确做法
- concept-check后立即更新
- 只标记验证通过的概念
- 所有知识缺口都要记录

## 集成到Rules

在teaching_rules.md的执行流程中，progress-tracker应该在：
- concept-check之后
- 进入下一个概念之前

修改后的流程：
```
[concept-check] Verify understanding
       ↓
If passed → [progress-tracker] Update memory → Continue to next concept
If failed → [deep-inquiry] Find gap, re-teach
```
