# Example: Multi-Domain Switching Session

> 完整的多领域学习会话示例，展示 v3.0 的核心能力：领域切换、上下文恢复、跨领域进度总览。
> 学生同时在学两个领域：Transformer 架构 和 Web 开发

---

## 场景设定

**学生背景**：有 Python 基础，正在同时学习大模型和 Web 开发
**已有领域**：
- `transformer-llm`（P0，进度 65%）— 上次学到 GPT 系列演进
- `web-development`（P1，进度 10%）— 上次学到 HTML 基础

---

## 完整对话记录

### 第一阶段：对话开始 → 领域确认

**学生**: 继续学习吧

**AI**: [调用 domain-switcher]

```
📍 当前学习领域: Transformer与大模型
   进度: 65% | 最后学习: 2026-04-27

上次学到: GPT系列演进（GPT-4 MoE架构）

要继续这个领域，还是切换到其他领域？
[1] 继续学习 Transformer
[2] 切换到 Web 开发
```

**学生**: 继续 Transformer

---

### 第二阶段：Transformer 领域中教学

**AI**: [调用 student-memory → 读取 memories/transformer-llm/memory.md]

```
✅ 已读取学习档案

📍 当前领域: Transformer与大模型
📊 进度: 65% | ✅ 12个概念 | 🔄 3个进行中 | ⬜ 8个待学习

🔄 当前学习: 多模态融合
📖 建议下一步: 视觉编码器（CLIP/ViT）
```

**AI**: [调用 learning-guardian → 确认目标对齐]

> 上次我们讲完了 GPT 系列演进，今天继续多模态融合方向。你想从 CLIP 的视觉编码器开始吗？

**学生**: 好的

**AI**: [调用 deep-inquiry → 检查前置知识]

> 在讲 CLIP 之前，我先确认一下：你还记得 Self-Attention 中 Q、K、V 的各自作用吗？

**学生**: Q是查询、K是键、V是值，通过Q和K的相似度来加权V

**AI**: 很好，基础扎实。

**【教学内容 - CLIP 视觉编码器】**

CLIP 的核心创新是**把图片和文字映射到同一个向量空间**...

*(教学内容省略，与 transformer-learning-session.md 风格一致)*

**【概念验证】**

**AI**: [调用 concept-check]

> 场景问题：CLIP 训练时用 4 亿图文对做对比学习。如果训练数据里全是"狗在草地上"的照片和描述，测试时给 CLIP 一张"狗在雪地上"的照片，它还能正确识别这是狗吗？为什么？

**学生**: 可以，因为 CLIP 学的是视觉特征和文本特征的对应关系，不是死记硬背背景。只要狗的特征在，不管背景是草地还是雪地都能识别。

**AI**: [调用 progress-tracker → 更新 memories/transformer-llm/memory.md]

> ✅ 正确！CLIP 学的是语义对齐，不是像素级匹配。
>
> 📊 Transformer 领域进度: 65% → 68%

---

### 第三阶段：主动切换领域

**AI**: 
> CLIP 视觉编码器已掌握。接下来：
> [1] 继续多模态融合的 ViT 部分
> [2] 切换到其他领域换换思路
> [3] 今天先到这里

**学生**: 切换到 Web 开发换换脑子

**AI**: [调用 domain-switcher]

```
🔄 切换到: Web开发

📋 领域摘要:
   目标: 掌握全栈Web开发，能独立搭建个人网站
   进度: 10%（刚起步）
   上次学习: HTML基础标签（3天前）

🎯 当前焦点: CSS样式和布局

📚 已掌握:
   ✅ HTML基础结构
   ✅ 常用标签（div, p, a, img, h1-h6）

📖 待学习:
   ⬜ CSS选择器
   ⬜ Flexbox布局
   ⬜ JavaScript基础

准备好继续了吗？
```

**学生**: 继续，今天学 CSS 选择器

**AI**: [调用 student-memory → 读取 memories/web-development/memory.md]
[调用 learning-guardian → 确认 CSS 选择器在 Web 开发目标范围内 ✅]

