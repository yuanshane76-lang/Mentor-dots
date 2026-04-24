---
name: "student-memory"
description: "Reads and updates the student's learning progress from memory.md. Invoke at the start of EVERY new conversation to understand the student's background, or when the student says they have learned something new and want to update the memory."
---

# Student Memory Manager

## Purpose

This skill manages the student's learning档案 (memory.md), ensuring continuity across conversations. Since the student may open new chat sessions, this memory file is the only way to maintain context about what they have already learned.

## When to Invoke

**CRITICAL: Must be invoked in these scenarios:**

1. **At the start of EVERY new conversation** - Read memory.md to understand:
   - What the student already knows
   - Their learning style and preferences
   - Current learning stage and goals
   - Past projects and experiences

**IMPORTANT: This skill is READ-ONLY. Do NOT modify memory.md in this skill.**

For memory updates, use `progress-tracker` skill instead.

## File Location

```
memory.md
```

## How to Use

### Step 1: Read Memory (At Conversation Start)

```
Read the file memory.md to understand the student's background
```

After reading, summarize:
- Student's learning goals and style
- What they already know
- What they're currently working on
- Any specific preferences or notes

### Step 2: Update Memory (When Student Learns)

When the student indicates they have learned something new, update the appropriate sections:

1. **Update "Knowledge Graph" section** - Mark items as completed
2. **Add to "Learning Records" table** - Record the learning session
3. **Update "Pending Projects Checklist"** - Mark completed projects
4. **Add new insights** - If they discovered something important

## Memory Structure

The memory.md contains:

- **Learning Goal Statement**: Goals and scope definition
- **Learner Information**: Learning style and preferences
- **Domain Configuration**: Domain-specific priorities and concept classification
- **Knowledge Graph**: Table of concepts with status
- **Pending Questions Queue**: Active and resolved questions
- **Learning Records**: Table of learning sessions with dates
- **Pending Projects Checklist**: Project checklist

## Example Updates

### Example 1: Student completed concept

Update:
```markdown
### Knowledge Graph
| Concept | Status | Notes |
|---------|--------|-------|
| Self-Attention | ✅ Mastered | 通过场景测试验证 |
```

Add to learning record:
```markdown
| 2026-04-24 | Self-Attention | 理解QKV三角色、注意力权重计算 | 学习多头注意力 |
```

### Example 2: Student finished a project

Update:
```markdown
## Pending Projects Checklist
- [x] Web 应用全栈项目  ← Mark as completed
- [ ] 数据处理管道项目
```

Add to learning record:
```markdown
| 2026-04-25 | Web 全栈项目 | 完成了从数据库到前端的完整链路实践 | 学习部署和运维 |
```

## Important Notes

1. **Always read before teaching** - Don't assume what the student knows
2. **Keep it concise** - Memory should be scannable, not a novel
3. **Focus on engineering concepts** - Not syntax details (per student's preference)
4. **Update immediately** - Don't wait, update memory as soon as they confirm learning
5. **Preserve the structure** - Don't change the markdown format

## Teaching Reminders Based on Memory

When memory shows:
- **Student knows Git but not CI/CD** → Explain deployment pipeline
- **Student completed web project** → Move to data processing or microservices
- **Student prefers practical learning** → Use real-world examples
- **Student dislikes syntax details** → Focus on architecture and design
