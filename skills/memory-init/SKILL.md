---
name: "memory-init"
description: "初始化新的学习领域。在多领域系统中，用于创建新的学习领域目录和memory文件。当学生想学习全新领域且该领域不存在时调用。"
---

# Memory Initialization Skill (Multi-Domain Version)

## Purpose

在多领域学习系统中，为新学习领域创建初始配置。这是添加新领域的**执行层**——`learning-goal-manager` 负责收集信息、与学生交互、更新索引；本 skill 负责具体的目录和文件创建。

**调用关系：**
```
[Student] → [learning-goal-manager] → [memory-init] → 创建目录和文件
```

本 skill 持有**所有领域 memory 文件的标准模板**（包括通用模板和领域特定模板），是模板的唯一权威来源。

## When to Invoke

**由 `learning-goal-manager` 在以下场景调用：**

1. **创建全新领域** - 学生想学习系统中不存在的新领域
2. **重置某个领域** - 学生想清空某个领域的进度重新开始

## 多领域系统架构

```
memories/
├── index.md                    # 中央索引（由learning-goal-manager维护）
├── [domain-1]/
│   └── memory.md              # 领域1的学习档案
├── [domain-2]/
│   └── memory.md              # 领域2的学习档案
└── ...
```

## Initialization Process

### Step 1: 接收参数

从 `learning-goal-manager` 接收：
- `domain_id`: 领域ID（如 `web-development`）
- `domain_name`: 领域显示名称（如 "Web开发"）
- `goal`: 学习目标
- `level`: 当前水平
- `priority`: 优先级 (P0/P1/P2)

### Step 2: 创建目录结构

```powershell
mkdir memories\[domain_id]
```

### Step 3: 生成Memory文件

创建 `memories/[domain_id]/memory.md`，使用模板：

```markdown
# Learning Profile - [领域名称]

> 领域ID: `[domain-id]`
> 创建时间: [日期]
> 优先级: [P0/P1/P2]

---

## Learning Goal Statement

**Primary Goal**: [学生描述的目标]

**Scope Definition**:
- ✅ In Scope: 
  - [待与学生确认]
- ❌ Out of Scope: 
  - [待与学生确认]

**Success Criteria**: 
- [待定义]

**Goal Evolution Log**:
| Date | Change | Reason |
|------|--------|--------|
| [日期] | Initial goal set | Starting learning journey |

---

## Learner Information
- **Learning Style**: [待发现]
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

### Common Misconceptions in This Domain
[待填充]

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

### Resolved
| Date | Question | Key Conclusion |
|------|----------|----------------|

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

### Step 4: 返回确认

向 `learning-goal-manager` 返回：
- 创建成功状态
- 文件路径
- 建议的下一步（填充领域特定内容）

## 领域特定模板（预置）

### Web Development 模板

```markdown
### Domain-Specific Priorities
- Frontend-backend communication
- Database interactions
- Deployment basics

### Concept Depth Classification
| Level | Examples |
|-------|----------|
| **Must Understand** | HTTP, REST APIs, DOM, async/await |
| **Need to Know** | SQL joins, CSS Grid, Git branching |
| **Awareness Only** | Webpack internals, CDN, microservices |

### Knowledge Graph

#### Frontend
| Concept | Status | Notes |
|---------|--------|-------|
| HTML | ⬜ Not Started | |
| CSS | ⬜ Not Started | |
| JavaScript | ⬜ Not Started | |
| React/Vue | ⬜ Not Started | |

#### Backend
| Concept | Status | Notes |
|---------|--------|-------|
| Node.js | ⬜ Not Started | |
| Express | ⬜ Not Started | |
| Databases | ⬜ Not Started | |
| REST API Design | ⬜ Not Started | |
```

### Machine Learning 模板

```markdown
### Domain-Specific Priorities
- Model training workflow
- Feature engineering
- Model evaluation
- Understanding overfitting

### Concept Depth Classification
| Level | Examples |
|-------|----------|
| **Must Understand** | Train/test split, cross-validation, bias-variance |
| **Need to Know** | Linear regression, decision trees, random forests |
| **Awareness Only** | SVM kernels, neural network architectures |

### Knowledge Graph

#### ML Fundamentals
| Concept | Status | Notes |
|---------|--------|-------|
| Supervised vs Unsupervised | ⬜ Not Started | |
| Classification vs Regression | ⬜ Not Started | |
| Train/Test Split | ⬜ Not Started | |
| Cross-Validation | ⬜ Not Started | |
| Bias-Variance Tradeoff | ⬜ Not Started | |

#### Algorithms
| Concept | Status | Notes |
|---------|--------|-------|
| Linear Regression | ⬜ Not Started | |
| Logistic Regression | ⬜ Not Started | |
| Decision Trees | ⬜ Not Started | |
| Random Forests | ⬜ Not Started | |
```

## 与旧版本的区别

| 旧版本 (Single-Domain) | 新版本 (Multi-Domain) |
|------------------------|----------------------|
| 创建根目录的memory.md | 创建memories/[domain]/memory.md |
| 管理单一学习目标 | 支持多领域并行学习 |
| 直接与学生交互 | 由learning-goal-manager调用 |
| 独立决策 | 接收参数，执行创建 |

## Integration

`memory-init` 是被调方，不直接与学生交互：

```
[Student] "我想学Web开发"
    ↓
[learning-goal-manager]  
    ├── 收集信息（目标、水平、优先级）
    ├── 调用 [memory-init] 创建目录和初始文件
    └── 更新 index.md，询问是否切换
    ↓
[domain-switcher] 如需要，切换到新领域
```

**关键原则：** `memory-init` 只接收参数执行创建，不直接与学生对话。所有用户交互由 `learning-goal-manager` 完成。

## Important Notes

- **不直接与学生对话** - 只接收参数执行创建
- **保持模板更新** - 添加新领域模板时同步更新
- **验证参数** - 确保domain_id符合命名规范
- **错误处理** - 目录已存在时给出提示
