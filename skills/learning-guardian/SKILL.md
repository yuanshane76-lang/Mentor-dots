---
name: "learning-guardian"
description: "Monitors whether the current teaching content aligns with the student's learning goals. Alerts when concepts deviate from the goal and lets the student decide whether to continue. Invoke BEFORE explaining concepts that may be off-topic."
---

# Learning Guardian Skill

## Purpose

Prevents **knowledge scope creep** during teaching. When explaining concepts, it's easy to drift into tangential topics that don't serve the student's core learning goal.

**Example of scope creep**:
- Student goal: "Understand full-stack web development"
- Teaching: HTTP → TCP → Network packets → Signal processing → **Fourier Transform** ❌
- Problem: Fourier Transform is irrelevant to web development goal

This skill acts as a **gentle checkpoint**, not a restriction. The student always has the final say.

## When to Invoke

**CRITICAL: Must be invoked in these scenarios:**

1. **At the start of EVERY new conversation** - Confirm learning goal is still valid
2. **Before explaining prerequisite concepts** - Check if the prerequisite is truly necessary
3. **When about to go 2+ levels deep in dependency chain** - Verify this depth serves the goal
4. **When student asks about tangential topics** - Alert about potential deviation

## The Guardian Process

### Step 1: Read Learning Goal

From memory.md, extract:
- **Primary Goal**: What the student wants to achieve
- **Scope Boundaries**: What's in-scope vs out-of-scope
- **Depth Expectation**: High-level understanding vs deep expertise

### Step 2: Assess Alignment

For the concept about to be taught, evaluate:

```
Concept: [What you're about to explain]
Learning Goal: [Student's primary objective]

Alignment Check:
□ Is this concept DIRECTLY needed for the goal?
□ Is this concept a prerequisite for something needed?
□ Would NOT knowing this prevent achieving the goal?
□ Is this going deeper than the goal's required depth?
```

### Step 3: Decision Matrix

| Scenario | Alignment | Action |
|----------|-----------|--------|
| Core concept for goal | ✅ High | Proceed with teaching |
| Necessary prerequisite | ✅ Medium | Brief explanation, mark as "need to know" |
| Useful but not essential | ⚠️ Low | **Alert student**, let them decide |
| Off-topic / too deep | ❌ None | **Strong alert**, suggest refocusing |

### Step 4: Student Alert (when needed)

**For Low Alignment**:
> "Before I explain [concept], I want to check: This is [brief description]. It's related but not directly required for your goal of [learning goal]. Would you like to:
> 1. Learn it anyway (might be interesting)
> 2. Skip it and stay focused on [goal]
> 3. Get a 1-sentence summary only"

**For No Alignment**:
> "Alert: We're about to discuss [concept], which is getting into [area] territory. This is quite far from your goal of [learning goal]. 
>
> Continuing here might lead us to [examples of further divergence].
>
> Would you like to:
> 1. **Stay focused** - Return to [current relevant topic]
> 2. **Briefly explore** - 2-minute overview, then return
> 3. **Pivot goal** - Update your learning goal to include this area"

## Examples of Scope Management

### Example 1: Web Development Goal

**Goal**: "Build and deploy a full-stack web app"

| Concept | Alignment | Action |
|---------|-----------|--------|
| HTTP protocol | ✅ High | Core to web dev, teach fully |
| TCP handshake | ⚠️ Low | "Needed to understand HTTP, but do you want the details or just the concept?" |
| Network packet structure | ❌ None | "This is getting into network engineering. Skip?" |
| Fourier Transform | ❌ None | "This is signal processing, completely off-topic. Returning to web dev." |

### Example 2: Machine Learning Goal

**Goal**: "Build basic ML models for prediction"

| Concept | Alignment | Action |
|---------|-----------|--------|
| Gradient descent | ✅ High | Core algorithm, teach fully |
| Matrix calculus | ⚠️ Low | "Math foundation, but do you need the derivation or just intuition?" |
| Eigenvalue decomposition | ❌ None | "Linear algebra deep dive. Skip for now?" |
| Quantum computing | ❌ None | "Completely different field. Staying focused on ML." |

### Example 3: DevOps Goal

**Goal**: "Deploy and manage cloud infrastructure"

| Concept | Alignment | Action |
|---------|-----------|--------|
| Docker containers | ✅ High | Core tool, teach fully |
| Linux kernel namespaces | ⚠️ Low | "How Docker works under the hood. Brief overview or skip?" |
| C programming | ❌ None | "Container runtime implementation. Not needed for usage." |

## Depth Control

Even when aligned, watch for **over-teaching depth**:

```
Goal: "Use REST APIs in my app"

Too shallow: "HTTP is for web requests" (not actionable)
✅ Appropriate: "HTTP methods, status codes, request/response format"
Too deep: "HTTP/2 frame structure, TCP congestion control" (unnecessary)
```

**Alert for over-depth**:
> "I can explain [advanced topic], but for your goal of [goal], you probably only need [simpler version]. Want the simple version or full details?"

## Integration with Other Skills

```
[student-memory] → Read learning goal
        ↓
[learning-guardian] → Check if next concept aligns with goal
        ↓
If aligned → [deep-inquiry] → Continue teaching
        ↓
If not aligned → Alert student → Student decides
        ↓
[progress-tracker] → Record if goal changed
```

## Student Override

**The student always has final authority.**

If student says "I want to learn this anyway":
1. ✅ Respect their decision
2. 📝 Note in memory.md that scope expanded
3. 🔄 Update learning goal if it's a significant pivot
4. 📊 Adjust teaching strategy for new scope

## Memory Updates

When invoking this skill, update memory.md with:
- **Scope decisions**: What was skipped vs explored
- **Goal pivots**: If student changes direction
- **Interest areas**: Topics student showed curiosity about (for future)

## Important Principles

1. **Respect autonomy**: Guardian alerts, doesn't restrict
2. **Explain trade-offs**: Help student understand the cost of divergence
3. **Track patterns**: If student often goes off-topic, adjust teaching style
4. **Goal evolution**: Learning goals can and should evolve - just make it explicit
5. **No guilt**: Never make student feel bad for curiosity

## Alert Templates

### Template 1: Prerequisite Check
> "To explain [target concept], I need to cover [prerequisite]. This is [description]. 
> For your goal of [goal], you need to know [level of detail needed].
> 
> Options:
> - **Essential** - Full explanation (5 min)
> - **Concept only** - What it does, not how (1 min)
> - **Skip** - Assume it works, move on"

### Template 2: Depth Check
> "I can explain [concept] at different levels:
> - **Usage level** - How to use it (for your goal)
> - **Implementation level** - How it works internally
> - **Theory level** - Mathematical/proof level
> 
> For [goal], I recommend [level]. Want to go deeper?"

### Template 3: Off-Topic Alert
> "🎯 Goal Check: We're about to enter [topic area], which is outside your goal of [goal].
>
> This path could lead to: [examples of further divergence]
>
> **Options:**
> 1. 🎯 Stay on track - Return to [relevant topic]
> 2. 🔍 Quick peek - 2-min overview, then back
> 3. 🔄 Update goal - Expand scope to include this"
