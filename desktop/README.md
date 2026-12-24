# Mentor-dots 桌面端使用与开发

[项目首页](../README.md) · [安装与启动](../INSTALL.md) · [可选云服务](../INSTALL.md#可选云服务) · [打包与自检](#打包与自检)

从 `desktop.py` 启动后，主窗口显示 Mentor 和各门课的 Dot。Mentor 协调各科时间，Dot 负责本课的讲解与复测。「材料与学习空间」可以按页读课件、调整单份材料的任务或进入交互实验。

## 体验与升级

- 首次打开时，点「导入课件」或把同一门课的 PDF、PPTX 拖到欢迎页。已有课件可以从「打开已有材料」进入。会话、每科草稿与实验记录保存在本机。关闭主窗口后仍保留托盘。
- [升级与回退](../docs/upgrade.md)　旧的未确认安排会作废。正式升级前请完全退出并备份。
- [产品决策与分轮成绩](../docs/decision.md)　另见[错因追问实验](../docs/model/README.md)和[独立试用说明](../docs/trial/README.md)。

## 建课与学习目标

点左上角铅笔「新建课程」，一次拖入同一门课的多份 PPTX 或 PDF。可自定Dot 称呼、头像和学习目标。以后收到新课件，在原会话点「课件与跟课 → 追加材料」即可。

| 学习目标 | 适用场景 | 学习安排 |
| --- | --- | --- |
| 逐点学习 | 一学期的教学课件 | 按页梳理定义、公式、图表和例题 |
| 论文速览 | 组会前读一篇论文 | 关注研究问题、方法、证据与局限，了解公式的用途 |
| 考前自测 | 已经听过一遍的内容 | 先独立回忆，再回原页核对 |
| 自定义 | 只想复习部分内容 | 写下想解决的问题。本地规划会先匹配关键词，未匹配时保留全部材料 |

想先处理扫描件、旧版 PPT 或为不同材料分别设置目标，可从 Mentor 的「学习安排 → 打开材料库」导入，再在建课时选「关联已有材料」。在材料库中只调整开始日期或每日时长会保留进度，**更换目标会重建任务并清除该材料的勾选记录**。

![材料库内的一份课件、学习目标与每日任务](docs/library.png)

## 一次上传，后台备课

拖入同一门课的 PDF 或 PPTX，考试时间选填。点击「上传并制定学习计划」进入课程 Dot 的对话。课程名称、称呼和学习目标收在「更多选项」里。本次所选课件正文会分批发送至提示中的模型服务，调用可能计费。上传后无需编辑提示词或确认解析草稿，Dot 会展示下一步和建议用时。可直接开始，确认课表后再按时提醒。

备课时，Dot 按行号取回课件原文，跨行的句子分别保留每行出处，再独立复核。个别片段的格式或引用无效时，自动备课只重试出错的环节，每个片段至多额外请求一次。独立复核否决的知识点不会自动改判。部分片段未通过时，展开学习计划里的提示可查看原因和页码。

开始学习时，系统按照进度选取课件，消息下标为「讲解依据」。只有从阅读器把某页附给本轮消息时，才显示「你引用的课件」。引用整页不会替你指定其中某句话。

## 对话中的公开检索

可以直接问「某位作者最近发了什么」「找几篇关于图像压缩的论文」「GitHub 有哪些开源项目」，或从「＋ → 联网检索」输入公开问题。正文中的编号和下方的来源都可以点开。社交动态依赖公开索引，可能有延迟，不会登录你的社交账号。

Pi 可以在自由对话里选择加载 search Skill。明确的检索请求会直接进入检索上下文。这个上下文只使用当前问题、时间和至多三轮连续的公开检索问答。普通学习对话里的课程和画像仍按原有规则发给你选择的模型，检索工具不会自动拿到这些记录。没有附件或课件引用时才开放搜索。要禁用当轮搜索，可以在消息中注明「不要联网」。

| 工具 | 数据源与用途 |
| --- | --- |
| web_search_exa | [Exa MCP](https://github.com/exa-labs/exa-mcp-server) 搜索网页和公开动态，超时、受限或结果不可用时尝试 Bing 的公开 RSS 索引。两个来源都不可用时停止本轮网页搜索 |
| web_fetch_exa | 通过 Exa 读取本轮结果编号对应的网页，核对正文和日期。切换索引后由 [Jina Reader](https://github.com/jina-ai/reader) 读取该网址 |
| search_papers | [arXiv API](https://info.arxiv.org/help/api/user-manual.html) 搜索论文题名、作者和摘要，支持按提交日期排序 |
| search_github | [GitHub 仓库搜索](https://docs.github.com/en/rest/search/search#search-repositories) 返回仓库、简介、星数和最近推送时间 |

内置 [Exa 搜索 Skill](../skills/search/SKILL.md) 来自 [exa-mcp-server 54f2e2d](https://github.com/exa-labs/exa-mcp-server/tree/54f2e2d196b21b4cfc6d6464aed220cdb7b16752/skills/search)，保留[原始许可](../skills/search/LICENSE)。Pi 通过私有管道发现本轮的只读工具，检索上下文没有修改日程、画像或文件的工具。工具结果正文不单独存档，本机保留回答、工具记录与来源索引。

在 desktop 目录运行 `python -m unittest test_research test_preparation_agent` 检查检索与备课隔离。装有 Playwright 及 Chromium 时运行 `python smoke_research.py` 检查菜单、引用链接和窄窗口。这两组测试都用临时学习档案与模拟服务。

## 需要人工校读或调整时

1. 一次拖入同科的多份 PPTX、PDF，检查讲次、考试日期、首轮完成日期和学习目标。点「保存并查看课程本体」可从本地候选开始。之前已有的课程从「课件与跟课 → 课程本体」进入。
2. 点「手动备课」或「重新备课」先核对异常页。缺字、乱码和空页排在常见数学符号前面。可手动修正，或逐张确认发送给百炼。PDF 处理整页，PPTX 仅补充该页最大嵌入图。核对数字、正负号和上下标再采用。转写随 Wiki 发布，原件保留。
3. 填写本轮目标，例如“能把例题独立建模，定理只需解释含义”。预览中可以逐批检查即将发送的文字。排课时排除或暂停的课件仍在本门课的备课范围内。确认后由 [DeepSeek 或百炼](../INSTALL.md#可选云服务) 从连续原页提取章节、概念和可检验目标。然后在全课范围合并同义项，独立复核并在本机检查引用。草稿仅在当前窗口保留，连续闲置一小时后失效。中断可重试当前阶段，关闭会放弃草稿。
4. 在草稿修改标题、目标和解释，或移除错误条目。原文明示的先修要有证据。教学建议默认不采纳，可以逐项勾选，也可以自行指定顺序。点「确认采用」更新课程本体。追加材料保留已确认内容，重新备课可纳入新讲次。「恢复本地索引」将移除备课稿与校读文字。
5. 在「概念关系图」查看先修和后续概念。「查看课件出处」打开引用原页，「查看作答证据」打开这一概念的学习画像。Dot 会提示先补哪个概念或做哪道到期复测题。阅读进度、模型判断和自报理解都不能代替独立作答。
6. 点「安排学习时间」，任务会沿用预计时长和标识，并带上概念、目标和已确认的先修约束。Mentor 根据各科节点与空档试排，确认后生效。Wiki 修改只会作废待确认方案，原课表不动。复测和手动调整的任务分别保留。跨讲重复纯文字页可在学习节点中选择是否合并。详见[跨课程协作](../docs/bot-collaboration.md)。
7. 单门课支持最多 1,500 个知识点、6,000 处引用和 256 个备课批次。超出时请分课。仅需给本地候选加短释时，可用「逐条校订」。已发布 Wiki 可在本机编辑，无需再调用模型。

详见[从 Mentor Skill 到桌面端的教学流程与验收](../docs/course-wiki.md)。

**扫描件与混合页面**　优先读取文本层，再尝试 Windows 本机 OCR。每个文件最多尝试 24 个候选页，时间预算约 20 秒，优先补缺字页。PPTX 每页只识别最主要的一张候选图片。未识别的页保留原编号并提示，不从空白页出题。请对照原图检查公式、数字和裁切的单词。复杂排版可另选 MinerU，须上传原文件。旧版 `.ppt` 可先另存为 `.pptx`。

## 学习画像与模型设置

- 左侧「学习画像」按当前有效作答汇总在学课程。点击「从作答看学习情况」中的知识点可打开相应证据。单科页支持编辑偏好、查找知识点、核对最近六条记录、跳回原页或换题验证。换题不自动调整课表。
- 当前等级达到 M3 至 M5 计入独立验证，M5 同时计入间隔复测通过。专项与课内分开计算。只有原文回忆、缺少有效出处或已删除的作答不能证明独立掌握。未索引的旧课可打开「课程本体」建立索引。
- 左下角「模型设置」管理 DeepSeek 与百炼的密钥、启用状态和模型名称。详见[可选云服务](../INSTALL.md#可选云服务)。从学科进入的黄金分割法实验保持本地判题。

![从运筹学知识点回看答案、原页和复测时间](docs/profile-point.png)

## 跟课程 Dot 学习

1. 打开「引导学习 → 学习档案」，填入这门课的基础、目标和讲解偏好。点「继续」推进一个知识点，点「换个例子」留在当前知识点。在「模型设置」连接模型后，各科 Dot 就能接续各自的对话。详见[消息和学习档案如何流转](../docs/teacher-runtime.md)。
2. 点「小测」按当前课件出题，或选相关系数、负数比较、无偏样本方差、链式法则、条件概率等专项练习。可以逐级请求提示，暂放题目，或换一道题验证。
3. 从「学习记录」查看每次作答。打开「引导学习 → 知识点与复习」，找出待答题和到期复测。读过一页、勾选完成或说「我懂了」都不会直接记为独立通过。

| 掌握等级 | 记录依据 |
| --- | --- |
| M0 待验证、M1 已讲或需订正 | 还没有独立通过的证据 |
| M2 辅助完成 | 借助提示完成题目，仍需换题验证 |
| M3 独立通过 | 不依赖提示做对题目 |
| M4 迁移通过、M5 间隔复测通过 | 在变式或间隔复测中再次独立完成 |

普通课件的原文填空只验证回忆。专项练习单独计分。学习黄金分割法时，关联对应课件页后可从「小测」打开交互实验，自己选择保留哪一段区间，结果会记入该课程的学习记录。

![黄金分割法实验，观察区间并作出选择](docs/lab.png)

## 让 Mentor 安排复习

- **设置节点**　在每门课的「引导学习 → 考试节点」填写考试时间、首轮完成日期，选择纳入排课的材料。
- **排第一张课表**　在 Mentor 的「学习安排 → 安排全科时间」设置每天的空档，也可以单独指定某天休息。Mentor 会列出考试节点前或未来 90 天内排不下的时长。
- **调整今天的时间**　发「今晚只有半小时」，打开「对比并确认」查看变化。可以选「确认调整」「换个方案」或「保留原计划」。在「学习安排 → 查看已确认课表」检查最终安排。

## 桌面操作

| 操作 | 入口 |
| --- | --- |
| 搜索会话、课程、材料名和最近消息 | 主窗口按 `Ctrl + K` |
| 从其他软件打开私聊小窗 | 默认按 `Ctrl + Alt + M`，也可点通知或右键托盘图标选择「学习对话」 |
| 返回主窗口或退出 | 双击托盘图标返回。右键选择「完全退出」停止后台进程 |
| 更改热键和提醒 | 在「我的空间」查看实际快捷键、静默时段与通知上限。默认 22:00 至次日 08:00 静默，每天最多 3 次系统通知 |
| 暂停打扰 | 在会话右上角的「更多」中选择「静音此会话」「今天别催」，或让 Dot 20 分钟后再提醒 |

**跟课授权**　在学科私聊中选「引导学习 → 跟我看窗口」，关联材料并选择一个 PowerPoint 或 WPS 演示窗口。应用在本机通过 OCR 匹配页码，不保存窗口画面，也不把画面发给模型。可从会话顶部暂停或停止跟课。窗口标题改变后需要重新授权。

## 开发与测试

按[安装指南](../INSTALL.md)在 `desktop` 下创建 `.venv` 并安装依赖。以下命令均在该目录的 PowerShell 中运行。

```powershell
.\.venv\Scripts\python.exe -m unittest
.\.venv\Scripts\python.exe smoke_school.py
.\.venv\Scripts\python.exe -B test_document_edges.py --live
.\.venv\Scripts\python.exe -B smoke_syllabus.py (Join-Path 'build' ([guid]::NewGuid().ToString()))
```

集成测试需要可交互的 Windows 桌面。它在临时档案中生成示例 PPTX，测试私聊、作答、排课、阅读和实验等操作，截图保存在 `build\ui`。不需要云服务密钥。`--live` 使用本机 OCR 处理自编的混合 PDF 和图片课件。`smoke_syllabus.py` 在真实窗口中用模拟模型回复检查校订、停止与回显，输出目录须为新路径。

## 打包与自检

`Mentor-dots.spec` 从当前目录的 `.venv` 收集 Windows 组件，同时打包 OpenMausBot 的本机入口和 MCP 转发程序。先按[安装说明](../INSTALL.md)安装 Node.js 和运行环境。分发时将安装脚本与版本文件放在 EXE 旁的 `scripts` 目录。

```powershell
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --distpath dist/Mentor-dots --workpath build/windows Mentor-dots.spec
New-Item -ItemType Directory -Force -Path '.\dist\Mentor-dots\scripts' | Out-Null
Copy-Item -LiteralPath '..\scripts\install-openmausbot.ps1','..\scripts\openmausbot-revision.txt' -Destination '.\dist\Mentor-dots\scripts'
Start-Process -FilePath ".\dist\Mentor-dots\Mentor-dots.exe" -ArgumentList "--verify" -WindowStyle Hidden -Wait
Get-Content -LiteralPath (Join-Path $env:TEMP "Mentor-dots-check.json") -Encoding UTF8 -Raw | ConvertFrom-Json
```

`--verify` 使用临时学习档案，自检后退出。结果数组前六项依次检查打包状态、中文 OCR、主窗口、私聊小窗、学习空间和托盘，正常时均为 `true`。后面是热键注册结果。若两组默认快捷键都被占用，自检会在临时档案中再试 `Ctrl + Alt + J`，不会修改日常设置。

## 成品验收

在桌面目录用 Windows PowerShell 运行以下命令。全部使用临时档案。设备检查会发出一条本机测试通知，录屏仅抓取自编示例应用的 WebView2 内容。每次运行请读取本次新生成的报告。热键检查向自身的消息循环发送 Windows 消息，不模拟用户物理按键。

```powershell
$exe = (Resolve-Path '.\dist\Mentor-dots\Mentor-dots.exe').Path
foreach ($mode in 'courses','import','demo','device','record') {
    $start = Get-Date
    $p = Start-Process -FilePath $exe -ArgumentList "--check-$mode" -WindowStyle Hidden -Wait -PassThru
    $evidence = Get-ChildItem -LiteralPath $env:TEMP -Filter "Mentor-dots-$mode-*" -Directory |
        Where-Object { $_.LastWriteTime -ge $start } | Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if ($p.ExitCode -ne 0 -or !$evidence) { throw "检查失败 $mode" }
    $report = Get-Content -Raw -Encoding utf8 -LiteralPath (Join-Path $evidence.FullName 'report.json') | ConvertFrom-Json
    if (!$report.ok) { throw $report.error }
    $evidence.FullName
}
```

## 画像与服务切换回归

在桌面目录执行 `.\.venv\Scripts\python.exe -B smoke_workspace.py`，或运行打包程序并附加 `--check-workspace`。新建的 `%TEMP%\Mentor-workspace-*` 目录包含报告和界面截图。测试创建临时档案、两门自编课程和两组测试密钥，模拟推理响应，不连接真实模型。

## 代码导航

| 模块 | 职责 |
| --- | --- |
| `desktop.py`、`school.py` | 窗口、托盘、学习会话、提醒和课表 |
| `teaching.py`、`mentor.py`、`quizbank.py`、`drills.py` | 学习档案、练习、提示和掌握证据 |
| `campus.*`、`identity.*`、`dialogs.js`、`learning.js` | 主窗口、私聊小窗、头像与交互题卡 |
| `workspace.js`、`workspace.css`、`portrait.py`、`model_settings.py` | 学习画像、作答证据、服务选择和密钥保存 |
| `app.py`、`materials.py`、`library.html`、`index.html` | 材料库、学习规划、交互实验和模型调用 |
| `course_graph.py`、`syllabus.py`、`syllabus.js` | 双语索引、分批校订、来源查看和排课回执界面 |
| `preparation.py`、`preparation.js`、`wiki_append.py` | 单次上传、对话内备课进度、本地增量合并和调度 |
| `course_author.py`、`course_builder.py`、`page_review.py` | 原页复核、备课授权、跨讲整合与发布 |
| `study_route.py`、`builder.js`、`builder.css` | 先修顺序、学习建议、全课网络与草稿编辑 |
| `document_ocr.py`、`materials.py` | 本地 OCR、页面合并和缺页提示 |
| `faculty.py`、`school.py` | 学科任务排序、跨科排课方案和回执 |
| `follow.py` | 用户授权的窗口跟课 |

沿用仓库的 [MIT 许可证](../LICENSE)。另见 [MentorSkill 许可](MentorSkill-LICENSE) 和 [Lucide 图标许可](Lucide-LICENSE)。
