# Mentor-dots 桌面端使用与开发

[项目首页](../README.md) · [安装与启动](../INSTALL.md) · [可选云服务](../INSTALL.md#可选云服务) · [打包与自检](#打包与自检)

从 `desktop.py` 启动后，主窗口显示老师列表和会话。班主任负责全科时间，学科老师负责每门课的讲解与复测。「材料与学习空间」可以按页读课件、调整单份材料的任务或进入交互实验。

## 体验与升级

- 新用户在空白主页选择「先试一道题」。也可用 `Mentor-dots.exe --sample`。两门演示课程使用独立的临时档案和模拟日期。正式会话、每科草稿与实验记录保存在本机。关闭示例会结束体验，正式主窗口关闭后仍保留托盘。
- [升级与回退](../docs/upgrade.md)　旧的未确认安排会作废。正式升级前请完全退出并备份。
- [产品决策与分轮成绩](../docs/decision.md)　另见[错因追问实验](../docs/model/README.md)和[独立试用说明](../docs/trial/README.md)。

## 建课与学习目标

点左上角铅笔「创建学科老师」，一次拖入同一门课的多份 PPTX 或 PDF。可自定老师称呼、头像和学习目标。以后收到新课件，在原会话点「课件与跟课 → 追加材料」即可。

| 学习目标 | 适用场景 | 学习安排 |
| --- | --- | --- |
| 逐点学习 | 一学期的教学课件 | 按页梳理定义、公式、图表和例题 |
| 论文速览 | 组会前读一篇论文 | 关注研究问题、方法、证据与局限，了解公式的用途 |
| 考前自测 | 已经听过一遍的内容 | 先独立回忆，再回原页核对 |
| 自定义 | 只想复习部分内容 | 写下想解决的问题。本地规划会先匹配关键词，未匹配时保留全部材料 |

想先处理扫描件、旧版 PPT 或为不同材料分别设置目标，可从班主任的「学习安排 → 打开材料库」导入，再在建课时选「关联已有材料」。在材料库中只调整开始日期或每日时长会保留进度，**更换目标会重建任务并清除该材料的勾选记录**。

![材料库内的一份课件、学习目标与每日任务](docs/library.png)

## 整理一学期的中英课件

1. 建课时一次拖入多份材料，按文件名中的数字排序后仍可上下调整。重复文件会跳过，失败项可以单独重试。设置学习节点后点「保存并查看知识体系」，以后也可以在学科会话的「课件与跟课」中打开「课程知识体系」。
2. 在搜索框输入「条件概率」或 `Conditional Probability`。本地索引匹配已有词表和课件里写明的中英别名，保留有歧义的缩写。每个考点可以核对出处、打开原页或「讲这一点」。先修关系需要课件原文支持。课件中出现过的知识点不会自动记为已掌握。
3. 单门课索引最多 1,500 个知识点和 6,000 条引用。达到上限会提示，原文件保留。若要压缩重复内容，可在「考试节点」中启用「合并排课中跨讲重复的纯文字页」。仅对逐点学习中正文和任务相同的跨文件 PPTX 页生效，保留原页、勾选记录和复测。
4. 需要中文短释时，配置 [DeepSeek](../INSTALL.md#可选云服务)，点「预览 AI 校订」。默认一批，也可选最多四批或全部未补充短释的知识点。确认后按批执行。每批最多 14 个知识点，由同一模型在两段独立对话中提出建议、复核建议，本机再检查引用与先修关系。可以停止，之前保存的批次保留，再次预览后继续。追加材料会重核引用。「重建」会清空本课的 AI 校订。
5. 查看班主任的调课方案时，可以核对各科分配。确认后在「学习计划 → 老师回执」查看新增、调整、移出任务的数量。跨科切换时，各科分别保留 15 分钟的待澄清问题。详见[协作原理与验收](../docs/bot-collaboration.md)。

**扫描件与混合页面**　优先读取文本层，再尝试 Windows 本机 OCR。每个文件最多尝试 24 个候选页，时间预算约 20 秒，优先补缺字页。PPTX 每页只识别最主要的一张候选图片。未识别的页保留原编号并提示，不从空白页出题。请对照原图检查公式、数字和裁切的单词。复杂排版可另选 MinerU，须上传原文件。旧版 `.ppt` 可先另存为 `.pptx`。

## 跟老师学习

1. 打开「引导学习 → 学习档案」，填入这门课的基础、目标和讲解偏好。发「继续」推进一个小点，发「看不懂」回到当前内容。需要开放式问答时可单次授权 DeepSeek。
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

## 让班主任安排复习

- **设置节点**　在每门课的「引导学习 → 考试节点」填写考试时间、首轮完成日期，选择纳入排课的材料。
- **排第一张课表**　在班主任的「学习安排 → 安排全科时间」设置每天的空档，也可以单独指定某天休息。班主任会列出考试节点前或未来 90 天内排不下的时长。
- **调整今天的时间**　发「今晚只有半小时」，打开「对比并确认」查看变化。可以选「确认调整」「换个方案」或「保留原计划」。在「学习安排 → 查看已确认课表」检查最终安排。

## 桌面操作

| 操作 | 入口 |
| --- | --- |
| 搜索老师、课程、材料名和最近消息 | 主窗口按 `Ctrl + K` |
| 从其他软件打开私聊小窗 | 默认按 `Ctrl + Alt + M`，也可点通知或右键托盘图标选择「老师私聊」 |
| 返回主窗口或退出 | 双击托盘图标返回。右键选择「完全退出」停止后台进程 |
| 更改热键和提醒 | 在「我的空间」查看实际快捷键、静默时段与通知上限。默认 22:00 至次日 08:00 静默，每天最多 3 次系统通知 |
| 暂停打扰 | 在会话右上角的「更多」中选择「静音这位老师」「今天别催」，或让学科老师 20 分钟后再提醒 |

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

`Mentor-dots.spec` 从当前目录的 `.venv` 收集 Windows 运行组件。构建完成后，日常使用可直接运行 `dist\私聊版\Mentor-dots.exe`。

```powershell
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --distpath dist/私聊版 --workpath build/visual Mentor-dots.spec
Start-Process -FilePath ".\dist\私聊版\Mentor-dots.exe" -ArgumentList "--verify" -WindowStyle Hidden -Wait
Get-Content -LiteralPath (Join-Path $env:TEMP "Mentor-dots-check.json") -Encoding UTF8 -Raw | ConvertFrom-Json
```

`--verify` 使用临时学习档案，自检后退出。结果数组前六项依次检查打包状态、中文 OCR、主窗口、私聊小窗、学习空间和托盘，正常时均为 `true`。后面是热键注册结果。若两组默认快捷键都被占用，自检会在临时档案中再试 `Ctrl + Alt + J`，不会修改日常设置。

## 成品验收

在桌面目录用 Windows PowerShell 运行以下命令。全部使用临时档案。设备检查会发出一条本机测试通知，录屏仅抓取自编示例应用的 WebView2 内容。每次运行请读取本次新生成的报告。热键检查向自身的消息循环发送 Windows 消息，不模拟用户物理按键。

```powershell
$exe = (Resolve-Path '.\dist\私聊版\Mentor-dots.exe').Path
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

## 代码导航

| 模块 | 职责 |
| --- | --- |
| `desktop.py`、`school.py` | 窗口、托盘、老师会话、提醒和课表 |
| `teaching.py`、`mentor.py`、`quizbank.py`、`drills.py` | 学习档案、练习、提示和掌握证据 |
| `campus.*`、`identity.*`、`dialogs.js`、`learning.js` | 主窗口、私聊小窗、头像与交互题卡 |
| `app.py`、`materials.py`、`library.html`、`index.html` | 材料库、学习规划、交互实验和模型调用 |
| `course_graph.py`、`syllabus.py`、`syllabus.js` | 双语索引、分批校订、来源查看和排课回执界面 |
| `document_ocr.py`、`materials.py` | 本地 OCR、页面合并和缺页提示 |
| `faculty.py`、`school.py` | 学科任务排序、跨科排课方案和回执 |
| `follow.py` | 用户授权的窗口跟课 |

沿用仓库的 [MIT 许可证](../LICENSE)。另见 [MentorSkill 许可](MentorSkill-LICENSE) 和 [Lucide 图标许可](Lucide-LICENSE)。
