<p align="center">
  <img src="desktop/Mentor-dots.png" width="72" alt="">
</p>

<h1 align="center">Mentor-dots</h1>

<p align="center"><strong>Windows 桌面 AI 学习管理助手</strong><br>
Mentor 跟进你的目标与进度，帮你决定下一步。导入学习材料后，Dot 陪你理解知识点、练习和复测。</p>

<p align="center">
  <a href="INSTALL.md">安装与启动</a> ·
  <a href="docs/teacher-runtime.md">学习协作架构</a> ·
  <a href="docs/teacher-field-test.md">真实教学验收</a> ·
  <a href="docs/decision.md">本轮产品决策与证据</a> ·
  <a href="desktop/README.md">桌面端使用与开发</a>
</p>

![课程对话中的散点图练习](desktop/docs/teacher-plots.png)

Mentor、课程 Dot、备课、后台回顾、公开检索和办公文件任务都由 OpenMausBot 驱动。每轮按需加载 Skill 和 MCP 工具。安装后双击开发版启动器即可打开学习空间。更新后请先从托盘完全退出旧实例。 [安装步骤](INSTALL.md) · [开发版启动器](dev.cmd)

## 让 Dot 从上次卡住的地方接着讲

在「模型设置」中启用模型后，Dot 会结合本课画像、作答记录和近期对话讲解。点「换个例子」会停在当前知识点，Dot 可以引用其他课件或提供分步演示。你可以在课程画像中更正或忘记 Dot 记录的卡点。Dot 可把时间冲突交给 Mentor，Mentor 也能请某一门课的 Dot 跟进。课表变更由你确认。在线讲解和后台跟进按模型用量计费。

## 导入学习材料，直接开始

一次选好同一主题的 PDF 或 PPTX，考试时间选填。点「上传并制定学习计划」后，Dot 会在对话里整理知识点和学习顺序，完成后可以直接开始。

