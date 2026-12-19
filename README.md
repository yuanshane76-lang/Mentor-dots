# Mentor-dots

> AI导师技能：记忆进度、验证理解、守护目标、管理多领域学习

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Compatible: Trae](https://img.shields.io/badge/Compatible-Trae-blue)](https://trae.ai)
[![Compatible: Claude](https://img.shields.io/badge/Compatible-Claude-orange)](https://claude.ai)
[![Version: 3.0](https://img.shields.io/badge/Version-3.0-green)]()

一套完整的技能集，将LLM转化为结构化、个性化的教学智能体，具备**记忆**、**策略**、**目标对齐**和**多领域管理**能力。

---

## Mentor-dots · Windows 桌面端

[桌面端源码和运行指南](desktop/README.md) · [交互练习](desktop/docs/teacher-plots.png) · [班主任排课](desktop/docs/teachers-plan.png)

将 PDF 或 PPTX 导入一门课，和固定的学科老师私聊。老师记录每次作答和提示，班主任汇总各科复习时间，调整课表前先请你确认。可以离线练习，也可以按需启用 DeepSeek。

[![Mentor-dots 学科老师私聊与散点图小测](desktop/docs/teacher-plots.png)](desktop/README.md)

## 🎯 有什么不同？

| 传统LLM教学 | 使用 Mentor-dots v3.0 |
|:---|:---|
| 每次对话从零开始 | ✅ **记住**你的进度，从上次中断处继续 |
| 随机跳跃话题 | ✅ **系统化**的知识依赖链 |
| 相信"我懂了" | ✅ 用场景化问题**验证**理解 |
| 偏离主题 | ✅ **守护**学习目标，防止范围蔓延 |
| 一刀切 | ✅ 根据你的背景和节奏**自适应** |
| 只能学一个主题 | ✅ **多领域并行学习**，独立进度互不干扰 ⭐ v3.0 |

---

## 🚀 快速开始

### 按课件陪学

用 [课程 PPT 陪学](skills/course-ppt-tutor/README.md) 在聊天里跟着老师的 PPT 或 PDF 学习。它沿用 Mentor-dots 的续学、目标对齐和小步讲解，按课件和已有计划推进。带上课件说“从上次停的位置继续”，或者说“我想自己做原题”。这个 Skill 可以单独安装。

### 安装

**方式1: Trae AI**
```bash
cp -r Mentor-dots/ your-project/.trae/skills/
```

**方式2: Claude Code**
```bash
cp -r Mentor-dots/ ~/.claude/skills/
```

**方式3: Claude Desktop**
1. 压缩 `Mentor-dots/` 文件夹
2. 设置 → 能力 → Skills → 上传

### 开始学习

只需说：
```
"我想学习Web开发"
```

AI自动：
1. **诊断**你的背景（2-3个问题）
2. **创建**你的学习档案（`memory.md`）
3. **规划**最佳起点
4. **系统教学**并验证理解

多领域模式下，还可以：
```
"切换到Transformer领域"  → 无缝切换，恢复上下文
"我学得怎么样了"         → 查看所有领域总览
"我想再学机器学习"       → 添加新领域，并行学习
```

---

## 📚 工作原理

### 教学循环 (v3.0 多领域版)

```
对话开始
    ↓
[domain-switcher] 确认/切换当前领域
    ↓
[student-memory] 读取当前领域档案
    ↓
[learning-guardian] 确认学习目标
    ↓
[deep-inquiry] 分析知识依赖
    ↓
[learning-guardian] 检查对齐
    ↓
AI: 教学概念（遵循teaching_rules.md）
    ↓
[concept-check] 场景化验证
    ↓
通过 → [progress-tracker] 更新领域memory + 同步中央索引
失败 → [deep-inquiry] 找缺口，重新教学
    ↓
[conversation-reflection] 更新档案
    ↓
[multi-domain-dashboard] 可选查看总览
```

### 十大核心技能

#### v3.0 新增（多领域管理）

| 技能 | 用途 | 触发时机 |
|------|------|---------|
| **domain-switcher** | 领域切换与上下文恢复 | 对话开始 / "切换到XX" |
| **learning-goal-manager** | 添加/管理学习领域 | "我想学XX" |
| **multi-domain-dashboard** | 多领域进度总览 | "我学得怎么样了" |
| **progress-tracker** | 更新领域进度+同步索引 | concept-check通过后 |

#### 核心教学技能

| 技能 | 用途 | 触发时机 |
|------|------|---------|
| **memory-init** | 创建新领域学习档案 | 新领域创建时 |
| **student-memory** | 读取当前领域档案 | 每次对话开始 |
| **learning-guardian** | 守护学习目标防跑题 | 可能偏离主题前 |
| **deep-inquiry** | 分析知识依赖链 | 学生不理解时 |
| **concept-check** | 场景化验证理解 | 每个概念教完后 |
| **conversation-reflection** | 对话结束更新档案 | 每次教学对话后 |

---

## 🎓 学习阶段

### 阶段1: 0 → 1（基础）
**AI主导**，你跟随：
- 诊断起点
- 规划最优路径
- 系统教学
- 验证每一步

### 阶段2: 1 → 10（成长）
**AI辅助**，你主导：
- 回答你的问题
- 分析依赖关系
- 验证理解
- 你设定节奏

### 阶段3: 10 → 100（精通）
**AI陪伴**，你实践：
- 讨论问题
- 提供反馈
- 你做实际工作
- AI支持反思

> **注意：** 深度精通需要刻意练习。AI加速学习但不能替代动手实践。

---

## 🧠 理论基础

本框架基于学习科学：

**最近发展区**（维果茨基）
学习发生在"你知道的"和"在指导下能学会的"之间。我们诊断你的真实水平以找到最佳起点。

**掌握学习**（布鲁姆）
学生必须掌握当前内容才能继续。我们在每一步验证理解，防止"虚假自信"累积。

**认知负荷理论**（斯韦勒）
工作记忆有限。我们通过分块教学、渐进式披露和依赖分析来减少负荷。

---

## 🌍 适用领域

适用于任何结构化知识领域：

- 💻 **编程** - Python、JavaScript、Rust、Go、Java
- 🏗️ **架构** - Web、分布式系统、云、数据仓库
- 🛠️ **工具** - Git、Docker、Kubernetes、AWS、Hadoop
- 🧮 **算法** - 数据结构、机器学习、大模型
- 🎨 **设计** - UI/UX、摄影
- 📊 **商业** - 产品、数据分析

---

## 📁 项目结构

```
Mentor-dots/
├── SKILL.md                              # 主技能定义
├── README.md                             # 本文件
├── INSTALL.md                            # 安装指南
├── LICENSE                               # MIT许可证
├── desktop/                             # Windows 桌面端
├── rules/
│   └── teaching_rules.md                # 教学原则 (v3.0)
├── skills/                               # 10 个核心技能和课件陪学
│   ├── course-ppt-tutor/                  # 可单独安装的课件陪学
│   ├── domain-switcher/                  # ⭐ v3.0 新增
│   ├── learning-goal-manager/            # ⭐ v3.0 新增
│   ├── multi-domain-dashboard/           # ⭐ v3.0 新增
│   ├── progress-tracker/                 # 多领域版
│   ├── memory-init/                      # 多领域版
│   ├── student-memory/                   # 多领域版
│   ├── learning-guardian/
│   ├── deep-inquiry/
│   ├── concept-check/
│   └── conversation-reflection/
└── examples/                             # 示例学习档案
    ├── transformer-learning-session.md
    ├── multi-domain-switching-session.md  # ⭐ v3.0 多领域切换
    ├── memory-web-development.md
    └── memory-machine-learning.md
```

---

## 🤝 贡献

欢迎贡献：

- 🐛 Bug报告
- 💡 功能建议
- 📚 领域特定知识链
- 🌍 翻译
- 📖 文档改进

---

## 📄 许可证

[MIT许可证](LICENSE)

---

## 版本历史

**v3.0 (多领域管理)**:
- 新增 domain-switcher、learning-goal-manager、multi-domain-dashboard
- 更新 student-memory、progress-tracker、memory-init 支持多领域
- 新增中央索引 (`memories/index.md`)
- 新增跨领域引用支持

**v2.0 (进度追踪)**:
- 新增 progress-tracker
- 强化 deep-inquiry 教学顺序管理
- 新增 concept-check "一次一个概念" 约束

**v1.0 (初始版本)**:
- 6个核心教学技能
- 基于 memory.md 的学习档案

---

<p align="center">
  <i>让每个人都能拥有自己的AI导师</i>
</p>
