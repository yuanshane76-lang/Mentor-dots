# 排课和备课协作的早期实现

当前教师会话、教学工具与主动联系请看[教师协作架构](teacher-runtime.md)。本文保留早期实现、参考项目与当时的验证记录。

**学生能查到谁接手、依据和结果。** 排课由各科老师按本地规则上报任务，班主任整合，学生确认后才生效。备课则先在本机整理知识点，经学生授权，可以让同一个模型分别担任学科老师和教研复核员。两条路径分别授权。

## 一次切科就能暴露的问题

在旧版 `822d1e3`，计量老师收到“今天能学半小时还是一小时还不确定”，会追问时长。接下来的两种操作只差一条消息。

| 操作 | 旧版路由结果 |
| --- | --- |
| 在计量课回答“四十分钟” | 转班主任，识别为 40 分钟 |
| 先找运筹老师说“请解释黄金分割法”，再回计量课答“四十分钟” | 计量老师重复追问 |

旧版 `desktop/school.py` 第 160–171 行全校只存一份待澄清上下文，其他学科发言也会清除它。第 429–438 行只对前后都存在且开始时间变化的任务回执，整科新排入或移出容易没有反馈。旧版已有局部分工，`desktop/app.py` 第 269–279 行让运筹实验的评估和诊断并行，冲突时采用本地复算。跨科交接还需要明确接收方、有效期和结果。

## 从 Grok Bot 和两个开源替代品中借鉴什么

| 来源 | 可核对的做法 | 对 Mentor 的取舍 |
| --- | --- | --- |
| Grok Bot 官方[设计复盘](https://grok.com/news/designing-grok-bot)、[会话与协作](https://docs.grok.com/grok-bot/chat-and-collaboration)、[主动联系](https://docs.grok.com/grok-bot/initiative) | 保留长期 Bot 身份。群内可点名、定向回复，Bot 也可私下转交。主 Bot 负责主动建议。 | 两类老师都能私聊学生。跨科问题交给班主任汇总，学科老师保留各自待答问题。 |
| [OpenBot 路由](https://github.com/Leka74/openbot/blob/461260bb959db631af1f1a7e343a4491b578b4ca/packages/core/src/services/conversation/GroupRouter.ts#L48-L80)、[消息限制](https://github.com/Leka74/openbot/blob/461260bb959db631af1f1a7e343a4491b578b4ca/packages/core/src/services/conversation/Messaging.ts#L103-L156)、[调度](https://github.com/Leka74/openbot/blob/461260bb959db631af1f1a7e343a4491b578b4ca/packages/core/src/services/conversation/Orchestrator.ts#L1-L12) | 按点名、回复对象和默认负责人路由。校验档案归属，限制连续转交。不同 Bot 可并行，同一 Bot 逐轮处理。 | 将排课转交限制为一次上报和一次回执，回执不能再触发排课。限制转交范围可减少打扰，也放弃了任意老师间的自由委派。 |
| Munder Difflin 的[收件箱](https://github.com/HarnessMD/munder-difflin/blob/a18d5047c50a35228e183eb599223c21d51f49af/src/main/hive.ts#L2832-L2863)、[发件人校验与归档](https://github.com/HarnessMD/munder-difflin/blob/a18d5047c50a35228e183eb599223c21d51f49af/src/main/hive.ts#L3120-L3144)、[交接摘要](https://github.com/HarnessMD/munder-difflin/blob/a18d5047c50a35228e183eb599223c21d51f49af/src/shared/handoff.ts#L1-L26) | 消息先落盘再唤醒接收者，运行时绑定发件人，单独保存工作进度与下一步。 | 沿用本地数据库，按课程和提案版本保存结果，重开时可追查。其[共享主题提取](https://github.com/HarnessMD/munder-difflin/blob/a18d5047c50a35228e183eb599223c21d51f49af/src/renderer/src/components/memoryGraph/extractTopics.ts#L44-L101)要求英文字母及多个来源，直接套用会漏掉纯中文标题和单份独有考点。 |

## 两条交接路径与验收重点

1. **调课**　[学科老师](../desktop/faculty.py)只上报课程、截止时间、任务标识、用时和复测标记。班主任比较各科缺口，学生可查看取舍。确认后，各受影响课程按提案编号合并新增、调整、移出三种变化。应检查跨科澄清能否接续、重复确认是否只产生一份回执、拒绝和过期是否保持原表。
2. **备课**　[本地教材索引](../desktop/course_graph.py)按课程保留原文、页码和双语别名。学生预览并单次授权后，DeepSeek 学科老师可提出中文短释、同义合并与先修建议，再由独立上下文的教研角色审核。本地检查原句、来源和先修关系，拒绝环路。应检查同名缩写是否误并、单份独有考点是否遗漏、无依据建议能否被拦截。模型复核无法代替原文核验，教材索引也不能作为学生掌握证据。

**证据范围**　官方资料仅用于核对公开行为。两项开源实现均为独立替代品，按上述固定提交静态阅读，未安装实测。旧版反例在模拟时间 2027 年 1 月 4 日 08:00 调用实际 `school.conversation` 和 `availability.parse`，用内存替身记录教学及排课调用。这次旧版复现只验证路由差异。新版验收另列如下。

## 新版验收

![金融统计与运筹学上报后，班主任展示 40 分钟调课方案](../desktop/docs/course-handoff.png)

在 Windows 上运行打包后的 `Mentor-dots.exe --check-courses`。测试用临时档案，所有材料都是自编样例。复现命令见[成品验收](../desktop/README.md#成品验收)。

| 检查环节 | 实际观察 |
| --- | --- |
| [导入和查原文](../desktop/walkthrough.py) | 15 份乱序 PPTX 和 1 份 PDF 共 46 页。额外的重复副本被跳过，损坏的 PDF 单独报错。英文搜索找到同一考点的 15 份来源，从第 15 讲第三页进入讲解。 |
| [调课与回执](../desktop/test_faculty.py) | 启用合并后，排课减少至少 14 个重复页，先修页排在前。切到运筹学追问，再回金融统计答“四十分钟”，班主任收到两科上报。确认后两科各有一份回执。另有单测覆盖过期、重复确认与静音。 |
| [课程规模](../desktop/test_course_graph.py) | 独立测试生成 15 份各 40 页的 PPTX，保留 600 个出处，整理为 572 个主题。覆盖同名缩写和先修环路。这个样本验证容量与引用保留，无法估算真实课堂材料的准确率。 |
| [图片与文本混排](../desktop/test_document_edges.py) | 本机 OCR 在自编的 5 页 PDF 上补出第 2、4 页文字，空白的第 3 页保留编号。图片课件中有英文单词未识别完整，需对照原图。 |
| [AI 校订](../desktop/smoke_syllabus.py) | 在主窗口和私聊小窗通过模拟回复验证授权、双角色复核、停止和结果展示。未向真实模型发请求。模型仍可能误判，复核角色也可能重复同一错误。 |

两科之间只交换排课所需的任务信息。每科单独保留 15 分钟的待答问题，回执不能引发下一轮调课。由此避免把跨科私聊和作答正文交给其他老师，也让“谁负责改时间”始终有明确答案。
