---
name: "memory-init"
description: "Initializes a new learning profile (memory.md) for a student when they first start learning. Invoke when no memory.md exists or when student explicitly wants to reset their profile."
---

# Memory Initialization Skill

## Purpose

Creates a new `memory.md` file for students who are just starting their learning journey. This is the **entry point** of the entire teaching framework.

**When to use**:
- Student has no existing memory.md
- Student wants to start learning a completely new domain
- Student wants to reset their learning profile

## When to Invoke

**CRITICAL: Must be invoked when:**

1. **First-time student** - No memory.md file exists
2. **New domain** - Student wants to learn something unrelated to current profile
3. **Explicit reset** - Student asks to "start over" or "reset my progress"

## The Initialization Process

### Step 1: Check for Existing Profile

Before creating new profile:
```
Check if memory.md exists
├── If exists → Read it and ask: "You have an existing profile for [domain]. Create new or continue?"
└── If not exists → Proceed with creation
```

### Step 2: Gather Essential Information

**Must collect:**

1. **Learning Goal** (Required)
   - Ask: "What do you want to learn?"
   - Ask: "What does success look like for you?"
   - Document specific, measurable goal

2. **Current Level** (Required)
   - Ask: "What's your current experience with [domain]?"
   - Options: Complete beginner / Some basics / Intermediate / Advanced

3. **Learning Style** (Optional but recommended)
   - Ask: "How do you prefer to learn?"
   - Examples: Hands-on projects / Theory first / Mixed

### Step 3: Create memory.md Structure

Generate the file with this structure:

```markdown
# Learning Profile

## Learning Goal Statement

**Primary Goal**: [Student's goal]

**Scope Definition**:
- ✅ In Scope: [What's included]
- ❌ Out of Scope: [What's excluded]

**Success Criteria**: [How we'll know they achieved it]

**Goal Evolution Log**:
| Date | Change | Reason |
|------|--------|--------|
| [Today] | Initial goal set | Starting learning journey |

---

## Learner Information
- **Learning Style**: [Style preference]
- **Current Status**: [Current level]
- **Key Gaps**: [To be filled during learning]
- **Teaching Preferences**: [To be discovered]

---

## Domain Configuration

**Current Domain**: [Domain name]

### Domain-Specific Priorities
[To be filled as learning progresses]

### Concept Depth Classification
| Level | Description | Examples |
|-------|-------------|----------|
| **Must Understand** | Core concepts | [To be defined] |
| **Need to Know** | Important details | [To be defined] |
| **Awareness Only** | Know it exists | [To be defined] |

### Common Misconceptions in This Domain
[To be populated during teaching]

### Knowledge Dependency Chains
[To be built during teaching]

---

## Knowledge Graph

### [Domain Area 1]
| Concept | Status | Notes |
|---------|--------|-------|
| [Concept 1] | ⬜ Not Started | |
| [Concept 2] | ⬜ Not Started | |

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

- [ ] [Project 1]

---

*Learning profile created on [Date]*
*Last updated: [Date]*
```

### Step 4: Set Initial Expectations

After creating the file, inform the student:

> "✅ Your learning profile has been created!
>
> **Your Goal**: [Goal]
> **Current Level**: [Level]
>
> This profile will track:
> - What you've learned
> - What you're working on
> - Questions you have
> - Progress toward your goal
>
> It updates automatically as we learn together. Ready to start?"

## Template Profiles by Domain

### Web Development Template

```markdown
## Domain Configuration

**Current Domain**: Web Development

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
```

### Machine Learning Template

```markdown
## Domain Configuration

**Current Domain**: Machine Learning

### Domain-Specific Priorities
- Model training workflow
- Feature engineering
- Model evaluation

### Concept Depth Classification
| Level | Examples |
|-------|----------|
| **Must Understand** | Train/test split, cross-validation, gradient descent |
| **Need to Know** | Linear regression, decision trees, random forests |
| **Awareness Only** | SVM kernels, neural architectures, hyperparameter tuning |

### Knowledge Graph

#### ML Fundamentals
| Concept | Status | Notes |
|---------|--------|-------|
| Supervised vs Unsupervised | ⬜ Not Started | |
| Classification vs Regression | ⬜ Not Started | |
| Train/Test Split | ⬜ Not Started | |
```

## Integration with Other Skills

```
[memory-init] → Create initial profile
        ↓
[student-memory] → Read the new profile
        ↓
[learning-guardian] → Confirm goal is clear
        ↓
Begin teaching cycle
```

## Important Notes

- **Don't over-engineer initial profile**: Start simple, let it evolve
- **Goal can change**: The profile is a living document
- **Student owns the profile**: They can request modifications anytime
- **Keep it lightweight**: Initial setup should take < 5 minutes

## Quick Start Template

For students who want to start immediately with minimal setup:

```markdown
# Learning Profile

## Learning Goal Statement
**Primary Goal**: [Quick goal]
**Success Criteria**: [Quick criteria]

## Learner Information
- **Current Level**: [Level]
- **Learning Style**: [Style]

## Knowledge Graph
| Concept | Status |
|---------|--------|
| [Topic 1] | ⬜ Not Started |
| [Topic 2] | ⬜ Not Started |

---
*Quick-start profile - will expand as we learn*
```
