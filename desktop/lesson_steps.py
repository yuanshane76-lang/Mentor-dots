"""Choose a single source line for both the lesson card and the tutor.

All offsets refer to the original, unfiltered page. No scheduling or mastery
state is written here. Examples used to explain the six local quiz topics are
separate from the slide and from the student's graded exercise.
"""
import re

import course_graph as graph
from document_ocr import clean_lines
import pedagogy as coach
import quizbank as bank


_CONTENTS = re.compile(r"^(?:(?:本[章课讲]|课程|章节)\s*)?(?:目录|大纲|outline|agenda|(?:table of )?contents)\b", re.I)
_CREDIT = re.compile(r"^(?:主讲|授课|讲师|作者|课程编号|任课教师|instructor\b|lecturer\b|presented by\b)"
                     r"|^[\u3400-\u9fff]{1,4}(?:老师|教授)$|^\d{4}\s*[年./-]\s*\d{1,2}(?:[月./-]\s*\d{1,2}日?|月)?$", re.I)
_ABSTRACT = re.compile(r"^\s*(?:abstract|摘\s*要)\s*(?:[.:：—-]\s*(?P<body>.*))?\s*$", re.I)
_BODY = re.compile(r"[。？！?!；，,=<>≤≥]|必须|满足|定义为|表示|用于|是指|如果|(?:\bis\b|\bare\b|\bif\b)", re.I)
_VISUAL = re.compile(r"如图|下图|图中|读图|见表|如下表|图\s*\d+|figure\s*\d+|[\ufffd\ue000-\uf8ff]|[=≤≥]\s*$", re.I)
_SENTENCE_END = re.compile(r"[.!?。！？][\"'”’）)]*$")
_NEW_ITEM = re.compile(r"^(?:[•●▪]|[-*]\s|\d+[.)]\s)")


def _rows(doc, pages, page):
    """Skip page furniture, retaining the original (page, line) identity."""
    lines = pages[page-1]
    if (any(_CONTENTS.match(graph._line(x)) for x in lines[:2])
            or (lines and lines[0].strip().casefold() == "overview" and not any(_BODY.search(x) for x in lines[1:]))):
        return []
    neighbors = [pages[j] for j in (page-2, page) if 0 <= j < len(pages) and pages[j]]
    rows = []
    first_row = 0
    has_abstract = False
    if page == 1 and doc.get("goal") == "overview":
        for index, line in enumerate(lines):
            if match := _ABSTRACT.match(line):
                has_abstract = True
                first_row = index if match["body"] else index + 1
                break
    for i in range(first_row, len(lines)):
        raw = lines[i]
        label = graph._line(raw)
        if not label or not clean_lines([raw]) or graph._INSTRUCTION.search(raw):
            continue
        if graph._NOISE.fullmatch(label) or graph._DECORATION.match(label) or _CREDIT.search(label):
            continue
        if i in (0, len(lines)-1) and len(lines) > 1:
            if re.fullmatch(rf"{page}\s*/\s*{len(pages)}", label):
                continue
            edge = 0 if i == 0 else -1
            if (not _BODY.search(raw) and (edge == 0 or bank.detect(raw) == "recall")
                    and any(raw.strip() == other[edge].strip() for other in neighbors)):
                continue
        rows.append((i, raw))
    if not rows:
        return []
    # A short title on a cover should not become a lecture. A standalone
    # content slide (e.g. a term or a formula) elsewhere is still usable.
    if page == 1 and len(pages) > 1 and not any(_BODY.search(x) for _, x in rows):
        title = rows[0][1]
        contents_next = any(_CONTENTS.match(graph._line(x)) for x in pages[1][:2])
        title_only = len(rows) <= 3 and all(len(x) <= 64 and bank.detect(x) == "recall" for _, x in rows)
        if (contents_next or (title_only and any(_BODY.search(x) for x in pages[1]))
                or (len(rows) == 1 and (graph._PREFIX.match(title)
                    or title == doc.get("name", "").rsplit(".", 1)[0] or len(lines) > 1))):
            return []
    # Prefer the actual definition over a string of introductory headings.
    # A supported heading has its own self-contained, ungraded example.
    first_body = next((i for i, text in rows if _BODY.search(text)), None)
    if first_body is not None and not has_abstract and doc.get("goal") != "custom":
        rows = [(i, text) for i, text in rows if i >= first_body or bank.detect(text) != "recall"]
    return rows


def paper_span(doc, pages, page, index):
    """Keep wrapped prose together without moving a cited page or its starting line."""
    if doc.get("ext") != "pdf" or doc.get("deck") or doc.get("goal") != "overview":
        return None
    lines = []
    for offset, raw in _rows(doc, pages, page):
        if offset < index:
            continue
        line = raw.strip()
        if offset != index + len(lines) or (lines and _NEW_ITEM.match(line)):
            break
        lines.append(line)
        if len(lines) == 5 or _SENTENCE_END.search(line):
            break
    if lines:
        return index + len(lines) - 1, " ".join(lines)[:800]


