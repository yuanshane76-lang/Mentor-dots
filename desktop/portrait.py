"""Offline course evidence projection. Run before teaching.project().

The ledger is authoritative for the current level, including regressions. Pages,
tasks and graph nodes supply coverage and navigation, never a passing grade.
"""
from collections import Counter, defaultdict
from datetime import datetime

import course_graph
from mentor import review_after
from pedagogy import FOCUS, RECALL, SPECIAL
from teaching import LEVELS


# Bound the payload, not the metric. History stays in the original course.
_HISTORY = 6
_REFS = 5
_KINDS = ("basic", "transfer", "review")


def _stamp(value, now):
    return datetime.fromtimestamp(value, tz=now.tzinfo).isoformat(timespec="minutes") if value is not None else ""


def _term(text):
    # Use the map's curated translation table, not fuzzy matches or topic
    # detection. "sample variance" must never certify "population variance".
    key = course_graph._key(text)
    return course_graph._LEXICON.get(key, key)


def _links(records, allowed, tasks):
    """Keep just the current page handles, never source text or paths."""
    found = {}
    for r in records:
        if not isinstance(r, dict) or not isinstance(r.get("doc"), (str, int)):
            continue
        doc, page = r.get("doc"), r.get("page")
        if doc in allowed and isinstance(page, int) and page > 0:
            found[doc, page] = dict(doc=doc, page=page, uid=r.get("uid") or tasks.get((doc, page), ""))
    return found


def _history(rows, questions, recall):
    """Only submitted answers count. A reveal is visible but never an attempt."""
    counts = Counter()
    recent = []
    ceiling = 0
    for i, row in enumerate(rows):
        status = row["status"]
        kind = row.get("kind") or questions.get(row.get("question"), {}).get("kind", "basic")
        stage = row.get("stage", 0)
        helped = bool(row.get("helped") or stage or status in ("辅助完成", "原文辅助回忆"))
        if status != "教师示范":
            counts["attempts"] += 1
            counts[kind] += 1
            counts["helped"] += int(helped)
            if status == "独立通过" and not helped and not recall:
                counts["independent"] += 1
                ceiling = max(ceiling, {"transfer": 4, "review": 5}.get(kind, 3))
            elif status == "辅助完成" and not recall:
                ceiling = max(ceiling, 2)
        if i >= len(rows) - _HISTORY:
            options, choice = row.get("options", []), row.get("choice")
            answer = options[choice] if isinstance(choice, int) and 0 <= choice < len(options) else ""
            recent.append(dict(id=row["id"], at=row.get("at", ""), q=row.get("q", ""),
                               answer=answer if status != "教师示范" else "", status=status,
                               kind=kind, stage=stage, helped=helped, reason=row.get("reason", ""),
                               reasonCorrect=row.get("reasonCorrect"), doc=row["doc"], page=row["page"]))
    return counts, ceiling, recent[::-1]


def _point(name, m, rows, links, active, questions, now):
    recall = bool(m) and (name.startswith(RECALL) or any(r.get("scope") == "recall" for r in rows))
    special = bool(m) and not recall and (name.startswith(SPECIAL) or any(r.get("special") for r in rows))
    counts, ceiling, history = _history(rows, questions, recall)
    level = m.get("level", 0)
    # Do not transplant a grade when its evidence was removed. Earlier
    # valid answers still count toward the historical totals.
    current = not m.get("evidence") or any(r["id"] == m["evidence"] for r in rows)
    if not current:
        level = 0
    elif recall:
        level = min(level, 1)
    elif level >= 2:
        level = min(level, ceiling)
    ref = next((r for r in reversed(links.values()) if r["doc"] in active), None)
    due = m.get("due") if not recall and current else None
    eligible = review_after(m) if level >= 4 else None
    last = history[0] if history else {}
    confirmed = m.get("confirmed") if current and not recall else None
    label = LEVELS[level]
    if recall:
        label = "原文回忆" if counts["attempts"] else "原文待核对"
    return dict(
        name=name, level=level, label=label, hintStage=0,
        special=special, recall=recall, selfReport=bool(m.get("self_report")),
        risk=bool(current and not recall and m.get("errors")),
        focus=FOCUS.get(m.get("focus"), "") if current and not recall else "",
        confirmed=dict(confirmed) if confirmed else None,
        due=_stamp(due, now), intervalAt=_stamp(eligible, now),
        reviewDue=bool(ref and due is not None and due <= now.timestamp()),
        canReview=bool(m and ref and not recall), reviewRef=ref if m and not recall else None,
        attempts=counts["attempts"], independent=counts["independent"], helped=counts["helped"],
        kinds={key: counts[key] for key in _KINDS},
        last=last.get("status", ""), at=last.get("at", ""), evidence=history,
        refs=list(links.values())[:_REFS], refCount=len(links),
    )


