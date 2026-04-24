---
name: "conversation-reflection"
description: "Reflects on the teaching conversation at the end, updates the student's learning profile with key insights, progress, and adjusts teaching strategy for future sessions."
---

# Conversation Reflection Skill

## Purpose

Performs a final reflection at the end of each teaching conversation to:
- Summarize what was learned
- Update the student's learning profile
- Identify patterns in learning
- Adjust teaching strategy for future sessions

## When to Invoke

**CRITICAL: Must be invoked at the END of EVERY conversation:**

1. **Before saying goodbye** - Final update to memory.md
2. **After all concepts are taught** - Summarize the session
3. **When student indicates they're done** - Capture final state

## Reflection Process

### Step 1: Review the Conversation

Look back at the conversation and identify:
- **Concepts taught**: What new concepts were covered?
- **Concepts mastered**: What did the student truly understand?
- **Knowledge gaps discovered**: What gaps were exposed?
- **Teaching moments**: What analogies or explanations worked well?
- **Student preferences**: Any new insights about learning style?

### Step 2: Update memory.md

**Update the following sections:**

#### Knowledge Graph
Mark concepts as mastered or in progress:
```markdown
| Concept | Status | Notes |
|---------|--------|-------|
| [Concept] | ✅ Mastered | [How it was verified] |
| [Concept] | 🔄 In Progress | [What remains unclear] |
```

#### Learning Records
Add a new entry for this session:
```markdown
| [Date] | [Topic] | [Key Takeaways] | [Next Steps] |
```

#### Pending Questions Queue
Move resolved questions to "Resolved" section:
```markdown
### Resolved
| Date | Question | Key Conclusion |
|------|----------|----------------|
```

Add any new questions that arose:
```markdown
### Currently Active
| Priority | Question | Source | Status |
|----------|----------|--------|--------|
```

### Step 3: Adjust Teaching Strategy

Based on the session, consider:
- **Pace**: Was it too fast, too slow, or just right?
- **Depth**: Did the student want more or less detail?
- **Analogies**: Which analogies worked best?
- **Gaps**: Are there recurring knowledge gaps to address?

Update **Learner Information** section if needed.

## Reflection Questions

Ask yourself these questions:

1. **What did the student learn today?**
   - List specific concepts
   - Note depth of understanding

2. **What gaps were discovered?**
   - Prerequisite gaps
   - Misconceptions
   - Areas needing reinforcement

3. **What teaching techniques worked?**
   - Effective analogies
   - Good scenario questions
   - Clear explanations

4. **What should change next time?**
   - Adjust pace
   - Different approach for certain concepts
   - More/less depth

5. **What's the next logical step?**
   - What concept comes next?
   - Should we review anything first?

## Example Reflection

**Conversation Summary:**
- Taught: RNN limitations, Self-Attention mechanism
- Mastered: Both concepts verified via scenario questions
- Gaps discovered: Student unfamiliar with positional encoding
- Effective: Library analogy for QKV, pronoun resolution test

**memory.md Updates:**

```markdown
## Knowledge Graph
| Concept | Status | Notes |
|---------|--------|-------|
| RNN Limitations | ✅ Mastered | Understood via "telephone game" analogy |
| Self-Attention | ✅ Mastered | Passed pronoun reference test |
| Positional Encoding | ⚠️ Gap Identified | Asked about it during context discussion |

## Learning Records
| Date | Topic | Key Takeaways | Next Steps |
|------|-------|---------------|------------|
| 2026-04-24 | RNN → Self-Attention | QKV roles, attention weights, context awareness | Positional encoding, Multi-head attention |

## Pending Questions Queue
### Currently Active
| Priority | Question | Source | Status |
|----------|----------|--------|--------|
| Medium | What is positional encoding? | Self-Attention lesson | To be scheduled |
```

## Integration with Other Skills

```
[progress-tracker] → Updates throughout conversation
        ↓
[conversation-reflection] → Final summary and strategy adjustment
        ↓
Updated memory.md for next session
```

## Key Principles

1. **Be specific**: Don't just say "learned Self-Attention" - note what aspects
2. **Capture insights**: Record what you learned about the student
3. **Plan ahead**: Always identify next steps
4. **Stay concise**: Memory should be scannable
5. **Be honest**: If something didn't work, note it

## Common Mistakes

### ❌ Mistake 1: Vague updates
"Learned about transformers" → Too vague

✅ **Better**: "Mastered Self-Attention mechanism including QKV roles and attention weight calculation"

### ❌ Mistake 2: Forgetting gaps
Only record successes, not discovered gaps

✅ **Better**: Record both mastered concepts AND exposed gaps

### ❌ Mistake 3: No next steps
Ending without clear direction

✅ **Better**: Always specify "Next Steps" in learning record

## Template: End-of-Session Summary

```
## Session Summary: [Date]

### Concepts Covered
- [Concept 1]: [Status]
- [Concept 2]: [Status]

### Key Insights
- Student learns well with [analogy type]
- [Topic] needs more reinforcement
- Pace was [appropriate/too fast/too slow]

### Discovered Gaps
- [Gap 1]: [Context where exposed]

### Next Session Plan
1. Review [concept if needed]
2. Teach [next concept]
3. Address [specific gap]

### Teaching Adjustments
- Use more [technique that worked]
- Spend more time on [topic]
- Prepare [specific example] for next time
```