def continuation(doc, pages, page, index):
    """Resolve the next point identically for a preview and a student's click."""
    span = paper_span(doc, pages, page, index)
    return preview(doc, pages, page, (span[0] if span else index) + 1)


def preview(doc, pages, page=1, i=0, *, anchor=False):
    """Find the first usable step from this offset in a contiguous task range."""
    tasks = {}
    for task in doc.get("tasks", ()):
        if not task.get("done"):
            tasks.setdefault(task["page"], []).append(task)
    gaps = []
    if not 1 <= page <= len(pages):
        return None
    for n in range(page, len(pages)+1):
        lines = pages[n-1]
        if n != page and "tasks" in doc and n not in tasks and lines:
            break
        if anchor:
            if not 0 <= i < len(lines) or not clean_lines([lines[i]]) or graph._INSTRUCTION.search(lines[i]):
                return None
            rows = [(i, lines[i])]
        else:
            rows = _rows(doc, pages, n)
        allowed = tasks.get(n, [])
        selected = {t["title"] for t in allowed if t.get("title")} if doc.get("goal") == "custom" else set()
        for index, line in rows:
            if n == page and index < i:
                continue
            if not anchor and selected and line[:100] not in selected:
                continue
            task = next((t for t in allowed if t.get("title") == line[:100]), None)
            if not task and n != page and allowed:
                task = allowed[0]
            topic = bank.detect(line)
            return dict(page=n, i=index, line=line, topic=topic, gaps=gaps,
                        uid=(task or {}).get("uid"), question=question(line, topic, 0))
        if anchor:
            break
        if not lines or n in doc.get("unreadablePages", []) or any("原图" in x for x in lines):
            gaps.append(n)
    return None


# Reuse the same data as pedagogy.EXAMPLES through explanation, both
# scaffolds and the full solution. Never silently swap exercises mid-lesson.
_HINTS = {
    "conditional": ("已知抽到的是游泳课学员。游泳课 8 人，其中 2 人也跑步，哪些人有机会被抽到？",
                    "先圈出游泳课的 8 人。分母要数这整组，还是只数其中也跑步的 2 人？"),
    "branch": ("把 −7 和 −3 标在数轴上。数轴向右增大，哪一个离 0 更远？",
               "先只看 −7。从 0 向左走 7 格，会经过 −3 吗？"),
    "negative": ("−3 到零有 3 格，−5 到零有 5 格。哪个距离更短？",
                 "先不看负号，3 格和 5 格哪段路更短？"),
    "variance": ("只算第一个离均差。样本 1 减去均值 2，得到多少？",
                 "先看符号。1 比 2 小，1 减 2 是正数还是负数？"),
    "correlation": ("纵坐标从 1 到 0 再到 1。前半段在下降，后半段呢？",
                    "从中间的 0 到右边的 1，数值变大还是变小？"),
    "chain": ("内层是 u=2x+1。x 增加 1 时，u 会增加多少？",
              "先把 x=0 代入内层。2×0+1 等于多少？"),
}


