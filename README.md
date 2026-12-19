<p align="center">
  <img src="desktop/Mentor-dots.png" width="72" alt="">
</p>

<h1 align="center">Mentor-dots</h1>

<p align="center"><strong>Windows 桌面 AI 学习助手</strong><br>
一门课一位老师，陪你从上次卡住的地方接着学。班主任帮你把各科复习排进同一张课表。</p>

<p align="center">
  <a href="INSTALL.md">安装与启动</a> ·
  <a href="docs/decision.md">本轮产品决策与证据</a> ·
  <a href="desktop/README.md">桌面端使用与开发</a>
</p>

![学科老师在私聊里给出两张散点图，请学生判断线性相关性](desktop/docs/teacher-plots.png)

已按[安装说明](INSTALL.md)配置环境后，双击仓库根目录的 [dev.cmd](dev.cmd) 直接运行当前源码。更新后请先从托盘完全退出旧实例。

## 先花五分钟试一题

首次打开点「先试一道题」，会打开独立的临时示例窗口。试着先答 `1/2`，再写“我用的是 17/32”。老师会向你核对算式。如果靠提示做对，点「模拟次日复测」换到金融统计题。老师会先收答案，再问为什么选这个分母。示例关闭后清除，正式档案不会写入这些成绩。

![班主任根据昨天的作答推荐五分钟复测](desktop/docs/return-study.png)

## 学习画像

在左侧打开「学习画像」，先看各科独立答对过哪些知识点，再点课程或知识点回看作答。可以按到期、待验证、已通过、课内、专项和原文回忆筛选。展开一个知识点可核对当时的回答、提示、复测时间与课件原页，有题目时可以直接换题验证。

![两门示例课的独立作答、到期复测与下一步建议](desktop/docs/profile-overview.png)

每门课的基础、目标和讲解偏好都能自行修改。画像只汇总本机可核对的记录，阅读进度与独立解题分开计算。查看画像无需密钥，不发送课程内容。

## 从一份课件开始

把同一门课的 PDF 和 PPTX 拖进「创建学科老师」。读论文可以选「论文速览」，只看研究问题、方法与局限。复习课件可以选「逐点学习」，让老师一次只讲一个知识点。每门课分别保存你的学习目标、讲解偏好和作答记录。

**第 1 讲的「条件概率」和第 15 讲的 Conditional Probability 是同一个考点吗？** 建课后点「保存并查看知识体系」，用任一种语言搜索，逐条对照原文和页码。点「讲这一点」即可从对应课件开始。需要按目标备课时，确认发送原页文字，核对 AI 草稿。你能在「全课网络」查看先修与作答状态，再让班主任按考试日期和空档制定学习计划。[查看操作与验收](docs/course-wiki.md)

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
