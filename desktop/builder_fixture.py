"""Deterministic, offline responses for the four course-authoring stages."""
import base64
from datetime import datetime
import json
from sample_course import deck


LESSONS = (
    ("01 随机事件与概率", (
        ("样本空间 Sample Space", "样本空间是一次随机试验所有可能结果组成的集合。"),
        ("联合概率 Joint Probability", "联合概率 P(A∩B) 表示事件 A 与事件 B 同时发生的概率。"),
    )),
    ("02 条件与推断", (
        ("条件概率 Conditional Probability", "条件概率 P(A|B) 等于联合概率 P(A∩B) 除以 P(B)，其中 P(B) 必须大于零。"),
        ("贝叶斯定理 Bayes' Theorem", "贝叶斯定理利用先验概率和已观察到的证据计算后验概率。"),
    )),
)
_GOALS = {
    "样本空间": "列出连续抛两次硬币的所有可能结果。",
    "联合概率": "用列联表找出两个事件同时发生的人数，并算出联合概率。",
    "条件概率": "说明已知条件如何改变分母，并用同一张表计算 P(A|B)。",
    "贝叶斯定理": "解释已观察到的证据如何改变对事件发生概率的判断。",
}


def seed(api):
    """Create a regular course using generated slides in a temporary Desktop."""
    now = datetime.now().replace(hour=12, minute=0, second=0, microsecond=0)
    api._school.simulated_time = now
    ids = []
    for name, pages in LESSONS:
        api._library.chunk(base64.b64encode(deck(pages)), True)
        doc = api._library.ingest(name + ".pptx", dict(goal="points", minutes=30, start=now.date().isoformat()))
        ids.append(doc["id"])
    return api._school.call("enroll", dict(name="概率论与数理统计", ids=ids), now)["selected"]


def _extract(rows):
    by_page = {}
    for row in rows:
        if row["text"].strip():
            by_page.setdefault(row["page"], []).append(row)
    for lines in by_page.values():
        title = lines[0]["text"].strip()
        label, _, alias = title.partition(" ")
        if label not in _GOALS:
            label, alias = title[:48], ""
        refs = [dict(source=line["source"], quote=line["text"][:200]) for line in lines[:2]]
        yield dict(label=label, aliases=[alias] if alias else [],
                   summary=refs[-1]["quote"][:180], goal=_GOALS.get(label, "举例说明" + label),
                   chapter="条件与推断" if label in ("条件概率", "贝叶斯定理") else "随机事件与概率",
                   refs=refs)


def respond(payload):
    """Drop-in send(payload) for course_author.extract and course_author.combine."""
    request = json.loads(payload["messages"][-1]["content"])
    stage = request["stage"]
    if stage == "extract":
        reply = dict(nodes=list(_extract(request["lines"]))[:16])
    elif stage in ("extract_review", "combine_review"):
        reply = dict(accept=[c["index"] for c in request["candidates"]])
    elif stage == "combine":
        suggestions = []
        for topic in request["focus"]:
            after = topic["id"]
            if after > 0:
                previous = request["catalog"][after - 1]
                suggestions.append(dict(before=after-1, after=after, reason="先复习" + previous + "，再用例题学习" + topic["label"] + "。"))
        reply = dict(merges=[], edges=[], suggestions=suggestions)
    else:
        raise AssertionError("Unexpected simulated request stage")
    return json.dumps(reply, ensure_ascii=False)
