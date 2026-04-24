# AI Teaching Skills

> Transform any LLM into your personal 1-on-1 tutor

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Compatible: Trae](https://img.shields.io/badge/Compatible-Trae-blue)](https://trae.ai)
[![Compatible: Claude](https://img.shields.io/badge/Compatible-Claude-orange)](https://claude.ai)

A comprehensive skill set that transforms LLMs into structured, personalized teaching agents with **memory**, **strategy**, and **goal alignment**.

---

## 🎯 What Makes This Different?

| Traditional LLM Teaching | With AI Teaching Skills |
|:---|:---|
| Starts from zero every conversation | ✅ **Remembers** your progress, resumes where you left off |
| Jumps around topics randomly | ✅ **Systematic** knowledge dependency chains |
| Takes "I understand" at face value | ✅ **Validates** with scenario-based questions |
| Drifts off-topic | ✅ **Guards** learning goals, prevents scope creep |
| One-size-fits-all | ✅ **Adapts** to your background and pace |

---

## 🚀 Quick Start

### Installation

**Option 1: Trae AI**
```bash
cp -r ai-teaching-skills/ your-project/.trae/skills/
```

**Option 2: Claude Code**
```bash
cp -r ai-teaching-skills/ ~/.claude/skills/
```

**Option 3: Claude Desktop**
1. Zip the `ai-teaching-skills/` folder
2. Settings → Capabilities → Skills → Upload

### Start Learning

Just say:
```
"I want to learn Web development"
```

The AI automatically:
1. **Diagnoses** your background (2-3 questions)
2. **Creates** your learning profile (`memory.md`)
3. **Plans** optimal starting point
4. **Teaches** systematically with validation

---

## 📚 How It Works

### The Teaching Loop

```
You: "I want to learn X"
    ↓
AI: [memory-init] "What's your current level?"
    ↓
AI: [student-memory] Reads your profile
    ↓
AI: [learning-guardian] Confirms learning goal
    ↓
AI: [deep-inquiry] Analyzes what you need to know
    ↓
AI: Teaches concept (following teaching_rules.md)
    ↓
AI: [concept-check] "If API returns 404, why?"
    ↓
You: Answer the scenario question
    ↓
AI: [conversation-reflection] Updates your profile
    ↓
Repeat until goal achieved
```

### Six Core Skills

| Skill | Purpose | When Used |
|-------|---------|-----------|
| **memory-init** | Create learning profile | First-time users |
| **student-memory** | Read existing profile | Every conversation start |
| **learning-guardian** | Guard learning goals | Before off-topic content |
| **deep-inquiry** | Analyze knowledge gaps | When stuck on concept |
| **concept-check** | Verify understanding | After each concept |
| **conversation-reflection** | Update profile | End of conversation |

---

## 🎓 Learning Stages

### Stage 1: 0 → 1 (Foundation)
**AI leads**, you follow:
- Diagnoses starting point
- Plans optimal path
- Teaches systematically
- Validates every step

### Stage 2: 1 → 10 (Growth)
**AI assists**, you drive:
- Answers your questions
- Analyzes dependencies
- Validates understanding
- You set the pace

### Stage 3: 10 → 100 (Mastery)
**AI accompanies**, you practice:
- Discusses problems
- Provides feedback
- You do the work
- AI supports reflection

> **Note:** Deep mastery requires deliberate practice. AI accelerates learning but can't replace hands-on experience.

---

## 🧠 Theoretical Foundation

This framework is grounded in learning science:

**Zone of Proximal Development** (Vygotsky)  
Learning happens between "what you know" and "what you can learn with guidance". We diagnose your true level to find the optimal starting point.

**Mastery Learning** (Bloom)  
Students must master current content before progressing. We validate understanding at every step to prevent "false confidence" accumulation.

**Cognitive Load Theory** (Sweller)  
Working memory is limited. We reduce load through chunked instruction, progressive disclosure, and dependency analysis.

---

## 💡 Example: Learning Web Development

**Traditional approach:**
```
You: "I want to learn Web dev"
AI: "Web dev includes HTML, CSS, JS, React, Node..."
    (30 minutes later)
You: "I already know HTML/CSS"
AI: "Oh... what about React?"
You: "Know that too"
AI: "Then what do you want to learn?"
You: "..."
```

**With AI Teaching Skills:**
```
You: "I want to learn Web dev"
AI: "What's your level?
    - Complete beginner
    - Know HTML/CSS
    - Have programming experience"
    
You: "Know HTML/CSS, no backend experience"

AI: "Got it. Starting with backend.
    
    [Teaches API concepts]
    
    Validation: If frontend calls API and gets 404,
    what are possible reasons?"
    
You: "Wrong endpoint or resource doesn't exist"

AI: "Correct! Continuing..."
    [Profile updated: API concepts ✓]
```

**Key differences:**
- ✅ Diagnoses first, teaches second
- ✅ No repetition of known content
- ✅ Validates understanding
- ✅ Remembers progress

---

## 🌍 Supported Domains

Works with any structured knowledge domain:

- 💻 **Programming** - Python, JavaScript, Rust, Go
- 🏗️ **Architecture** - Web, Distributed Systems, Cloud
- 🛠️ **Tools** - Git, Docker, Kubernetes, AWS
- 🧮 **Algorithms** - Data Structures, Machine Learning
- 🎨 **Design** - UI/UX, Photography
- 📊 **Business** - Product, Data Analysis

---

## 📁 Project Structure

```
ai-teaching-skills/
├── SKILL.md                    # Main skill definition
├── README.md                   # This file
├── LICENSE                     # MIT License
├── rules/
│   └── teaching_rules.md      # Pedagogical principles
├── skills/                     # Individual skills
│   ├── memory-init/
│   ├── student-memory/
│   ├── learning-guardian/
│   ├── deep-inquiry/
│   ├── concept-check/
│   └── conversation-reflection/
└── examples/                   # Sample learning profiles
    ├── memory-web-development.md
    └── memory-machine-learning.md
```

---

## 🤝 Contributing

We welcome contributions:

- 🐛 Bug reports
- 💡 Feature suggestions
- 📚 Domain-specific knowledge chains
- 🌍 Translations
- 📖 Documentation improvements

---

## 📄 License

[MIT License](LICENSE)

---

<p align="center">
  <i>Empowering everyone to have their personal AI tutor</i>
</p>