def question(line, topic, stage):
    """Use the quoted rule itself for unfamiliar subjects. Do not infer a grade."""
    text = line[:500].strip(" 。.")
    if stage >= 4:
        return "先打开原页，对照这句话前后的内容。也可以说“继续”，刚才的讨论会留在这里。"
    if stage == 3:
        word = graph._line(text)[:16]
        return f"回到原句的「{word}」。你卡在其中哪个词或符号？可以直接把它发给我。"
    if _VISUAL.search(text):
        return ("图或公式尚未核对。请打开原页确认，或说“继续”跳过。",
                "先只看原页的图例或公式符号。哪一处和这里的文字对不上？",
                "请贴出原页里看不清的局部。我会从这个位置接着讲。")[stage]
    if topic in _HINTS:
        if not stage:
            return "自编例子　" + coach.EXAMPLES[topic][0]
        return "自编例子　" + _HINTS[topic][stage-1]
    every = re.search(r"每一(?:条|个|项|种|位)|所有|全部|\bevery\b|\ball\b", text, re.I)
    if every:
        word = every[0]
        return (f"留意「{word}」限定的范围。漏掉其中一项，还符合原句吗？",
                f"把「{word}」拆成逐项检查。自编例子　有两项要求，只检查了第一项，还剩哪项没查？",
                f"回到原句。只读「{word}」后面的词，要逐一检查的对象是什么？")[stage]
    change = re.fullmatch(r"(.{1,24}?)随(?:着)?(.{1,32}?)而(.{1,12})", text)
    if change:
        return (f"从「{change[2]}」出发想一想，{change[1]}会怎么变？",
                f"把「{change[2]}」看成起点。句子开头写的是哪个量在跟着变化？",
                f"回到原句。看「而」后面的「{change[3]}」，它表示什么方向？")[stage]
    match = re.search(r"是指|定义为|指的是|意味着|表示|必须|用来|用于|描述|满足|等于|称为|是|使|"
                      r"\b(?:is|are|means|requires|represents)\b|[=≤≥<>，,:：]", text, re.I)
    if match and match.start() and match.end() < len(text):
        left = text[:match.start()].strip()[-32:]
        right = text[match.end():].strip()[:36]
        key = match[0]
        if key in "≤≥<>":
            return (f"先看边界。如果「{left}」刚好等于「{right}」，还满足「{key}」吗？",
                    f"先看「{key}」的下方，有没有表示相等的横线？",
                    "先比较 ≤ 和 <，哪一个能用来表示小于或等于？")[stage]
        if key == "=":
            return (f"先看等号两侧。要算出「{left}」，右侧用到了哪些量？",
                    f"把「{right}」当成一个计算步骤。最先需要知道哪个数或符号的值？",
                    f"先只看「{right[:8]}」。这个式子的第一个符号代表什么？")[stage]
        if key in ("用来", "用于", "描述"):
            return (f"这里在解释「{left}」的用途。用它能回答什么问题？",
                    f"看「{right}」这部分。先找出这个动作针对的对象，它是什么？",
                    f"回到原句，紧跟在「{key}」后面的动作是什么？")[stage]
        return (f"先把「{left}」单独拎出来。原句对它作了什么说明？",
                f"把「{right}」单独读一遍。这部分和「{key}」前面的哪个对象有关？",
                f"回到原句，在「{key}」处停一下。它前面紧挨着的词或式子是什么？")[stage]
    fragment = text[:24]
    return (f"把「{fragment}」当作这一点的标题。你会保留哪一个关键词，方便明天回想？",
            f"先看「{fragment}」。从里面挑一个你能解释的词，它是什么意思？",
            f"只看开头的「{fragment[:8]}」。其中哪一个词需要先弄清楚？")[stage]


def explain(step, doc, profile, intent, stage):
    topic, line, n = step["topic"], step["line"], step["page"]
    note = ""
    if step["gaps"]:
        skipped = "、".join(map(str, step["gaps"][:5]))
        note = f"第 {skipped} 页文字不完整，已跳过，请对照原图。\n"
    source = f"{doc.get('name', '课件')} · 第 {n} 页"
    if n in doc.get("ocrPages", []):
        source += " · OCR 摘录，数字和公式请核对原图"
    elif n in doc.get("unreadablePages", []):
        source += " · 本页仅有部分文字，请核对原图"
    if intent == "stuck":
        tip = question(line, topic, stage)
        if stage == 1 and topic in _HINTS:
            tip = f"先核对前置知识「{coach.REQUIRED[topic]}」。" + tip
    elif _VISUAL.search(line[:500]):
        tip = step["question"]
    else:
        tip = coach.tutor_note(profile, doc, topic, intent, step["question"])
        if intent != "detail" and step["question"] not in tip:
            tip += "\n" + step["question"]
    return f"{note}{source}\n「{line[:500]}{'…' if len(line)>500 else ''}」\n{tip}"


def self_check(position, prompt):
    """Offer a point of comparison after free text. Never score by word overlap."""
    line = position.get("line", "").strip()
    topic = bank.detect(line)
    stage = position.get("scaffold", 0)
    if not line or stage >= 3:
        return ""
    if _VISUAL.search(line):
        return "图中信息还没核实。请打开原页，对照坐标、单位和图例检查你的说法。"
    if topic in _HINTS:
        if not stage and coach.EXAMPLES[topic][0] in prompt:
            return "对照刚才的自编例子，先检查这一步。\n" + _HINTS[topic][0]
        return "可以说“直接看答案”核对自编例子的解法，或用一道新题独立验证。"
    quantifier = re.search(r"每一(?:条|个|项|种|位)|所有|全部|\bevery\b|\ball\b", line, re.I)
    if quantifier:
        word = quantifier[0]
        return f"对照原文里的「{word}」。只要有一项不满足，就不能说「{word}」都满足。检查你的回答有没有漏掉这个条件。"
    relation = re.search(r"(用来|用于|是指|必须|表示|定义为|满足)(.{1,60})", line)
    if relation:
        key = relation[0].strip("。； ")
        return f"原文的关键部分是「{key}」。用你刚才的说法替换它，看看条件或含义有没有改变。"
    return f"这道开放题暂时无法自动判分。对照「{line[:72]}」，检查你有没有额外假设。"
