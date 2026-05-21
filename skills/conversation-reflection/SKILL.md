---
name: "conversation-reflection"
description: "Reflects on each teaching session to identify learning patterns, preference shifts, and high-level progress. Invoke at the END of each conversation to generate session summaries and detect changes in learning style. For incremental concept-level memory updates during teaching, use progress-tracker instead."
------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

# Conversation Reflection Skill

## Purpose

This skill handles **session-level reflection** — analyzing the conversation as a whole to detect learning patterns, preference changes, and long-term progress trends.

**What it does (vs. progress-tracker):**

| Responsibility | progress-tracker | conversation-reflection |
|:---|:---|:---|
| Mark concept as ✅ Mastered | ✅ Incremental (after each concept-check) | ❌ |
| Add learning record row | ✅ Per concept | ❌ |
| Update index.md progress % | ✅ | ❌ |
| Detect learning style shifts | ❌ | ✅ Session-level analysis |
| Resolve memory contradictions | ❌ | ✅ Compare old vs new |
| Generate session summary | ❌ | ✅ End-of-session synthesis |
| Update teaching preferences | ❌ | ✅ Pattern detection over time |
| Identify cross-domain patterns | ❌ | ✅ Multi-domain insight |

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

**Note:** During teaching, `progress-tracker` handles incremental concept-level memory updates (marking concepts as ✅ Mastered, adding learning records) immediately after each concept-check passes. This skill (`conversation-reflection`) handles session-level synthesis at the end of each conversation — detecting learning patterns, resolving contradictions, and updating preferences. Both write to memory; neither duplicates the other's responsibility.

## Reflection Process

### Step 1: Confirm Current Domain

Read `memories/index.md` to identify the active domain. All subsequent reflection is scoped to this domain.

### Step 2: Analyze the Conversation

Review what just happened and identify:

1. **What the student already knew** (confirmed from memory or revealed in conversation)
2. **What the student didn't know** (questions asked, confusion expressed)
3. **New insights about the student** (learning style, preferences, background)
4. **Contradictions with existing memory** (memory says X, but student reveals Y)

### Step 3: Compare with Existing Memory

Read `memories/[current-domain]/memory.md` and check:

- Are there skills marked as \[ ] that the student actually knows?
- Are there skills marked as \[x] that the student doesn't actually know?
- Is the learning style description still accurate?
- Are there new areas of interest revealed?

### Step 4: Session-Level Updates

Update `memories/[current-domain]/memory.md` with session-level insights only (incremental concept updates are handled by `progress-tracker` during teaching):

1. **Update learning style** if new patterns emerge
2. **Resolve contradictions** between old assumptions and new observations
3. **Add session summary** to learning record (not per-concept — that's progress-tracker's job)
4. **Note preference changes** (e.g., student now prefers more visual explanations)
5. **Identify cross-domain connections** if referenced

### Step 5: Summarize Changes

Provide a brief summary of what was learned about the student in this conversation.

## Example Reflection

### Scenario: Student revealed they know Git but domain memory says they don't

**Current domain:** `web-development`

**Analysis:**

- Student mentioned: "我用 Git 管理我的个人项目"
- Domain memory says: "- \[ ] 版本控制 (Git)"
- Contradiction found!

**Action (session-level):**

Update `memories/web-development/memory.md` — correct the assumption about the student's background, and note the contradiction resolution:

```markdown
### 工程能力
- [x] 版本控制 (Git)  ← Resolved contradiction: student confirmed they use Git for personal projects (2026-04-23 session)
- [ ] 依赖管理
```

Note: per-concept knowledge graph updates (e.g., marking a specific concept as ✅ Mastered) are handled by `progress-tracker`, not this skill.

### Scenario: Student expressed confusion about frontend-backend connection

**Current domain:** `web-development`

**Analysis:**

- Student asked: "前后端是怎么连接的？"
- This is a new area of confusion not in memory
- Student does vibe coding but lacks understanding of underlying mechanisms

**Action (session-level):**
Update `memories/web-development/memory.md` with new knowledge gap discovery:

```markdown
## 已知知识缺口
- 前后端通信机制 (HTTP/API)
- UI 渲染原理
- 工程化协作流程
```

Note: incremental marking of specific concepts as ⚠️ Gap Identified is handled by `progress-tracker`.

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

## Session Summary Template

This skill writes a **session summary** (not per-concept records — those are `progress-tracker`'s job):

```markdown
## Session Summary — [日期]

**Domain**: [当前领域]
**Duration**: [估计时长]

### Patterns Detected
- [learning style shift or confirmation]
- [preference changes]

### Contradictions Resolved
- [old assumption] → [new observation] → [resolution]

### Cross-Domain Connections
- [if applicable]

### Teaching Strategy Adjustments
- [based on this session's observations]

### Open Questions Carried Forward
- [questions not yet answered]
```

## Important Notes

1. **Session-level only** — This skill summarizes patterns and resolves contradictions. Incremental concept updates (✅ Mastered, learning record rows, index.md progress %) are `progress-tracker`'s responsibility.
2. **Be accurate** — Only note patterns when there's clear evidence from the conversation
3. **Be specific** — Reference which domain the insight applies to
4. **Track evolution** — Learning style and preferences may change over time; this is where you detect those shifts
5. **Capture cross-domain insights** — If the student compared concepts across domains, note it here

## Example Session Summary

> **Session: 2026-04-23 | Domain: web-development**
>
> **Patterns detected:**
> - Student prefers practical, analogy-based explanations over theory
> - Student does vibe coding — learns by building, then fills theory gaps
>
> **Contradictions resolved:**
> - Previously assumed no Git experience → student actually uses Git for personal projects
>
> **Knowledge gaps identified (routed to progress-tracker during session):**
> - Frontend-backend communication (HTTP/API)
> - UI rendering principles
>
> **Strategy adjustment:** Shift to more practical, project-based teaching for this domain.
>
> *Per-concept updates (marking Self-Attention as ✅ Mastered, etc.) were handled by progress-tracker during the session.*
