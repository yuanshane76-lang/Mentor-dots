# Installation Guide

For the standalone course slide tutoring skill, follow the [Course PPT Tutor installation instructions](skills/course-ppt-tutor/README.md#安装到-codex).

## Quick Install

### For Trae AI

```bash
# Clone the repository
git clone https://github.com/yuanshane76-lang/Mentorskill.git ai-teaching-skills

# Copy to your project's .trae/skills/ directory
cp -r ai-teaching-skills/ your-project/.trae/skills/
```

### For Claude Code

```bash
# Clone the repository
git clone https://github.com/yuanshane76-lang/Mentorskill.git ai-teaching-skills

# Copy to global skills directory
cp -r ai-teaching-skills/ ~/.claude/skills/
```

### For Claude Desktop

1. Download or clone this repository
2. Zip the `ai-teaching-skills/` folder
3. Open Claude Desktop
4. Go to Settings → Capabilities → Skills
5. Click "Upload Skill" and select the zip file

## Verify Installation

After installation, start a conversation with your AI and say:

```
"I want to learn something new"
```

The AI should:
1. Ask about your learning goal
2. Ask about your current level
3. Create a learning profile

If this happens, the skills are working correctly!

### Multi-Domain Features (v3.0)

To verify multi-domain support:
```
"I also want to learn Machine Learning"
```

The AI should:
1. Create a separate domain profile
2. Maintain independent progress for each domain
3. Allow switching between domains

## File Structure After Installation

```
.trae/skills/ai-teaching-skills/
├── SKILL.md                              # Main skill definition (v3.0)
├── README.md                             # Documentation
├── LICENSE                               # MIT License
├── INSTALL.md                            # This file
├── rules/
│   └── teaching_rules.md                # Core teaching principles (v3.0)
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
└── examples/                             # Example learning profiles
    ├── memory-web-development.md
    ├── memory-machine-learning.md
    └── transformer-learning-session.md
```

## Troubleshooting

### Skills not loading
- Check that the directory structure matches above
- Ensure SKILL.md files have proper YAML frontmatter
- Restart your AI agent

### Memory file not created
- The AI needs write permissions to create `memory.md`
- Check that the working directory is writable

### Skills not triggering
- Make sure to mention learning/teaching keywords
- Try: "I want to learn..." or "Teach me..."

### Domain switching not working
- Ensure `memories/index.md` exists and has correct structure
- Verify all 10 skill directories exist
- Check that NEW v3.0 skills (domain-switcher, learning-goal-manager, multi-domain-dashboard) are installed
