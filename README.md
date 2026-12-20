<p align="center">
  <img src="desktop/Mentor-dots.png" width="72" alt="">
</p>

<h1 align="center">Mentor-dots</h1>

<p align="center"><strong>Windows 桌面 AI 学习助手</strong><br>
一门课一位老师，陪你从上次卡住的地方接着学。班主任帮你把各科复习排进同一张课表。</p>

<p align="center">
  <a href="INSTALL.md">安装与启动</a> ·
  <a href="docs/teacher-runtime.md">教师协作架构</a> ·
  <a href="docs/teacher-field-test.md">真实教学验收</a> ·
  <a href="docs/decision.md">本轮产品决策与证据</a> ·
  <a href="desktop/README.md">桌面端使用与开发</a>
</p>

![学科老师在私聊里给出两张散点图，请学生判断线性相关性](desktop/docs/teacher-plots.png)

已按[安装说明](INSTALL.md)配置环境后，双击仓库根目录的 [dev.cmd](dev.cmd) 直接运行当前源码。更新后请先从托盘完全退出旧实例。

## 让老师接着上次的困难讲

在「模型设置」里保存持续辅导设置后，学科老师会结合本课画像、作答记录和近期对话讲解。点「没看懂」会停在当前小点，老师可以引用其他课件、提供分步演示。课程画像中可以更正或忘记老师记录的卡点。学科老师可把时间冲突交给班主任，班主任也能请某一科老师跟进。课表变更仍由你确认。在线教学需安装 [Node.js 和 Pi](INSTALL.md#教师运行环境)，后台跟进会产生模型调用费用。

## 上传课件，直接从第一课开始

一次选好同一门课的 PDF 或 PPTX，考试时间可填可不填。点「上传并制定教学计划」后，直接进入学科老师的对话。老师在后台梳理知识点并安排学习。可以切到其他会话，回来点「开始学习」。班主任的时间安排需要你确认才会生效。

启用在线模型时，提交会把本次选中课件的正文发送给上传窗口标明的模型，按量计费。可勾选「仅本地」。[查看处理范围与费用](INSTALL.md#可选云服务)

![自编概率论示例课的教学计划，模型响应为模拟数据](desktop/docs/quick-plan.png)

## 练习与复测

在学科老师的会话里点「小测」，先独立作答，卡住时再看提示。需要复测的知识点会出现在学习画像里，到期后可从班主任的提醒继续练习。

![班主任根据昨天的作答推荐五分钟复测](desktop/docs/return-study.png)

## 学习画像

在左侧打开「学习画像」，先看各科独立答对过哪些知识点，再点课程或知识点回看作答。可以按到期、待验证、已通过、课内、专项和原文回忆筛选。展开一个知识点可核对当时的回答、提示、复测时间与课件原页，有题目时可以直接换题验证。

![两门示例课的独立作答、到期复测与下一步建议](desktop/docs/profile-overview.png)

每门课的基础、目标和讲解偏好都能自行修改。画像只汇总本机可核对的记录，阅读进度与独立解题分开计算。查看画像无需密钥，不发送课程内容。

## 从一份课件开始

把同一门课的 PDF 和 PPTX 拖入「上传课件」。展开「更多选项」，读论文可以选「论文速览」，只看研究问题、方法与局限。复习课件可以选「逐点学习」，让老师一次只讲一个知识点。每门课分别保存你的学习目标、讲解偏好和作答记录。

**只剩十分钟也能直接学。** 在学科老师的聊天里点「开始学习」，先看原文、页码和一个具体问题。「没看懂」会停在这句话，「继续」前进一个小点。「练一下」先出题，题目暂放后可以接着答。老师会区分提示后做对、独立做对和隔天复测。[查看学习流程与实测记录](docs/learning-flow-check.md)

**第 1 讲的「条件概率」和第 15 讲的 Conditional Probability 是同一个考点吗？** 在老师对话里打开「知识网络」，用任一种语言搜索，逐条对照原文和页码。点「讲这一点」从对应课件开始。需要自行校读或调整时，可在课件里打开手动备课。[查看操作与验收](docs/course-wiki.md)

![在金融统计的 15 份示例课件中搜索条件概率，核对各讲原文](desktop/docs/course-map.png)

**两门课都要复习，今天只有 40 分钟。** 各科老师把待复测项目和截止时间交给班主任，你可以查看每科分到的时间、确认调整，再到「学习计划」查老师回执。[查看协作机制与 Grok Bot 对比](docs/bot-collaboration.md)

**换一张图，还能判断对吗？** 在学科私聊里点「小测 → 相关系数 · 看图判断」。如果需要提示才能答对，老师会把这次记为「辅助完成」。再做一道变式题，看看这次能否独立判断。打开「知识点与复习」可以找到待复测的内容。

**「今晚只有半小时」** 把这句话发给老师，班主任会结合各科考试时间和可用时段提出新安排。你可以对比前后两张课表、换个方案，或保留原计划。只有点「确认调整」，新课表才生效。

| 学科老师 · 查看作答记录 | 班主任 · 确认复习安排 |
| --- | --- |
| ![学科私聊中的学习记录](desktop/docs/teacher-records.png) | ![班主任发来的待确认排课方案](desktop/docs/teachers-plan.png) |

## 在桌面上随时找老师

<table>
<tr>
<td width="62%">

<p><strong>私聊小窗</strong><br>
看课件时按 <kbd>Ctrl</kbd> + <kbd>Alt</kbd> + <kbd>M</kbd> 呼出老师。关闭主窗口后，应用留在系统托盘。</p>

<p><strong>窗口跟课</strong><br>
授权一个 PowerPoint 或 WPS 演示窗口，老师就能在本机识别当前页。可以随时暂停或停止。</p>

<p><strong>主动提醒</strong><br>
班主任和学科老师会在复习到期或考试临近时发消息。你可以设置静默时段、限制通知次数，或在会话菜单选择「今天别催」。</p>

</td>
<td width="38%"><img src="desktop/docs/teachers-mini.png" alt="桌面私聊小窗中的班主任会话" width="310"></td>
</tr>
</table>

## 在 Windows 上运行

从本地源码运行需要 Windows x64、Python 3.13 和 Microsoft Edge WebView2 运行时。解压对应版本的源码，在 `desktop` 文件夹里打开 PowerShell，运行以下命令。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe desktop.py
```

**无需 API Key 即可开始。** PDF 和 PPTX 解析、课程索引、内置练习、判题、排课和提醒都可以离线使用。部分图片页可用 Windows OCR 识别。点左下角「模型设置」可为开放式问答和知识点校订选用 DeepSeek 或阿里云百炼（北京）。复杂文档可选用 MinerU 云解析。使用云服务前请阅读[数据发送范围与费用说明](INSTALL.md#可选云服务)。

## 更多入口

- [桌面端使用与开发](desktop/README.md) · 学习档案、跟课、测试和打包 EXE
- [独立教学 Skill](SKILL.md) · 在支持 Skill 的聊天工具中使用教学规则
- [课程 PPT 陪学](skills/course-ppt-tutor/README.md) · 在 Codex 中按课件学习

界面截图来自示例课程。项目采用 [MIT 许可证](LICENSE)。
