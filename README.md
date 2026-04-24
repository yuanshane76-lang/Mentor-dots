# MentorSkill

> AI导师技能：记忆进度、验证理解、守护目标

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Compatible: Trae](https://img.shields.io/badge/Compatible-Trae-blue)](https://trae.ai)
[![Compatible: Claude](https://img.shields.io/badge/Compatible-Claude-orange)](https://claude.ai)

一套完整的技能集，将LLM转化为结构化、个性化的教学智能体，具备**记忆**、**策略**和**目标对齐**能力。

---

## 🎯 有什么不同？

| 传统LLM教学 | 使用MentorSkill |
|:---|:---|
| 每次对话从零开始 | ✅ **记住**你的进度，从上次中断处继续 |
| 随机跳跃话题 | ✅ **系统化**的知识依赖链 |
| 相信"我懂了" | ✅ 用场景化问题**验证**理解 |
| 偏离主题 | ✅ **守护**学习目标，防止范围蔓延 |
| 一刀切 | ✅ 根据你的背景和节奏**自适应** |

---

## 🚀 快速开始

### 安装

**方式1: Trae AI**
```bash
cp -r ai-teaching-skills/ your-project/.trae/skills/
```

**方式2: Claude Code**
```bash
cp -r ai-teaching-skills/ ~/.claude/skills/
```

**方式3: Claude Desktop**
1. 压缩 `ai-teaching-skills/` 文件夹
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

---

## 📚 工作原理

### 教学循环

```
你: "我想学习X"
    ↓
AI: [memory-init] "你当前是什么水平？"
    ↓
AI: [student-memory] 读取你的档案
    ↓
AI: [learning-guardian] 确认学习目标
    ↓
AI: [deep-inquiry] 分析你需要知道什么
    ↓
AI: 教学概念（遵循teaching_rules.md）
    ↓
AI: [concept-check] "如果API返回404，为什么？"
    ↓
你: 回答场景问题
    ↓
AI: [conversation-reflection] 更新你的档案
    ↓
重复直到达成目标
```

### 六大核心技能

| 技能 | 用途 | 何时使用 |
|------|------|---------|
| **memory-init** | 创建学习档案 | 首次使用 |
| **student-memory** | 读取现有档案 | 每次对话开始 |
| **learning-guardian** | 守护学习目标 | 在可能偏离主题前 |
| **deep-inquiry** | 分析知识缺口 | 卡在某个概念时 |
| **concept-check** | 验证理解 | 每个概念后 |
| **conversation-reflection** | 更新档案 | 对话结束时 |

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

## 💡 完整示例

查看 [Transformer架构学习对话](examples/transformer-learning-session.md) 了解完整的教学流程：

- 目标确认与背景评估
- RNN局限性讲解（传话游戏类比）
- Self-Attention核心概念（QKV机制）
- 场景化概念验证（"它指代谁"）
- 位置编码教学
- 实时进度跟踪

**示例亮点：**
- ✅ 类比教学（传话游戏→RNN，图书馆→QKV）
- ✅ 场景化验证（指代消解测试）
- ✅ 深度追问（澄清QK关系）
- ✅ 错误转化（将错误回答变为教学机会）

---

## 🌍 适用领域

适用于任何结构化知识领域：

- 💻 **编程** - Python、JavaScript、Rust、Go
- 🏗️ **架构** - Web、分布式系统、云
- 🛠️ **工具** - Git、Docker、Kubernetes、AWS
- 🧮 **算法** - 数据结构、机器学习
- 🎨 **设计** - UI/UX、摄影
- 📊 **商业** - 产品、数据分析

---

## 📁 项目结构

```
ai-teaching-skills/
├── SKILL.md                    # 主技能定义
├── README.md                   # 本文件
├── LICENSE                     # MIT许可证
├── rules/
│   └── teaching_rules.md      # 教学原则
├── skills/                     # 独立技能
│   ├── memory-init/
│   ├── student-memory/
│   ├── learning-guardian/
│   ├── deep-inquiry/
│   ├── concept-check/
│   ├── progress-tracker/
│   └── conversation-reflection/
└── examples/                   # 示例学习档案
    └── transformer-learning-session.md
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

<p align="center">
  <i>让每个人都能拥有自己的AI导师</i>
</p>
