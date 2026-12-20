# 在 Windows 上安装 Mentor-dots

[返回项目首页](README.md) · [桌面端使用与打包](desktop/README.md) · [单独安装教学 Skill](SKILL.md#1-installation)

如果已经收到 Windows 试用包，可直接运行 `Mentor-dots.exe`，也可用 `Mentor-dots.exe --sample` 启动隔离示例。正式档案请先参考[升级与回退](docs/upgrade.md)。下文说明源码启动。首次安装需要联网下载依赖，之后可以离线导入课件、做内置练习和安排复习。无需安装 Ollama，也无需先配置模型。

## 1. 准备环境

| 组件 | 用途 |
| --- | --- |
| Windows x64 | 运行桌面窗口、系统托盘和全局快捷键 |
| [Python 3.13 x64](https://www.python.org/downloads/windows/) | 创建本地环境。安装时勾选将 Python 加入 PATH 的选项 |
| [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/) | 显示私聊、题卡和学习空间。如果系统已安装可跳过 |
| Windows 中文 OCR 语言包 | 用于窗口跟课和本机识别中英混排的扫描页。没有语言包仍可读取文本层 |

在 PowerShell 中检查 Python。本文的启动和打包步骤在 Python 3.13.5 x64 上验证过。

```powershell
python -c "import sys, struct; print(sys.version.split()[0], struct.calcsize('P') * 8)"
```

应看到 `3.13.x 64`。如果电脑上有多个 Python 版本，且已安装 Python 启动器，可以把检查命令和下文创建环境命令中的 `python` 换成 `py -3.13`。

## 2. 获取源码

以下两种方式任选一种，最后都在含有 `desktop.py` 和 `requirements.txt` 的 `desktop` 目录中运行命令。

**下载 ZIP**　解压收到的对应版本源码到可写目录。打开解压后的 `desktop` 文件夹，在资源管理器地址栏输入 `powershell` 并按回车。

**使用 Git**　以下命令获取公开分支。若本地试用版尚未发布，请使用配套源码 ZIP。

```powershell
git clone https://github.com/yuanshane76-lang/Mentor-dots.git
Set-Location .\Mentor-dots\desktop
```

## 3. 安装依赖并启动

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe desktop.py
```

首次启动会打开「我的老师与课程」。从 PowerShell 运行时请保留该窗口。

### 日常使用开发版

安装一次依赖后，双击仓库根目录的 [dev.cmd](dev.cmd) 即可。它使用 `desktop\.venv` 中的 Python 直接运行当前工作树的 `desktop.py`，不需要打包，也不需要另开终端。开发版与发布版沿用同一份本机学习档案。

如果托盘中已有实例，重复启动会唤回它。切换版本或更新代码后，请先在托盘右键「完全退出」，再双击 `dev.cmd` 加载新代码。修改源码后没有自动热更新。

日常迭代通过 Git 提交记录版本。需要分发 EXE 时再按[打包说明](desktop/README.md#打包与自检)构建，产物放在 Git 已忽略的 `desktop/dist/` 中。

## 4. 用自己的课件试一次

1. 在空白主页点「导入课件」，或在左上角点铅笔「创建学科老师」，一次拖入同一门课的 PDF 或 PPTX，核对讲次顺序。每个文件最大 100 MB。
2. 考试时间可以留空。点击「上传并制定教学计划」，直接进入学科老师的对话。课程名自动生成，称呼和目标可在「更多选项」调整。老师会在后台备课，完成后点「开始学习」即可。点「查看课表」可核对、启用班主任的安排。
3. 点「小测 → 相关系数 · 看图判断」试一道内置题。答题后打开「学习记录」查看结果。这是独立的专项练习，任何课程都能打开。
4. 按 `Ctrl + Alt + M` 呼出小窗。关闭主窗口后，托盘图标仍在。右键图标选择「完全退出」才会停止后台提醒。

## 可选云服务

本地学习、画像和复测都可离线使用。要用在线模型，在主窗口左下角选择「模型设置」，或在私聊小窗点「更多 → 模型设置」。

1. 选择 [DeepSeek](https://api-docs.deepseek.com/zh-cn/) 或 [阿里云百炼](https://help.aliyun.com/zh/model-studio/compatibility-of-openai-with-dashscope)。百炼使用北京地域的普通 API Key。选择预设的对话模型，或填写该服务支持的模型 ID。不同模型对 JSON 输出和非流式请求的支持可能不同。
2. 输入密钥并点「保存并启用」。新设置立即生效，保存不发请求。「测试连接」会向选中的模型单独发送一次「请只回复 OK」，可能计费。成功仅代表基础对话可用。更换服务、模型或密钥后，请重新预览再发送。
3. 切换到另一家时，原有密钥独立保留。已有密钥时留空即可沿用。「切换离线」保留配置，「清除密钥」只清除对应服务的本地凭据，并停用其环境变量读取。已发出的请求仍可能计费。
4. 也支持环境变量。DeepSeek 读取 `DEEPSEEK_API_KEY` 或 `DSKEY`，百炼读取 `DASHSCOPE_API_KEY`。首次没有配置文件时，优先使用已有的 DeepSeek 环境变量，其次为百炼。系统变量改动后请重新启动应用，再选「使用环境变量」。

手动填写的密钥由 Windows 当前用户的 DPAPI 保护，存入 `%LOCALAPPDATA%\MentorStudio\model-settings.json`。已有密钥不会回显。请勿分享该文件、整个数据目录或带密钥的截图。换机后可能需要重新输入密钥。示例课不会读取这些配置。

| 功能 | 配置 | 发送内容和费用 |
| --- | --- | --- |
| 学科私聊 | 启用 DeepSeek 或百炼 | 每次先预览，再确认发送。题内的「AI 追问」只发当前题干和本步说明。内容可能包括问题、当前页摘录、学习目标、偏好、最近作答和待复测知识点 |
| 上传并制定教学计划 | 已启用的 DeepSeek 或百炼 | 提交时直接发送本次选中课件的正文、页码及任务要求，复核时包含候选和引文，分批按量计费。追加只处理新增材料。不会自动发送图片、原文件、聊天、作答或考试日期。上传前勾选「仅本地」可关闭本次模型调用 |
| 手动备课 | DeepSeek 或百炼 | 检查每批正文、页码和学习目标后确认发送。跨讲整合与复核还会发送生成的候选、引文和关系。显示请求上限，重试另计。课程内暂停或排课排除的材料也会参与。发布草稿和排课需要分别确认 |
| 单页转写 | 百炼北京地域密钥，启用在线文本模型 | 即使文字由 DeepSeek 处理，图片也仅在确认后交给百炼 `qwen3-vl-plus`。一次发送预览中的一张页图和固定指令。只有点击采用的文字才会进入后续正文预览 |
| 逐条校订 | DeepSeek 或百炼 | 先预览、再单次授权。每批最多 14 个知识点，最多两次按量计费请求。发送编号、术语、别名和所示原文片段，复核时还会发送首轮建议。停止后已发出的请求仍可能计费 |
| 材料问答、计划细化和交互实验 | 同上 | 这些入口单独调用模型，可能发送材料摘录、任务或答题内容。实验开启模型后，答题、换题或追问可能产生多次按量计费的请求 |
| MinerU 云解析 | 在本次导入时输入令牌，或设置 `MINERU_API_KEY` | 在「材料与学习空间」选择云解析会上传**原文件**并消耗服务额度，适用于扫描件、复杂版面和旧版 `.ppt` |

如果材料不适合上传，请使用本地解析。旧版 `.ppt` 可以先在 PowerPoint 或 WPS 中另存为 `.pptx`。

## 备份与更新

课程、材料副本、聊天、学习档案和作答记录默认保存在 `%LOCALAPPDATA%\MentorStudio`。可以把该路径粘贴到资源管理器地址栏。目录沿用了早期版本的名称，更新应用时请保留它。

1. 右键托盘图标选择「完全退出」，把整个 `MentorStudio` 目录复制到备份位置。
2. ZIP 用户将新版本解压到新文件夹，在新的 `desktop` 目录重复第 3 步。Git 用户可在原仓库运行 `git pull --ff-only`，再到 `desktop` 目录重新安装依赖并启动。
3. 用同一个 Windows 账户启动，确认原课程和记录仍在。迁移到另一台电脑时，先退出应用，再将备份放到新账户的同一路径，注意保留目标电脑上已有的档案。

## 常见问题

| 遇到的情况 | 处理方式 |
| --- | --- |
| 找不到 `python`，或运行后打开 Microsoft Store | 安装 64 位 Python 3.13 并加入 PATH，重新打开 PowerShell。也可用已安装的 `py -3.13` |
| 找不到 `requirements.txt` 或 `desktop.py` | 用 `Get-Location` 确认当前目录是解压后的 `desktop`，并确认文件已完整解压 |
| 提示旧版 Mentor 正在使用学习档案 | 从旧版托盘菜单选择「完全退出」，再启动 Mentor-dots |
| 窗口空白或创建失败 | 检查 WebView2 Runtime 是否已安装。保留终端中的报错以便定位 |
| 默认快捷键无响应 | 在「我的空间」查看实际快捷键。默认组合被占用时会尝试 `Ctrl + Alt + Shift + M`，仍有冲突可手动换键 |
| 没收到通知 | 检查托盘进程、静默时段、每日通知上限和老师的静音设置。完全退出或关机时不会提醒 |
| 课件无法跟随翻页 | 使用独立的 PowerPoint 或 WPS 演示窗口，检查中文 OCR 语言包和关联材料。窗口标题变化后需重新授权 |


## Pi 学科老师

在线讲解需要 Node.js 20 或更新版本。开发前在仓库根目录运行
`npm ci --prefix desktop/tutor-agent`。制作 Windows 发行版前执行同一命令，
构建会带上 Pi 模块。运行发行版的电脑仍需能找到 Node.js。

在老师对话里点「开启 AI 讲解」后，Pi 使用当前配置的 DeepSeek 或百炼。关闭在线讲解或模型不可用时，会显示本机提示。
