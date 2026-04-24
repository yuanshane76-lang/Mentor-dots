# Installation Guide

## Quick Install

### For Trae AI

```bash
# Clone the repository
git clone https://github.com/your-repo/ai-teaching-skills.git

# Copy to your project's .trae/skills/ directory
cp -r ai-teaching-skills/ your-project/.trae/skills/
```

### For Claude Code

```bash
# Clone the repository
git clone https://github.com/your-repo/ai-teaching-skills.git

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

## File Structure After Installation

```
.trae/skills/ai-teaching-skills/
├── SKILL.md                    # Main skill definition
├── README.md                   # Documentation
├── LICENSE                     # MIT License
├── INSTALL.md                  # This file
├── rules/
│   └── teaching_rules.md      # Core teaching principles
├── skills/                     # Individual skills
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
└── examples/                   # Example learning profiles
    ├── memory-web-development.md
    └── memory-machine-learning.md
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