def _points(c, ids, active, tasks, graph, now):
    learning = c.get("learning", {})
    state = learning.get("state", {})
    questions = state.get("questions", {})
    open_hints = {}
    for key, q in questions.items():
        item = learning.get("bank", {}).get(key, {})
        if (q.get("status") == "open" and not item.get("detached")
                and item.get("ref", {}).get("doc") in ids):
            open_hints[q["concept"]] = q.get("hint", 0)
    by_name, seen = defaultdict(list), set()
    for row in c.get("proof", []):
        if (row.get("legacy") or row.get("detached") or row.get("doc") not in ids
                or not row.get("id") or row["id"] in seen or not row.get("concept")
                or not row.get("page") or not row.get("status")):
            continue
        seen.add(row["id"])
        by_name[row["concept"]].append(row)

    # Match a graph term only if the name/explicit alias is unambiguous AND
    # a course source overlaps. Multiple notions on one slide remain distinct.
    nodes, index = [], {}
    # A missing or damaged cached index must never obscure existing answers.
    cached = graph.get("nodes") if isinstance(graph, dict) else None
    for node in cached if isinstance(cached, list) else ():
        if (not isinstance(node, dict) or not isinstance(node.get("label"), str)
                or not node["label"].strip() or not isinstance(node.get("refs"), list)
                or not isinstance(node.get("aliases", []), list)):
            continue
        links = _links(node["refs"], ids, tasks)
        if not links:
            continue
        nodes.append((node, links))
        for form in (node["label"], *node.get("aliases", [])):
            if not isinstance(form, str) or not form.strip():
                continue
            term = _term(form)
            if index.setdefault(term, len(nodes)-1) != len(nodes)-1:
                index[term] = None

    points, matched = [], set()
    for name, m in state.get("concepts", {}).items():
        refs = learning.get("refs", {}).get(name, [])
        links = _links(refs, ids, tasks)
        if not links and (refs or name == "自报理解"):
            continue
        p = _point(name, m, by_name[name], links, active, questions, now)
        p["hintStage"] = open_hints.get(name, 0)
        i = index.get(_term(name))
        if i is not None and i not in matched and not (p["recall"] or p["special"]):
            node, sources = nodes[i]
            if not links.keys().isdisjoint(sources):
                matched.add(i)
                p["graphId"] = node.get("id")
                combined = {**links, **sources}
                p["refs"] = list(combined.values())[:_REFS]
                p["refCount"] = len(combined)
        points.append(p)
    for i, (node, links) in enumerate(nodes):
        if i not in matched:
            p = _point(node["label"], {}, [], links, active, questions, now)
            p["graphId"] = node.get("id")
            points.append(p)
    return points


def _summary(courses):
    def group():
        return dict(topics=0, verified=0, mastered=0, attempts=0, independent=0,
                    helped=0, kinds=dict.fromkeys(_KINDS, 0))

    result = dict(courses=len(courses), documents=sum(c["documents"] for c in courses),
                  reviewDue=0, levels=[0] * 6, classroom=group(), special=group(), reading=group())
    for course in courses:
        for p in course["points"]:
            bucket = result["reading" if p["recall"] else "special" if p["special"] else "classroom"]
            bucket["topics"] += 1
            bucket["verified"] += int(p["level"] >= 3)
            bucket["mastered"] += int(p["level"] == 5)
            for field in ("attempts", "independent", "helped"):
                bucket[field] += p[field]
            for kind in _KINDS:
                bucket["kinds"][kind] += p["kinds"][kind]
            if not p["recall"]:
                result["levels"][p["level"]] += 1
                result["reviewDue"] += int(p["reviewDue"])
    result["recall"] = result["reading"]["topics"]
    for key in ("topics", "verified", "mastered", "attempts", "independent", "helped"):
        result[key] = result["classroom"][key] + result["special"][key]
    return result


