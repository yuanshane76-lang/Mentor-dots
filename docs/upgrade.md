# 升级与回退

## 正式档案

1. 在托盘菜单选择「完全退出」。关闭所有使用同一份档案的旧版或新版进程。
2. 在资源管理器地址栏打开 `%LOCALAPPDATA%`，将整个 `MentorStudio` 文件夹复制到仅本人可访问的备份位置。核对目录大小和文件数。保留能打开这份快照的旧版应用。
3. 运行新版，检查课程、材料、作答记录、待答题和已确认课表。旧版生成的**未确认排课方案会失效**，班主任会提示重新生成。对比新方案后再确认。
4. 若需回退，先完全退出新版。单独备份新版档案，将当前 `MentorStudio` 文件夹改名留存。把升级前的整个备份复制回原位置，确认路径为 `%LOCALAPPDATA%\MentorStudio`，再启动旧版。请勿把两份数据库叠加复制。

回退会回到备份时刻，升级后新做的练习和修改的计划只保留在新版档案中。目录内包含材料副本和学习记录，不要将它加入源码、试用包或公开反馈。

## 开发者演练

在当前源码的 `desktop` 目录打开 PowerShell。按[安装指南](../INSTALL.md)准备本地环境。以下步骤需要 Git 历史中存在[旧版 dd64397](https://github.com/yuanshane76-lang/Mentor-dots/commit/dd6439783a072fb0565e9b7f21bf48aaea07ad65)。

```powershell
$old = Join-Path $env:TEMP ("mentor-baseline-" + [guid]::NewGuid().ToString("N"))
git worktree add --detach $old dd6439783a072fb0565e9b7f21bf48aaea07ad65
$report = Join-Path $PWD ("build\upgrade-" + [guid]::NewGuid().ToString("N"))
.\.venv\Scripts\python.exe -B migration_check.py --baseline (Join-Path $old "desktop") --out $report
Get-Content -LiteralPath (Join-Path $report "report.json") -Encoding UTF8
git worktree remove $old
```

有现成旧版工作树时，可直接把其 `desktop` 路径传给 `--baseline`。使用新建的输出目录，保留每轮结果。演练不接受用户档案路径。脚本通过不同 Python 进程载入两个版本的桌面后端，临时生成自编课件、数据库和模拟时钟，关闭进程后复制快照。

| 环节 | 检查内容 |
| --- | --- |
| 旧版准备 | 两份 PPTX、两条作答、8 项已确认任务、45 分钟未确认计划。条件概率题已答错，散点图迁移题暂放。 |
| 新版两次冷启动 | 课程、材料内容、目标、学科会话、作答证据、当前题、暂放题、已确认时间和历史不变。失效草案有提示，旧确认请求被拒绝。 |
| 新版续学 | 从原题核对 1/2 和 17/32，修正为 3/17 后记录辅助完成，次日复测。恢复暂放的散点图迁移题，只选 B 保持 M3，补充正确理由后达到 M4。 |
| 新版重开 | 新建 35 分钟草案，保留已确认计划。未发送的文字只保存在对应学科。 |
| 从快照回退 | 将备份复制至另一空目录，核对每个文件的 SHA-256。用原版读取后，完整对比课程、题目、作答记录、计划和 45 分钟草案。 |

`report.json` 只在全部断言成功后生成。演练覆盖桌面服务层的合成档案，以及旧版有完整记录的正常数据库。损坏文件、所有历史版本和用户日常档案的兼容性仍需另行验证。
