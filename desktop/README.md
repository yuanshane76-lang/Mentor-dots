# Mentor-dots

一个运行在 Windows 上的学习助手。把同一门课的课件交给一位学科老师，每次打开私聊都能接着学。班主任根据各科考试节点和可用时间拟定课表，等你确认后再调整。

![学科私聊中的散点图小测](docs/teacher-plots.png)

## 在本机运行

需要 Windows x64、Python 3.13 和 Microsoft Edge WebView2。要用窗口跟课，还需要安装 Windows 中文 OCR 语言包。

在仓库根目录打开 PowerShell，运行以下命令。

```powershell
Set-Location desktop
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe desktop.py
```

关闭主窗口后，Mentor-dots 会留在系统托盘。右键托盘图标可完全退出。按 Ctrl + Alt + M 打开私聊小窗，热键被占用时尝试 Ctrl + Alt + Shift + M。在「我的空间」可以查看实际热键、设置静默时段和提醒上限。

## 第一次使用

1. **建课**　在左上角点铅笔，导入同一门课的 PDF 或 PPTX。可选择逐点学习、论文速览、考前自测或自定义目标。点顶部老师名字，编辑称呼、头像、学习偏好和考试日期。
2. **开始学习**　发送「继续」或「看不懂」。从「小测」选择「相关系数 · 看图判断」体验上图的题卡。图表由本机生成，答案从散点数据复算。答错可以请求提示、暂放、重试或换题。
3. **查看证据**　展开「学习记录」，检查哪些题独立答对、哪些借助了提示。阅读、勾选完成和自评「我懂了」不能直接升级掌握等级。普通课件的原文填空只验证回忆。
4. **安排复习**　告诉老师「今晚只有半小时」。班主任会展示建议，点「对比并确认」查看变化。可以换方案或保留原计划。确认调整后，已有任务时间变化的学科老师会在会话中同步。
5. **随时回来**　Ctrl + K 搜索课程、老师、材料名或最近消息。点「材料与学习空间」调整任务、按页阅读或进入黄金分割法交互实验。

| 学习记录 | 计划确认 |
| --- | --- |
| ![学习记录与作答证据](docs/teacher-records.png) | ![班主任的调整建议](docs/teachers-plan.png) |
| **材料与进度** | **交互实验** |
| ![课件规划](docs/library.png) | ![黄金分割法交互实验](docs/lab.png) |

截图来自隔离测试使用的示例课件。

## 本机数据与可选服务

- **离线使用**　课件解析、本地练习、判题、排课和规则提醒都可以在本机完成。课程、材料副本、聊天和作答记录保存在 `%LOCALAPPDATA%\MentorStudio`。卸载或迁移前请先备份该目录。
- **DeepSeek**　启动前可通过环境变量 `DEEPSEEK_API_KEY` 或 `DSKEY` 启用。老师私聊会预览本次要发出的学习上下文，确认后才发送。材料页问答、计划细化和交互实验有单独的调用方式。开启模型后，交互实验作答或追问可能触发多次按量计费的请求。
- **MinerU**　扫描件、旧版 PPT 和复杂排版可在材料库选择云解析。选择此方式会上传原文件并使用服务额度。可在导入时输入令牌或设置 `MINERU_API_KEY`。
- **跟课**　授权后只跟进选定的 PowerPoint 或 WPS 演示窗口，在本机识别可见文字、匹配页码。可随时暂停或停止。窗口标题变化需要重新授权。请避免在授权窗口中展示私人信息。

## 测试和打包

在 `desktop` 目录运行以下命令。

```powershell
.\.venv\Scripts\python.exe -m unittest
.\.venv\Scripts\python.exe smoke_school.py
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --distpath dist/私聊版 --workpath build/visual Mentor-dots.spec
```

桌面集成测试需要有交互式 Windows 桌面，会在临时档案中创建示例课件，截图保存到 `build/ui`。打包后运行 `dist/私聊版/Mentor-dots.exe`。增加 `--verify` 参数可以自检三个窗口、托盘、OCR 和热键，检查结果写入 `%TEMP%\Mentor-dots-check.json`。

## 代码导航

| 模块 | 职责 |
| --- | --- |
| `desktop.py`、`school.py` | 窗口、托盘、老师会话、提醒和课表 |
| `teaching.py`、`mentor.py`、`quizbank.py`、`drills.py` | 学习档案、练习、提示和掌握证据 |
| `campus.*`、`identity.*`、`dialogs.js`、`learning.js` | 主窗口、私聊小窗、头像与交互题卡 |
| `app.py`、`materials.py`、`library.html`、`index.html` | 材料库、学习规划、交互实验和模型调用 |
| `follow.py` | 用户授权的窗口跟课 |

沿用仓库的 [MIT 许可证](../LICENSE)。另见 [MentorSkill 许可](MentorSkill-LICENSE) 和 [Lucide 图标许可](Lucide-LICENSE)。
