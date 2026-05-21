---
name: "learning-goal-manager"
description: "管理学习目标和领域。用于添加新学习领域、修改学习目标、调整优先级、归档已完成领域。当学生想学习新内容或管理现有目标时调用。"
---

# Learning Goal Manager

## Purpose

管理多领域学习系统中的学习目标和领域配置。这是学生想要**开始学习新领域**或**管理现有学习目标**时的入口。

## When to Invoke

**在以下场景必须调用：**

1. **添加新学习领域** - 学生说"我想学XX"、"我想开始学YY"
2. **修改学习目标** - 学生想调整某个领域的学习范围
3. **调整优先级** - 学生想改变学习顺序
4. **归档已完成领域** - 学生完成某个领域的学习
5. **查看所有目标** - 学生问"我有哪些学习目标"

## Workflow

### Step 1: 读取索引文件

首先读取 `memories/index.md` 了解当前所有学习领域。

### Step 2: 确定操作类型

根据学生意图确定操作：

| 学生表达 | 操作类型 |
|---------|---------|
| "我想学XX" / "开始学YY" | 添加新领域 |
| "我不想学XX了" | 暂停/归档领域 |
| "调整XX的优先级" | 修改优先级 |
| "我有哪些学习目标" | 列出所有目标 |
| "修改XX的目标" | 更新领域配置 |

### Step 3: 执行操作

#### 操作A: 添加新领域

**收集信息：**
1. **领域名称** - 给领域起个ID（如 `web-development`）
2. **学习目标** - 具体、可衡量的目标
3. **当前水平** - 初学者/有基础/进阶
4. **优先级** - P0(最高) / P1 / P2

**创建领域目录和文件：**
```
memories/
└── [domain-id]/
    └── memory.md
```

**更新索引文件：**
在 `memories/index.md` 中添加新领域条目

**初始化Memory文件：**
使用标准模板创建memory.md（参考memory-init skill）

#### 操作B: 列出所有目标

从 `memories/index.md` 提取信息，格式化为：

```
📊 你的学习领域总览

🟢 活跃领域 (1)
  1. Transformer与大模型 [P0] - 65%
     目标: 理解Transformer架构，掌握大模型演进

⏸️ 待开始领域 (0)
  暂无

✅ 已完成领域 (0)
  暂无
```

#### 操作C: 修改优先级

1. 在 `memories/index.md` 中更新优先级字段
2. 重新排序领域列表

#### 操作D: 归档领域

1. 在 `memories/index.md` 中将状态改为 `已完成`
2. 移动到 `已完成领域` 部分
3. 记录完成时间和总结

## 领域ID命名规范

使用小写字母和连字符：
- ✅ `web-development`
- ✅ `machine-learning`
- ✅ `transformer-llm`
- ❌ `Web Development`
- ❌ `machine_learning`

## 新领域Memory模板

```markdown
# Learning Profile - [领域名称]

> 领域ID: `[domain-id]`
> 创建时间: [日期]

---

## Learning Goal Statement

**Primary Goal**: [学生描述的目标]

**Scope Definition**:
- ✅ In Scope: 
  - [具体内容]
- ❌ Out of Scope: 
  - [排除内容]

**Success Criteria**: 
- [衡量标准]

**Goal Evolution Log**:
| Date | Change | Reason |
|------|--------|--------|
| [日期] | Initial goal set | Starting learning journey |

---

## Learner Information
- **Learning Style**: [学生偏好]
- **Current Status**: [当前水平]
- **Key Gaps**: [待发现]
- **Teaching Preferences**: [待发现]

---

## Domain Configuration

**Current Domain**: [领域名称]

### Domain-Specific Priorities
- [待填充]

### Concept Depth Classification
| Level | Description | Examples |
|-------|-------------|----------|
| **Must Understand** | 核心概念 | [待定义] |
| **Need to Know** | 重要细节 | [待定义] |
| **Awareness Only** | 知道存在 | [待定义] |

### Knowledge Dependency Chains
```
[待构建]
```

---

## Knowledge Graph

### [主要分类]
| Concept | Status | Notes |
|---------|--------|-------|
| [概念1] | ⬜ Not Started | |

---

## Pending Questions Queue

### Currently Active
| Priority | Question | Source | Status |
|----------|----------|--------|--------|

---

## Learning Records

| Date | Topic | Key Takeaways | Next Steps |
|------|-------|---------------|------------|

---

## Pending Projects Checklist

- [ ] [项目1]

---

*Learning profile created on [日期]*
*Last updated: [日期]*
```

## 示例对话

### 示例1: 添加新领域

**学生**: "我想学习Web开发"

**操作**:
1. 询问具体目标："你想达到什么水平？全栈还是专注前端/后端？"
2. 询问当前水平："你有编程基础吗？"
3. 创建领域ID: `web-development`
4. 创建目录和memory文件
5. 更新index.md
6. 返回确认："✅ 已添加Web开发学习领域！当前活跃领域仍是Transformer，需要切换到Web开发吗？"

### 示例2: 列出所有目标

**学生**: "我有哪些学习目标？"

**操作**:
1. 读取index.md
2. 格式化输出所有领域
3. 提示："你想切换到哪个领域学习？"

## 集成到其他Skills

添加领域后，应该：
1. 询问是否立即切换到新领域
2. 如果切换 → 调用 `domain-switcher`
3. 如果不切换 → 继续当前领域

## Important Notes

- **不要自动切换领域** - 添加新领域后询问学生
- **保持索引同步** - 任何修改都要更新index.md
- **支持多活跃领域** - 理论上可以有多个P0领域
- **记录创建时间** - 用于追踪学习时长
