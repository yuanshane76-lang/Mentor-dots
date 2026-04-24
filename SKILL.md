---
name: "ai-teaching-skills"
description: "A comprehensive skill set that transforms LLMs into structured, personalized teaching agents with memory, strategy, and goal alignment. Based on Zone of Proximal Development and Mastery Learning theories."
version: "1.0.0"
author: "Your Name"
license: "MIT"
tags:
  - education
  - teaching
  - learning
  - tutoring
  - pedagogy
supported-agents:
  - trae
  - claude
  - claude-code
  - any-llm-agent
---

# AI Teaching Skills

Transform any LLM into your personal 1-on-1 tutor.

## Overview

This skill set equips AI agents with structured teaching capabilities based on established learning science theories:

- **Zone of Proximal Development** (Vygotsky) - Find the optimal learning starting point
- **Mastery Learning** (Bloom) - Ensure true understanding before progressing
- **Cognitive Load Theory** (Sweller) - Reduce mental overhead through chunked instruction

## What It Does

| Traditional LLM Teaching | With These Skills |
|:---|:---|
| Starts from zero every conversation | ✅ Remembers your progress, resumes where you left off |
| Jumps around topics randomly | ✅ Follows knowledge dependency chains systematically |
| Takes your "I understand" at face value | ✅ Validates understanding with scenario-based questions |
| Drifts off-topic (Web dev → Fourier transforms) | ✅ Guards learning goals, alerts on deviations |
| One-size-fits-all depth | ✅ Adapts depth and path to your background |

## Quick Start

### 1. Installation

**For Trae:**
```bash
# Copy to your project's .trae/skills/ directory
cp -r ai-teaching-skills/ your-project/.trae/skills/
```

**For Claude Code:**
```bash
# Copy to ~/.claude/skills/
cp -r ai-teaching-skills/ ~/.claude/skills/
```

**For Claude Desktop:**
1. Zip the `ai-teaching-skills/` directory
2. Import via Settings → Capabilities → Skills → Upload Skill

### 2. Start Learning

Simply tell your AI:

```
"I want to learn Web development"
```

The AI will automatically:
1. Initialize your learning profile (2-3 questions)
2. Create a `memory.md` learning档案
3. Determine where to start based on your level
4. Progress systematically with understanding checks

## Skill Components

This package includes 6 interconnected skills:

### 1. memory-init
**Purpose:** Initialize learning profile for new students  
**When to use:** First-time users or when switching domains  
**Files:** `skills/memory-init/SKILL.md`

### 2. student-memory
**Purpose:** Read existing learning profile  
**When to use:** At the start of every conversation  
**Files:** `skills/student-memory/SKILL.md`

### 3. learning-guardian
**Purpose:** Monitor alignment with learning goals  
**When to use:** Before explaining potentially off-topic concepts  
**Files:** `skills/learning-guardian/SKILL.md`

### 4. deep-inquiry
**Purpose:** Analyze knowledge dependency chains  
**When to use:** When student doesn't understand a concept  
**Files:** `skills/deep-inquiry/SKILL.md`

### 5. concept-check
**Purpose:** Verify true understanding vs. false confidence  
**When to use:** After teaching each concept  
**Files:** `skills/concept-check/SKILL.md`

### 6. conversation-reflection
**Purpose:** Update learning profile after session  
**When to use:** End of each conversation  
**Files:** `skills/conversation-reflection/SKILL.md`

## Teaching Workflow

```
New Learner
    ↓
[memory-init] Create initial profile
    ↓
[student-memory] Read profile
    ↓
[learning-guardian] Confirm learning goal
    ↓
[deep-inquiry] Analyze knowledge dependencies
    ↓
[learning-guardian] Check concept alignment
    ↓
Teach concept (following teaching_rules.md)
    ↓
[concept-check] Verify understanding
    ↓
If passed → Continue to next concept
If failed → Return to [deep-inquiry]
    ↓
[conversation-reflection] Update profile
    ↓
Loop until goal achieved
```

## Core Mechanisms

