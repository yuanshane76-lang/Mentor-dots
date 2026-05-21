---
name: "progress-tracker"
description: "在多领域系统中更新学习进度。根据当前活跃领域，更新对应领域的memory.md和中央索引。在concept-check通过后立即调用。"
---

# Progress Tracker (Multi-Domain Version)

## Purpose

在多领域学习系统中，将学习进度更新到正确的领域档案，并同步中央索引。

## When to Invoke

**CRITICAL: 必须在以下场景调用：**

1. **concept-check通过后** - 更新当前领域的知识图谱
2. **发现新的知识缺口** - 添加到当前领域待学习队列
3. **学生主动表示学会** - 标记为已掌握
4. **对话结束前** - 确保进度被记录
5. **领域状态变化** - 如完成一个里程碑

## Multi-Domain Update Process

### Step 1: 确定当前领域

读取 `memories/index.md` 获取 `current_active_domain`

### Step 2: 更新领域Memory

更新 `memories/[domain]/memory.md`：
- 知识图谱状态
- 学习记录
- 待解决问题

### Step 3: 同步中央索引

如有需要，更新 `memories/index.md`：
- 领域进度百分比
- 最后更新时间
- 里程碑完成状态

### Step 4: 验证一致性

确保index和domain memory中的信息一致

## 更新类型

### 类型A: 概念掌握

**触发**: concept-check通过

**更新内容**:
```markdown
## Knowledge Graph
### [分类]
| Concept | Status | Notes |
|---------|--------|-------|
| [概念名] | ✅ Mastered | 通过[测试方式]验证 |
```

**同时添加**:
```markdown
## Learning Records
| [日期] | [概念名] | [关键理解点] | [下一步] |
```

### 类型B: 发现知识缺口

**触发**: 学生暴露不理解

**更新内容**:
```markdown
## Knowledge Graph
| Concept | Status | Notes |
|---------|--------|-------|
| [概念名] | ⚠️ Gap Identified | 在[场景]中暴露 |
```

**同时添加**:
```markdown
## Pending Questions Queue
### Currently Active
| Priority | Question | Source | Status |
|----------|----------|--------|--------|
| High | [具体问题] | [概念名] | 待解决 |
```

### 类型C: 里程碑完成

**触发**: 完成重要阶段

**更新index.md**:
```markdown
## 领域详情

### [domain-id]
- **关键里程碑**:
  - [x] 已完成里程碑
  - [ ] 下一个里程碑
```

### 类型D: 领域进度更新

**触发**: 定期或重大进展

**更新index.md**:
```markdown
| 领域ID | 领域名称 | 状态 | 优先级 | 进度 | 最后更新 |
|--------|----------|------|--------|------|----------|
| [id] | [名称] | 🟢 活跃 | P0 | [新%] | [日期] |
```

## 更新检查清单

### 必须更新
- [ ] 知识图谱中的概念状态
- [ ] 学习记录表
- [ ] 最后更新时间

### 视情况更新
- [ ] 中央索引中的进度百分比
- [ ] 里程碑完成状态
- [ ] 待学习项目清单
- [ ] 待解决问题队列

### 验证项
- [ ] index.md和domain memory一致
- [ ] 日期格式统一
- [ ] 状态标记正确

## 与旧版本的区别

| 旧版本 (Single-Domain) | 新版本 (Multi-Domain) |
|------------------------|----------------------|
| 更新单一memory.md | 更新对应领域的memory.md |
| 无需考虑领域上下文 | 需要读取index确定当前领域 |
| 独立文件操作 | 需要同步中央索引 |
| 简单路径 | 动态构建文件路径 |

## Integration Flow

```
[concept-check通过]
    ↓
[progress-tracker] 确定当前领域
    ↓
更新 memories/[domain]/memory.md
    ↓
同步更新 memories/index.md
    ↓
[继续教学]
```

## 示例更新

### 场景: 学生掌握Self-Attention

**当前领域**: transformer-llm

**更新1 - 领域Memory**:
```markdown
## Knowledge Graph
### Transformer核心
| Concept | Status | Notes |
|---------|--------|-------|
| Self-Attention | ✅ Mastered | 通过指代消解场景测试，理解QKV三角色 |

## Learning Records
| 2026-04-24 | Self-Attention | 理解QKV三角色、注意力权重计算 | 学习位置编码 |
```

**更新2 - 中央索引**:
```markdown
| 领域ID | 领域名称 | 状态 | 优先级 | 进度 | 最后更新 |
|--------|----------|------|--------|------|----------|
| transformer-llm | Transformer与大模型 | 🟢 活跃 | P0 | 45% | 2026-04-24 |
```

## Important Notes

- **确定领域后再更新** - 避免更新到错误的领域
- **保持索引同步** - index.md是总览，必须及时更新
- **记录验证方式** - 说明通过什么测试确认掌握
- **更新后验证** - 检查文件是否正确更新
- **支持批量更新** - 对话结束时可批量更新多个概念
