---
name: "Mentor-dots"
description: "AI mentoring skills with memory, validation, and goal alignment. Transforms LLMs into structured, personalized teaching agents based on Zone of Proximal Development and Mastery Learning theories. Includes multi-domain learning management and course slide tutoring in chat."
version: "3.0.0"
author: "yuanshane76-lang"
license: "MIT"
tags:
  - education
  - teaching
  - learning
  - tutoring
  - pedagogy
  - mentoring
  - multi-domain
supported-agents:
  - trae
  - claude
  - claude-code
  - any-llm-agent
---

# Mentor-dots · Teaching Skill v3.0

This optional Skill brings guided tutoring and multi-subject learning records to a compatible chat agent. It runs independently of the [Mentor-dots Windows app](https://github.com/yuanshane76-lang/Mentor-dots). The version and Markdown learning profiles described here belong to the Skill.

## Overview

This skill set equips AI agents with structured teaching capabilities based on established learning science theories:

- **Zone of Proximal Development** (Vygotsky) - Find the optimal learning starting point
- **Mastery Learning** (Bloom) - Ensure true understanding before progressing
- **Cognitive Load Theory** (Sweller) - Reduce mental overhead through chunked instruction

**v3.0 NEW**: Multi-domain learning management - track progress across multiple subjects independently.

## What It Does

| Traditional LLM Teaching | With These Skills |
|:---|:---|
| Starts from zero every conversation | ✅ Remembers your progress, resumes where you left off |
| Jumps around topics randomly | ✅ Follows knowledge dependency chains systematically |
| Takes your "I understand" at face value | ✅ Validates understanding with scenario-based questions |
| Drifts off-topic (Web dev → Fourier transforms) | ✅ Guards learning goals, alerts on deviations |
| One-size-fits-all depth | ✅ Adapts depth and path to your background |
| Can only learn one subject at a time | ✅ **Multi-domain**: learn multiple subjects in parallel, independent progress tracking ⭐ v3.0 |

## Quick Start

### Course Slide Tutoring

When a learner wants to study a specific course deck in chat or resume an existing slide-tutoring session, follow [Course PPT Tutor](skills/course-ppt-tutor/SKILL.md) for that session. It carries over the learner’s goal, progress and one-concept pacing. The course deck and the learner’s plan set the sequence. This workflow takes precedence over learning-profile setup, dependency-based ordering, mandatory concept checks and automatic progress writes during slide tutoring.

### 1. Installation

For slide tutoring in Codex, follow the [standalone Course PPT Tutor guide](skills/course-ppt-tutor/README.md). For the full teaching Skill, create a folder named `Mentor-dots` containing `SKILL.md`, `LICENSE`, `skills/`, `rules/` and `examples/`. Leave the Windows client, local Python environment and learning data out of the package.

If you cloned the repository with Git, run this command from its root to create a ZIP with only the tracked Skill files.

```sh
git archive --format=zip --prefix=Mentor-dots/ --output=Mentor-dots-skills.zip HEAD SKILL.md LICENSE skills rules examples
```

| Host | Where to put the Skill |
| --- | --- |
| Trae | Extract the folder under `your-project/.trae/skills/` |
| Claude Code | Extract the folder under `~/.claude/skills/` |
| Claude Desktop | Upload the ZIP from the Skills settings if file import is available |

After extraction, the main file should be at `<skills directory>/Mentor-dots/SKILL.md`. Restart the host if it has not picked up the new Skill. Profile tracking requires permission to write files in the learning workspace.

### 2. Start Learning

Simply tell your AI:

```
"I want to learn Web development"
```

The AI will automatically:
1. Initialize your learning profile (2-3 questions)
2. Create a `memory.md` learning profile
3. Determine where to start based on your level
4. Progress systematically with understanding checks

## Skill Components

This package includes 10 interconnected skills and [Course PPT Tutor](skills/course-ppt-tutor/README.md), which can also be installed on its own.

### v3.0 New: Multi-Domain Skills

| Skill | Purpose | When to Use |
|-------|---------|-------------|
| **domain-switcher** | Switch between learning domains, restore context | At conversation start / when switching topics |
| **learning-goal-manager** | Add/manage learning domains and goals | "I want to learn X" |
| **multi-domain-dashboard** | Show progress overview across all domains | "How am I doing?" |
| **progress-tracker** | Update domain-specific progress and sync index | After concept-check passes |

### Core Teaching Skills

| Skill | Purpose | When to Use |
|-------|---------|-------------|
| **memory-init** | Initialize learning profile for new domains | When starting a new domain |
| **student-memory** | Read current domain's learning profile | At the start of every conversation |
| **learning-guardian** | Monitor alignment with learning goals | Before explaining potentially off-topic concepts |
| **deep-inquiry** | Analyze knowledge dependency chains | When student doesn't understand a concept |
| **concept-check** | Verify true understanding vs. false confidence | After teaching each concept |
| **conversation-reflection** | Update learning profile after session | End of each conversation |

## Teaching Workflow (v3.0 Multi-Domain)

```
Conversation Start
    ↓
[domain-switcher] Confirm/Switch active domain
    ↓
[student-memory] Read current domain profile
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
If passed → [progress-tracker] Update domain memory + sync index
If failed → Return to [deep-inquiry]
    ↓
[conversation-reflection] Update profile
    ↓
[multi-domain-dashboard] Optional overview
    ↓
Loop until goal achieved
```

## Core Mechanisms

### Multi-Domain Management (v3.0)
- **Central Index**: `memories/index.md` tracks all domains
- **Independent Progress**: Each domain has its own memory file
- **Context Switching**: Switch domains without losing progress
- **Dashboard Overview**: See all learning progress at a glance
- **Cross-Domain References**: Compare concepts across domains

### Progressive Disclosure
Skills load information only when needed:
- **Level 1:** Skill metadata (always in context)
- **Level 2:** SKILL.md content (loaded when relevant)
- **Level 3:** Additional resources (loaded on demand)

### Memory Management
- `memories/[domain]/memory.md` serves as persistent learning档案 per domain
- `memories/index.md` serves as central index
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
- Identifies missing foundations (including hidden knowledge)
- Plans optimal learning paths
- Strictly maintains teaching order

### Understanding Validation
Distinguishes true understanding from false confidence:
- Scenario-based questions (not "Do you understand?")
- Application-level probes
- Identifies "I kinda get it" warning signs
- **One Concept at a Time** constraint

## Teaching Rules

Core pedagogical principles in `rules/teaching_rules.md` (v3.0 Multi-Domain):

- **Multi-domain context**: Domain switching, progress coordination
- **Student-centered**: Pace determined by understanding, not content volume
- **Concept granularity**: Maximum 3 core points per concept
- **Analogy-first**: Explain unfamiliar concepts with familiar scenarios
- **Misconception alerts**: Proactively correct common errors
- **False confidence detection**: Recognize "I more or less understand" signals

## Supported Domains

Works with any domain having clear knowledge structures:

- 💻 Programming (Python, JavaScript, Rust, Go, Java)
- 🏗️ System Architecture (Web, Distributed Systems, Cloud, Data Warehouse)
- 🛠️ Tools (Git, Docker, Kubernetes, AWS, Hadoop)
- 🧮 Algorithms (Data Structures, Machine Learning, LLMs)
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

- [Single-subject tutoring](examples/transformer-learning-session.md)
- [Switching subjects and restoring progress](examples/multi-domain-switching-session.md)
- [Teaching rules](rules/teaching_rules.md)

## Skill Package

```
Mentor-dots/
├── SKILL.md                              # This file - main entry point
├── LICENSE                               # MIT License
├── rules/
│   └── teaching_rules.md                # Core pedagogical principles (v3.0)
├── skills/                               # Core skills and course slide tutoring
│   ├── course-ppt-tutor/                  # Standalone course slide tutoring
│   │   └── SKILL.md
│   ├── domain-switcher/                  # ⭐ v3.0 NEW
│   │   └── SKILL.md
│   ├── learning-goal-manager/            # ⭐ v3.0 NEW
│   │   └── SKILL.md
│   ├── multi-domain-dashboard/           # ⭐ v3.0 NEW
│   │   └── SKILL.md
│   ├── progress-tracker/                 # Multi-Domain Version
│   │   └── SKILL.md
│   ├── memory-init/                      # Multi-Domain Version
│   │   └── SKILL.md
│   ├── student-memory/                   # Multi-Domain Version
│   │   └── SKILL.md
│   ├── learning-guardian/
│   │   └── SKILL.md
│   ├── deep-inquiry/
│   │   └── SKILL.md
│   ├── concept-check/
│   │   └── SKILL.md
│   └── conversation-reflection/
│       └── SKILL.md
└── examples/
    ├── transformer-learning-session.md
    └── multi-domain-switching-session.md
```

## Theoretical Foundation

**Zone of Proximal Development** (Vygotsky)  
Learning occurs between "current level" and "potential development level". The framework diagnoses true level via `deep-inquiry` to find optimal starting points.

**Mastery Learning** (Bloom)  
Students must master current content before progressing. `concept-check` ensures understanding before continuing, preventing "false understanding" accumulation.

**Cognitive Load Theory** (Sweller)  
Working memory is limited. The framework reduces load through chunked instruction, progressive disclosure, and knowledge dependency analysis.

## Version History

**v3.0 (Multi-Domain)**:
- New: domain-switcher, learning-goal-manager, multi-domain-dashboard skills
- Updated: student-memory, progress-tracker, memory-init for multi-domain support
- New: Central index (`memories/index.md`) coordination
- New: Domain-independent progress tracking
- New: Cross-domain reference support

**v2.0 (Progress Tracking)**:
- New: progress-tracker skill
- Enhanced: deep-inquiry with strict teaching order
- Enhanced: concept-check with One Concept at a Time constraint

**v1.0 (Initial Release)**:
- 6 core teaching skills
- memory.md based learning profiles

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
- ✅ Claude Desktop