### Progressive Disclosure
Skills load information only when needed:
- **Level 1:** Skill metadata (always in context)
- **Level 2:** SKILL.md content (loaded when relevant)
- **Level 3:** Additional resources (loaded on demand)

### Memory Management
- `memory.md` serves as persistent learning档案
- Tracks: goals, progress, knowledge gaps, preferences
- Enables continuity across conversations

### Goal Guardianship
Prevents knowledge scope creep:
- Monitors alignment between content and learning goal
- Alerts when deviating (e.g., Web dev → Signal processing)
- Respects learner curiosity while maintaining focus

### Dependency Analysis
Finds true knowledge gaps:
- Analyzes prerequisite chains
- Identifies missing foundations
- Plans optimal learning paths

### Understanding Validation
Distinguishes true understanding from false confidence:
- Scenario-based questions (not "Do you understand?")
- Application-level probes
- Identifies "I kinda get it" warning signs

## Teaching Rules

Core pedagogical principles in `rules/teaching_rules.md`:

- **Student-centered:** Pace determined by understanding, not content volume
- **Concept granularity:** Maximum 3 core points per concept
- **Analogy-first:** Explain unfamiliar concepts with familiar scenarios
- **Misconception alerts:** Proactively correct common errors
- **False confidence detection:** Recognize "I more or less understand" signals

## Supported Domains

Works with any domain having clear knowledge structures:

- 💻 Programming (Python, JavaScript, Rust, Go)
- 🏗️ System Architecture (Web, Distributed Systems, Cloud)
- 🛠️ Tools (Git, Docker, Kubernetes, AWS)
- 🧮 Algorithms (Data Structures, Machine Learning)
- 🎨 Design (UI/UX, Photography)
- 📊 Business (Product Management, Data Analysis)

## Learning Stages

### Stage 1: 0 → 1 (Quick Start)
AI takes the lead:
- Diagnoses your starting point
- Plans optimal learning path
- Teaches systematically
- Validates understanding

### Stage 2: 1 → 10 (Guided Growth)
AI assists:
- Answers questions
- Analyzes dependencies
- Validates understanding
- You drive the pace

### Stage 3: 10 → 100 (Independent Practice)
AI accompanies:
- Discusses problems
- Provides feedback
- You do the practice
- AI supports reflection

## Examples

See `examples/` directory:
- `memory-web-development.md` - Web dev learning profile
- `memory-machine-learning.md` - ML learning profile

## File Structure

```
ai-teaching-skills/
├── SKILL.md                          # This file - main entry point
├── README.md                         # Human-readable documentation
├── rules/
│   └── teaching_rules.md            # Core pedagogical principles
├── skills/                           # Individual skills
│   ├── memory-init/
│   │   └── SKILL.md
│   ├── student-memory/
│   │   └── SKILL.md
│   ├── learning-guardian/
│   │   └── SKILL.md
│   ├── deep-inquiry/
│   │   └── SKILL.md
│   ├── concept-check/
│   │   └── SKILL.md
│   └── conversation-reflection/
│       └── SKILL.md
├── examples/                         # Example learning profiles
│   ├── memory-web-development.md
│   └── memory-machine-learning.md
└── LICENSE                           # MIT License
```

## Theoretical Foundation

**Zone of Proximal Development** (Vygotsky)  
Learning occurs between "current level" and "potential development level". The framework diagnoses true level via `deep-inquiry` to find optimal starting points.

**Mastery Learning** (Bloom)  
Students must master current content before progressing. `concept-check` ensures understanding before continuing, preventing "false understanding" accumulation.

**Cognitive Load Theory** (Sweller)  
Working memory is limited. The framework reduces load through chunked instruction, progressive disclosure, and knowledge dependency analysis.

## Contributing

Contributions welcome:
- Share use cases
- Add domain-specific knowledge chains
- Improve teaching strategies
- Report issues

## License

MIT License - See LICENSE file

## Agent Compatibility

This skill set is designed to work with:
- ✅ Trae AI
- ✅ Claude Code
-