**【教学内容 - CSS 选择器】**

CSS 选择器就像给 HTML 元素贴标签...

*(教学内容省略)*

**【概念验证】**

**AI**: [调用 concept-check]

> 场景问题：下面这段 HTML，要让所有 `<li>` 里的文字变成红色，你需要用什么选择器？
> ```html
> <ul class="menu">
>   <li>首页</li>
>   <li>关于</li>
> </ul>
> ```

**学生**: `.menu li { color: red; }`

**AI**: [调用 progress-tracker → 更新 memories/web-development/memory.md]

> ✅ 正确！你用了后代选择器。`.menu li` 选中 class="menu" 下所有 li 元素。
>
> 📊 Web开发领域进度: 10% → 15%

---

### 第四阶段：查看整体进度

**学生**: 我学得怎么样了？看看总览

**AI**: [调用 multi-domain-dashboard]

```
📊 你的学习仪表板
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

📈 整体进度: 42%（2个活跃领域）

🟢 Transformer与大模型 [P0]
   ██████████████████████░░░  68%
   最近: CLIP视觉编码器 | 建议: 继续ViT

🟡 Web开发 [P1]
   ██████░░░░░░░░░░░░░░░░░░░  15%
   最近: CSS选择器 | 建议: Flexbox布局

📝 今日学习:
   | 领域 | 内容 | 状态 |
   |------|------|------|
   | Transformer | CLIP视觉编码器 | ✅ |
   | Web开发 | CSS选择器 | ✅ |

💡 建议:
   1. Transformer势头很好，预计5天后达到80%里程碑
   2. Web开发可以每周安排2-3个概念保持进展
   3. 注意两个领域间有交叉：学CSS布局时能更好理解前端架构

要继续哪个领域？
```

**学生**: 回到 Transformer，学 ViT

**AI**: [调用 domain-switcher → 切换回 transformer-llm]

```
🔄 切换回: Transformer与大模型
   上次: CLIP视觉编码器（刚刚）
   
继续多模态融合，进入 ViT（Vision Transformer）？
```

**学生**: 开始吧

---

### 第五阶段：会话结束 → 反思归档

*(ViT 教学和验证完成后)*

**AI**: [调用 conversation-reflection]

```
📋 本次会话总结（2026-04-28）

领域: transformer-llm + web-development（跨领域会话）

🆕 新掌握:
   - [transformer-llm] CLIP视觉编码器 — 通过场景泛化测试
   - [transformer-llm] ViT — 通过patch机制测试
   - [web-development] CSS选择器 — 通过后代选择器测试

🔍 模式发现:
   - 学生在技术概念上偏好"先直觉后原理"的教学顺序
   - 跨领域切换能保持学习动力（学习1.5小时后主动切换换脑）
   - 学生在视觉/空间类概念上理解更快（CLIP、CSS布局）

🔄 策略调整:
   - 可在教学疲惫时主动建议跨领域切换
   - 发现两个领域有协同点：ViT的patch机制 ↔ CSS盒子模型（都为后续做铺垫）

📊 进度更新:
   - transformer-llm: 65% → 72%（里程碑：进入多模态融合模块）
   - web-development: 10% → 15%

✅ 记忆文件已由 progress-tracker 逐一更新
   本次 session summary 已记录到各领域 memory
```

---

## v3.0 多领域特性亮点总结

| 特性 | 本次会话体现 |
|------|-------------|
| **领域上下文恢复** | 切换到 Web 开发时自动显示"上次学到 HTML 基础"，恢复完整上下文 |
| **独立进度追踪** | Transformer 68% 和 Web 开发 15% 独立更新，互不干扰 |
| **dashboard 总览** | 学生说"学得怎么样了"时展示两个领域的对比进度和智能建议 |
| **跨领域洞察** | conversation-reflection 发现 ViT patch 和 CSS 盒子模型有协同教学机会 |
| **无缝切换** | 学生只需说"切换到XX"，系统处理所有索引更新和上下文加载 |

---

*示例创建时间: 2026-04-28*
*适用场景: 多领域并行学习、领域切换演示*
