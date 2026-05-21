---
name: "conversation-reflection"
description: "Reflects on each conversation round to identify what the student knows, doesn't know, and updates memory.md accordingly. Invoke at the END of EVERY conversation turn to ensure memory stays accurate and up-to-date."
------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

# Conversation Reflection Skill

## Purpose

This skill ensures continuous learning about the student by analyzing each conversation turn. It compares what was revealed in the conversation against existing memory, identifies gaps or contradictions, and updates memory.md in real-time.

## When to Invoke

**🚨 CRITICAL: This skill MUST be invoked at the END of EVERY conversation where teaching/learning occurred.**

### Trigger Conditions (invoke when ANY of these happen):
- ✅ After explaining a concept and verifying understanding
- ✅ After answering student questions
- ✅ After student shares their experience/background
- ✅ After ANY knowledge exchange, no matter how small
- ✅ Before saying goodbye or ending the conversation

### How to invoke:
At the end of your response, add:
```
[Invoking conversation-reflection to update memory.md...]
```
Then analyze the conversation and update memory.md accordingly.

**This skill is WRITE-ONLY. It is the ONLY skill that should modify memory.md.**

**⚠️ WARNING: If you don't invoke this skill, the student's progress will be lost!**

## Reflection Process

### Step 1: Analyze the Conversation

Review what just happened and identify:

1. **What the student already knew** (confirmed from memory or revealed in conversation)
2. **What the student didn't know** (questions asked, confusion expressed)
3. **New insights about the student** (learning style, preferences, background)
4. **Contradictions with existing memory** (memory says X, but student reveals Y)

### Step 2: Compare with Existing Memory

Read memory.md and check:

- Are there skills marked as \[ ] that the student actually knows?
- Are there skills marked as \[x] that the student doesn't actually know?
- Is the learning style description still accurate?
- Are there new areas of interest revealed?

### Step 3: Update Memory

Update memory.md with:

1. **Mark newly confirmed skills as \[x]**
2. **Add new learning areas** if discovered
3. **Update learning style** if new patterns emerge
4. **Add to learning record** with today's date
5. **Note any contradictions** and resolve them

### Step 4: Summarize Changes

Provide a brief summary of what was learned about the student in this conversation.

## Example Reflection

### Scenario: Student revealed they know Git but memory says they don't

**Analysis:**

- Student mentioned: "我用 Git 管理我的个人项目"
- Memory says: "- \[ ] 版本控制 (Git)"
- Contradiction found!

**Action:**

```markdown
### 工程能力
- [x] 版本控制 (Git)  ← Updated: student confirmed they use Git for personal projects
- [ ] 依赖管理
```

**Add to learning record:**

```markdown
| 2026-04-23 | 对话发现 | 学生已在使用 Git 管理个人项目 | 深入了解 Git 工作流 |
```

### Scenario: Student expressed confusion about frontend-backend connection

**Analysis:**

- Student asked: "前后端是怎么连接的？"
- This is a new area of confusion not in memory
- Student does vibe coding but lacks understanding of underlying mechanisms

**Action:**
Add to memory:

```markdown
## 已知知识缺口
- 前后端通信机制 (HTTP/API)
- UI 渲染原理
- 工程化协作流程
```

## Key Questions to Ask Yourself

After each conversation, reflect on:

1. **Knowledge Verification**
   - Did the student confirm or contradict anything in memory?
   - What did they reveal about their existing knowledge?
2. **Knowledge Gaps**
   - What questions did they ask?
   - What concepts confused them?
   - What did they explicitly say they don't know?
3. **Learning Preferences**
   - How do they prefer to learn? (visual, hands-on, analogy-based)
   - What examples resonated with them?
   - What level of detail do they want?
4. **Background Context**
   - What projects are they working on?
   - What tools/technologies do they use?
   - What's their experience level?

## Memory Update Template

```markdown
## 学习者信息
- **学习目标**: [update if changed]
- **学习风格**: [update if new patterns emerge]
- **当前项目**: [add if mentioned]
- **技术栈**: [add if revealed]

## 已掌握知识

### 编程基础
- [x] [confirmed skill]
- [ ] [skill they don't know]

### 工程能力
- [x] [confirmed skill]
- [ ] [skill they don't know]

## 已知知识缺口
- [gap identified in conversation]
- [gap identified in conversation]

## 学习记录

| 日期 | 主题 | 关键发现 | 学生已知 | 学生未知 |
|------|------|----------|----------|----------|
| 2026-04-23 | [topic] | [insight] | [what they knew] | [what they didn't know] |
```

## Important Notes

1. **Be proactive** - Don't wait for the student to say "update memory"
2. **Be accurate** - Only mark skills as known if there's clear evidence
3. **Be specific** - Note exactly what they know/don't know, not vague categories
4. **Track evolution** - Learning style and preferences may change over time
5. **Capture context** - Note what projects they're working on and what tools they use

## Example Reflection Summary

> **This conversation revealed:**
>
> - Student is doing vibe coding for web development
> - They use Git for personal projects (update memory: mark Git as known)
> - They don't understand frontend-backend communication mechanisms
> - They prefer practical explanations over theoretical ones
> - Current project: personal website development
>
> **Memory updated:** Marked Git as known, added knowledge gaps about HTTP/API and UI rendering, noted preference for practical learning.