提交会把本次选中课件的正文发送给上传窗口标明的模型，按量计费。[查看处理范围与费用](INSTALL.md#可选云服务)

点击 Mentor 对话里的「推荐下一步」，或直接说「我现在只有 20 分钟，先做什么？」Mentor 会结合学习目标、进度和截止时间推荐一项行动。要改具体时间，可以说「帮我调整今天的学习日程，我只有 20 分钟」，再查看并确认建议。

![自编概率论示例课的学习计划，模型响应为模拟数据](desktop/docs/quick-plan.png)

## 练习与复测

在课程 Dot 的会话里点「小测」，先独立作答，卡住时再看提示。需要复测的知识点会出现在学习画像里，到期后可从Mentor 的提醒继续练习。

![根据昨天的作答推荐五分钟复测](desktop/docs/return-study.png)

## 课程本体

Dot 把课件组织成可追溯的概念。比如「条件概率」和课件里经核对的英文别名 `Conditional Probability` 可以关联到同一个概念，概念能回到各份课件的原页。关系图显示哪些概念需要先学，也标明关系来自课件、教学建议还是你的编辑。

从一个概念可以查看两类记录。**课件出处**用于核对概念和先修关系，**作答证据**用于核对你的掌握状态。Dot 根据先修关系和掌握状态建议下一步学什么，Mentor 再结合考试日期和空闲时间安排何时学。

## 学习画像

在左侧打开「学习画像」，先看各科独立答对过哪些知识点，再点课程或知识点回看作答。可以按到期、待验证、已通过、课内、专项和原文回忆筛选。展开一个知识点可核对当时的回答、提示、复测时间与课件原页，有题目时可以直接换题验证。

![两门示例课的独立作答、到期复测与下一步建议](desktop/docs/profile-overview.png)

每门课的基础、目标和讲解偏好都能自行修改。画像只汇总本机可核对的记录，阅读进度与独立解题分开计算。查看画像无需密钥，不发送课程内容。

## 查公开资料

在 Mentor 或课程 Dot 里直接问「这个项目最近更新了什么」「找几篇关于 latent diffusion 的论文」，也可以点输入框的「＋ → 联网检索」。展开「思考与执行」查看查过的关键词、网页和结果数量，点正文中的编号核对出处。查询社交动态时，公开索引可能漏掉原帖或刚发的内容。

检索词会发给 Exa、arXiv 或 GitHub。Exa 限流时改用 Bing 和 Jina Reader。查公开资料时请单独发一条消息，避免带上个人资料。写明「不要联网」可以禁用当轮公开检索。[处理范围与费用](INSTALL.md#可选云服务)

## 从一份课件开始

把同一门课的 PDF 和 PPTX 拖入「上传课件」。展开「更多选项」，读论文可以选「论文速览」，只看研究问题、方法与局限。复习课件可以选「逐点学习」，让 Dot 一次只讲一个知识点。每门课分别保存你的学习目标、讲解偏好和作答记录。

**只剩十分钟也能直接学。** 在课程 Dot 的对话里点「开始学习」，先看原文、页码和一个具体问题。「换个例子」会停在当前知识点，「继续」前进一个小点。「试一道题」会先出题，题目暂放后可以接着答。Dot 会区分提示后做对、独立做对和隔天复测。[查看学习流程与实测记录](docs/learning-flow-check.md)

**第 1 讲的「条件概率」和第 15 讲的 Conditional Probability 是同一个概念吗？** 在课程对话里打开「课程本体」，用任一种语言搜索，逐条对照原文和页码。点「讲这一点」从对应课件开始。需要自行校读或调整时，可在课件里打开手动备课。[查看操作与验收](docs/course-wiki.md)

![在金融统计的 15 份示例课件中搜索条件概率，核对各讲原文](desktop/docs/course-map.png)

**两门课都要复习，今天只有 40 分钟。** 各科 Dot 把待复测项目和截止时间交给 Mentor，你可以查看每科分到的时间、确认调整，再到「学习计划」查看安排同步情况。[查看协作机制与 Grok Bot 对比](docs/bot-collaboration.md)

**换一张图，还能判断对吗？** 在学科私聊里点「小测 → 相关系数 · 看图判断」。如果需要提示才能答对，Dot 会把这次记为「辅助完成」。再做一道变式题，看看这次能否独立判断。打开「知识点与复习」可以找到待复测的内容。

**「今晚只有半小时」** 把这句话发给 Mentor，Mentor 会结合各科考试时间和可用时段提出新安排。你可以对比前后两张课表、换个方案，或保留原计划。只有点「确认调整」，新课表才生效。

| Dot · 查看作答记录 | Mentor · 确认复习安排 |
| --- | --- |
| ![学科私聊中的学习记录](desktop/docs/teacher-records.png) | ![待确认的复习安排](desktop/docs/teachers-plan.png) |

## 在桌面上随时继续学习

<table>
<tr>
<td width="62%">

<p><strong>私聊小窗</strong><br>
看课件时按 <kbd>Ctrl</kbd> + <kbd>Alt</kbd> + <kbd>M</kbd> 呼出学习对话。关闭主窗口后，应用留在系统托盘。</p>

<p><strong>窗口跟课</strong><br>
授权一个 PowerPoint 或 WPS 演示窗口，Dot 就能在本机识别当前页。可以随时暂停或停止。</p>

<p><strong>主动提醒</strong><br>
Mentor 和各科 Dot 会在复习到期或考试临近时发消息。你可以设置静默时段、限制通知次数，或在会话菜单选择「今天别催」。</p>

</td>
<td width="38%"><img src="desktop/docs/teachers-mini.png" alt="桌面学习小窗中的跨课程安排" width="310"></td>
</tr>
</table>

## 在 Windows 上运行

从本地源码运行需要 Windows x64、Python 3.13 和 Microsoft Edge WebView2 运行时。解压对应版本的源码，在 `desktop` 文件夹里打开 PowerShell，运行以下命令。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe desktop.py
```

在左下角「模型设置」连接 DeepSeek 或阿里云百炼（北京）后，即可备课与在课程对话中提问。PDF 和 PPTX 原件保存在本机，部分图片页可用 Windows OCR 识别。使用云服务前请阅读[数据发送范围与费用说明](INSTALL.md#可选云服务)。

## 更多入口

- [桌面端使用与开发](desktop/README.md) · 学习档案、跟课、测试和打包 EXE
- [独立教学 Skill](SKILL.md) · 在支持 Skill 的聊天工具中使用教学规则
- [课程 PPT 陪学](skills/course-ppt-tutor/README.md) · 在 Codex 中按课件学习

界面截图来自示例课程。项目采用 [MIT 许可证](LICENSE)。
