# 课程 PPT 陪学 · Course PPT Tutor

带上老师的 PPT、导出的 PDF、截图或讲义，直接在聊天里学。课件和已定计划给出学习顺序，你决定每一轮是往下讲、停下来弄懂一句话，还是自己试做一道题。

这是一个可单独安装的聊天 Skill。需要托盘提醒、老师私聊小窗或多科排课，请使用 [Mentor-dots Windows 桌面端](https://github.com/yuanshane76-lang/Mentor-dots)。

## 安装到 Codex

把整个 `course-ppt-tutor` 文件夹放到 `~/.agents/skills/`，使 `SKILL.md` 位于 `~/.agents/skills/course-ppt-tutor/SKILL.md`。Windows 的 `~` 是你的用户主目录。只在某项目使用时，把该文件夹放进项目的 `.agents/skills/`。在 Codex 输入 `$`，搜索并选中 `course-ppt-tutor`。如果列表尚未刷新，重新启动 Codex。

## 开始学

附上课件或给出 Codex 可读取的文件路径，然后发一句。

```text
用 $course-ppt-tutor 陪我学这份 PDF。我已经学到第 6 页的第一张表。
按老师课件的顺序从这里接着讲，每次一个小知识点。我看不到课件，请把会用到的数据或图直接放在聊天里。
```

- **继续** → 从停下的位置进入紧接的小知识点。
- **这一格看不懂** → 就用同一行的数字把这一步拆开。
- **我想先做原题** → 先给题目和数据，等你答，再按原数据解释判断。
- **给我详细答案** → 当轮讲完整推理。

在同一聊天里可以直接说“继续”。另开聊天时，带上课件和上次停在哪一页、哪一个点。已有学习计划也可以一并给出。

[教学规则](SKILL.md) · [自编课件与对话示例](references/teaching-examples.md) · [MIT 许可证](LICENSE)