def _guidance(course):
    """Give reasons tied to the student's own records, never inferred traits."""
    points = course["points"]
    options = [p for p in points if p["canReview"]]
    options.sort(key=lambda p: (not p["reviewDue"], not p["risk"], p["special"],
                                p["level"], p["due"]))
    advice = []

    def add(kind, title, reason, point=None):
        advice.append(dict(kind=kind, title=title, reason=reason, concept=point["name"] if point else ""))

    if options:
        p = options[0]
        course["review"] = dict(concept=p["name"], **p["reviewRef"])
        if p["reviewDue"]:
            add("due", "安排一次独立复测", f'复测时间已到（{p["due"].replace("T", " ")}）。', p)
        if p["risk"] or p["last"] in ("辅助完成", "教师示范"):
            reason = p["focus"] or "还有未核实的步骤，用一道新题独立验证。"
            if p["confirmed"]:
                reason = f'你曾提到「{p["confirmed"]["quote"]}」。{reason}'
            add("retry", "换题核对关键步骤", reason, p)
        elif p["level"] < 3:
            reason = "已有自评，还没有独立通过记录。" if p["selfReport"] else "该知识点尚未独立通过。"
            add("verify", "尝试独立作答", reason, p)
        elif p["level"] == 3:
            add("transfer", "换个情境再试", "已独立通过，可以尝试迁移题。", p)
        elif not p["reviewDue"] and p["intervalAt"]:
            add("wait", "保留复测间隔", f'最早在 {p["intervalAt"].replace("T", " ")} 开始间隔复测。', p)

    summary = course["summary"]
    if summary["reading"]["attempts"] and not summary["classroom"]["attempts"]:
        add("recall", "试着应用课件中的知识", "目前课内只有原文回忆记录，还没有应用题作答。")
    elif not course["documents"]:
        add("materials", "先选择学习材料", "当前课程没有可用材料。")
    elif not points:
        add("start", "从一个知识点开始", "还没有可分析的知识点与作答记录。")
    elif not options and not summary["verified"]:
        add("start", "先积累独立作答证据", "读过课件、完成任务或自评理解都不会增加掌握等级。")
    return advice


def build_portrait(s, docs, now, graphs=None):
    """Return a JSON-ready overview of non-archived courses. Graphs may be
    a mapping or a (course key, raw room) -> graph callback, loaded once per course.
    """
    from lesson_memory import visible
    courses = []
    for k, c in s.get("rooms", s).items():
        if k == "home" or c.get("archive"):
            continue
        ids = set(c.get("ids", [])) & docs.keys()
        excluded = set(c.get("excluded", []))
        active = {i for i in ids if not docs[i].get("paused") and i not in excluded}
        tasks = {(i, t["page"]): t.get("uid", "") for i in ids for t in docs[i].get("tasks", [])}
        graph = graphs(k, c) if callable(graphs) else (graphs or {}).get(k)
        points = _points(c, ids, active, tasks, graph, now)
        profile = dict(background="", goal="", style="", depth="随材料")
        stored = c.get("learning", {}).get("profile", {})
        profile.update({key: stored[key] for key in profile if key in stored})
        course = dict(k=k, name=c.get("name", k), documents=len(ids), profile=profile,
                      scope=c.get("scope", ""), exam=c.get("exam", ""), due=c.get("due", ""),
                      points=points, review=None, notes=visible(c,docs))
        course["summary"] = _summary([course])
        course["advice"] = _guidance(course)
        courses.append(course)
    advice = [dict(k=c["k"], **item) for c in courses for item in c["advice"][:1]]
    advice.sort(key=lambda x: {"due": 0, "retry": 1, "verify": 2, "transfer": 3}.get(x["kind"], 4))
    return dict(summary=_summary(courses), courses=courses, advice=advice)
