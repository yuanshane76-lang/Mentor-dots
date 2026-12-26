"""Subject teacher's local projection of confirmed Wiki content.

The teacher can offer source-linked work and study order. The homeroom planner
still owns time allocation, and only the student's actual answers confer credit.
"""
from collections import defaultdict

from course_graph import _would_cycle
from course_path import named_topic, priorities, units
from lesson_steps import continuation
from portrait import build_portrait
from teaching import LEVELS


def _prerequisites(graph):
    """Accept only the caller's confirmed edges. A topic graph may be acyclic
    while two different concepts on the same page create a cycle in its projection.
    """
    ids = {node["id"] for node in graph["nodes"]}
    seen = defaultdict(set)
    for edge in graph.get("edges", []):
        before, after = edge.get("before"), edge.get("after")
        if (edge.get("confirmed") is False or before not in ids or after not in ids
                or after in seen[before] or _would_cycle(seen, before, after)):
            continue
        seen[before].add(after)
        yield before, after


def _page(ref):
    return ref["doc"], ref["page"]


def order(graph):
    """One evidenced introduction per prerequisite, not every later mention.
    The planner ignores already completed pages and keeps the student's other moves.
    """
    pages = {n["id"]: list(dict.fromkeys(map(_page, n["refs"]))) for n in graph["nodes"]}
    adjacent = defaultdict(set)
    pairs = []
    for before, after in _prerequisites(graph):
        if not pages[before]:
            continue
        first = pages[before][0]
        for last in pages[after]:
            if last not in adjacent[first] and not _would_cycle(adjacent, first, last):
                adjacent[first].add(last)
                pairs.append([list(first), list(last)])
    return pairs


def _matches(task, node, refs):
    """A review is for a named concept only. Never attach it by page alone."""
    names = [node["label"], *node.get("aliases", [])]
    if task.get("review"):
        return 4 if task.get("concept") in names else 0
    title = task.get("title", "").strip()
    if any((r.get("uid") and r["uid"] == task.get("uid")) or
           ("line" in r and r["line"] == task.get("line")) for r in refs):
        return 4
    if title and any(title == r.get("quote", "").strip()[:100] for r in refs):
        return 3
    # A Wiki citation may be a verbatim span within a longer slide line.
    # This is useful for routing only, never as evidence of a passing grade.
    if title in names or any(len(r.get("quote", "")) >= 8 and r["quote"] in title for r in refs):
        return 2
    return 1


def annotate(lessons, graph):
    """Bind existing tasks without adding minutes, collapsing pages, or editing
    the saved material. Preserve manual titles even for tasks on a matching page.
    """
    nodes = {n["id"]: n for n in graph["nodes"]}
    focus = priorities(graph)
    by_page = defaultdict(lambda: defaultdict(list))
    for key, node in nodes.items():
        for ref in node["refs"]:
            by_page[_page(ref)][key].append(ref)
    out = []
    for lesson in lessons:
        task = dict(lesson)
        out.append(task)
        on_page = by_page.get(_page(task), {})
        scores = {key: _matches(task, nodes[key], refs) for key, refs in on_page.items()}
        score = max(scores.values(), default=0)
        if not score:
            continue
        keys = [key for key in scores if scores[key] == score]
        if score == 1 and focus:
            core = sorted((key for key in keys if key in focus), key=focus.__getitem__)
            keys = core[:1] or keys
        matched = [nodes[key] for key in keys]
        labels = "、".join(n["label"] for n in matched[:2])
        if len(keys) > 2:
            labels += f"等 {len(keys)} 个知识点"
        if task.get("review"):
            labels = "独立复测 · " + labels
        goals = list(dict.fromkeys(n["goal"] for n in matched if n.get("goal")))
        task["topicIds"] = keys
        task["topicTitle"] = labels
        task.setdefault("goal", "；".join(goals)[:240])
        # Legacy tasks have no edited flag. If text no longer matches a source
        # or a label it belongs to the learner. Keep the intended words intact.
        title = task.get("title", "")
        from_source = any(title in (n["label"], *n.get("aliases", [])) or
                          any(title == ref.get("quote", "").strip()[:100] for ref in on_page[n["id"]])
                          for n in matched)
        if not title or (from_source and not any(task.get(k) for k in ("manual", "edited", "review"))):
            title = labels
            if goals and not task.get("review"):
                title += " · " + goals[0]
            task["title"] = title[:100]
    parts = defaultdict(list)
    for t in out:
        if t.get("topicIds") and not t.get("review"):
            parts[(t["doc"],t["page"],tuple(t["topicIds"]))].append(t)
    for group in parts.values():
        if len(group)>1:
            for i,t in enumerate(group,1):
                t["step"] = f"第 {i}/{len(group)} 步"
    return out


def _locations(room, docs, graph):
    """Tasks identify the selected page range. Completing one does not make
    its page unavailable for a subsequent verification or spaced review.
    """
    allowed = set(room.get("ids", [])) - set(room.get("excluded", [])) - set(graph.get("pendingDocs", ()))
    pages = {}
    if not room.get("archive"):
        for doc in room.get("ids", []):
            if doc not in allowed or doc not in docs or docs[doc].get("paused"):
                continue
            for task in docs[doc].get("tasks", []):
                pages.setdefault((doc, task["page"]), task.get("uid", ""))
            if graph.get("mode") == "wiki":
                for page in range(1, docs[doc]["count"]+1):
                    pages.setdefault((doc,page), "")
    return pages


def _references(graph, pages):
    return {node["id"]: [dict(ref,uid=pages[_page(ref)]) for ref in node["refs"] if _page(ref) in pages]
            for node in graph["nodes"]}


def _discussion(graph, room, references):
    replies = [row for row in room.get("messages", ()) if row.get("botReply")]
    recent = max(0, len(replies)-40)
    discussed = []
    for index,row in enumerate(replies):
        ident = row.get("lessonPoint")
        if (ident not in references and (ident or "lessonPoint" not in row) and
                index>=recent and row.get("lessonStep") and row.get("lessonTopic")):
            ident = named_topic(graph,row["lessonTopic"])
        if ident in references:
            discussed.append(ident)
    return discussed


def _focused(position, references, discussed):
    here = (position.get("doc"),position.get("page"),position.get("i"))
    exact = {ident: ref for ident,refs in references.items()
             if (ref := next((r for r in refs if (*_page(r),r.get("line"))==here),None))}
    # A persisted focus wins. Older rooms can recover it from their last actual
    # lesson and matching original anchor, independently of the reading bookmark.
    candidates = [position.get("topic"), *reversed(discussed), *exact]
    ident = next((ident for ident in candidates if references.get(ident)),None)
    return dict(id=ident,ref=exact.get(ident,references[ident][0])) if ident else None


def focus(graph, room, docs):
    if not graph or graph.get("mode")!="wiki":
        return None
    refs = _references(graph,_locations(room,docs,graph))
    position = room.get("learning",{}).get("position") or {}
    discussed = [] if refs.get(position.get("topic")) else _discussion(graph,room,refs)
    return _focused(position,refs,discussed)


def topic_ref(graph, room, docs, ident):
    return next(iter(_references(graph,_locations(room,docs,graph)).get(ident,())),None)


def _within_topic(active, refs, docs, load):
    if not active or load is None:
        return None
    ref = active["ref"]
    doc, page = _page(ref)
    if type(ref.get("line")) is not int:
        return None
    step = continuation(docs[doc],load(doc),page,ref["line"])
    if step:
        return next((r for r in refs[active["id"]] if
                     (r["doc"],r["page"],r.get("line"))==(doc,step["page"],step["i"])),None)


def _next_topic(sequence, points, visited):
    start = next((ident for ident in sequence if ident not in visited and points[ident]["eligible"]),None)
    if not start:
        return None
    pending, seen = [start], set()
    # Follow the current target's actual prerequisites before later topics.
    while pending:
        ident = pending.pop()
        if ident in seen or not points[ident]["eligible"]:
            continue
        seen.add(ident)
        missing = points[ident]["missing"]
        if not missing:
            return ident
        pending.extend(reversed(missing))
    return None


def _reason(point, titles):
    if not point["eligible"]:
        return "当前原页不在排课范围，或课程、材料已暂停。"
    if point["reviewDue"]:
        return "已到复测时间，用未见题独立验证。"
    if point["missing"]:
        return "先确认前置知识「" + titles[point["missing"][0]] + "」。"
    if point["risk"]:
        return point["focus"] or "此前有待订正记录，先核对关键步骤。"
    if point["level"] == 2:
        return "上次借助提示完成，换题独立验证。"
    if point["level"] == 1:
        return "已讲解或待订正，还没有独立通过。"
    if point["level"] == 3:
        return "已独立通过，可以换情境做迁移练习。"
    if point["level"] >= 4:
        return point["label"] + "，等待下次间隔复测。"
    return "尚无应用题通过记录，先回原页学习。"


def network(graph, room, docs, now, load=None, *, finished=False):
    """Project one raw room. Never derive mastery from order, read pages,
    completed tasks, a classmate's course, a recall or a standalone drill.
    """
    titles = {n["id"]: n["label"] for n in graph["nodes"]}
    # The all-course dashboard hides archived courses. In the course's own
    # history retain its grades, but never queue work for an archived course.
    view = build_portrait({"subject": dict(room, archive=False)}, docs, now, {"subject": graph})
    by_id = {p["graphId"]: p for c in view["courses"] for p in c["points"] if p.get("graphId")}
    pages = _locations(room, docs, graph)
    refs = _references(graph,pages)
    wiki = graph.get("mode")=="wiki"
    topic_units = {ident: unit["title"] for unit in units(graph) for ident in unit["topics"]}
    focus = {ident:index for index,ident in enumerate(topic_units)}
    position = room.get("learning", {}).get("position") or {}
    discussed = _discussion(graph,room,refs)
    active = _focused(position,refs,discussed)
    active_id = active["id"] if active else None
    points = {}
    review_refs = {}
    for node in graph["nodes"]:
        key = node["id"]
        p = by_id.get(key, {})
        available = refs[key]
        review = p.get("reviewRef")
        exact = next((r for r in available if review and _page(r) == _page(review)), None)
        resume = active["ref"] if active_id==key else None
        ref = (resume if wiki else exact) or exact or resume or next(iter(available),None)
        level = p.get("level", 0)
        can_review = bool(exact and p["canReview"])
        if can_review:
            review_refs[key] = exact
        points[key] = dict(
            level=level, label=LEVELS[level], verified=level >= 3, mastered=level == 5,
            attempts=p.get("attempts", 0), independent=p.get("independent", 0),
            risk=p.get("risk", False), focus=p.get("focus", ""), last=p.get("last", ""),
            helped=p.get("helped", 0), selfReport=p.get("selfReport", False),
            current=bool(resume),
            at=p.get("at", ""), reviewDue=bool(can_review and p["reviewDue"]),
            due=p.get("due", ""), intervalAt=p.get("intervalAt", ""),
            canReview=can_review, concept=p["name"] if can_review else "",
            eligible=bool(ref), missing=[], ref=ref,
        )

    visited = set(discussed) | {ident for ident,point in points.items() if point["verified"]}
    if active_id is not None:
        visited.add(active_id)
    needed = set()
    for before, after in _prerequisites(graph):
        if not points[before]["verified"] and (not wiki or before not in visited):
            points[after]["missing"].append(before)
            if points[after]["eligible"]:
                needed.add(before)

    next_core = next((ident for ident in focus if ident not in visited and points[ident]["eligible"]),None)
    if next_core and points[next_core]["missing"]:
        next_core = None
    choices = []
    for i, (key, point) in enumerate(points.items()):
        point["reason"] = _reason(point, titles)
        if not point["eligible"]:
            continue
        if point["reviewDue"]:
            rank, kind = 0, "review"
        elif wiki or point["missing"]:
            continue
        elif point["level"] < 3 or point["risk"]:
            rank = 1 if key in needed else 2 if point["risk"] else 3
            kind = "verify" if point["canReview"] else "learn"
            if rank==3 and focus and key!=next_core:
                continue
        elif point["level"] == 3 and point["canReview"]:
            rank, kind = 4, "transfer"
        else:
            continue
        choices.append((rank, point["due"] if rank == 0 else "",
                        focus.get(key,len(focus)) if rank == 3 else 0, not point["current"], i, key, kind))

    next_lesson = None
    can_continue = not (room.get("quiz") or finished or room.get("archive"))
    if wiki:
        within, key = None, None
        if can_continue:
            within = _within_topic(active,refs,docs,load)
            key = active_id if within else _next_topic(focus or points,points,visited)
        if key:
            unit = topic_units.get(key,"")
            reason = "接着讲这个知识点的下一小步。" if within else points[key]["reason"]
            next_lesson = dict(id=key,label=titles[key],kind="step" if within else "learn",unit=unit,
                               reason=reason,ref=within or points[key]["ref"],concept="",canReview=False)
        next_core = key if key in focus and key!=active_id else None
    recommendation = next_lesson
    if choices and can_continue:
        _, _, _, _, _, key, kind = min(choices)
        p = points[key]
        unit = topic_units.get(key, "")
        reason = f"先抓住「{unit}」里的这个核心概念。" if unit and kind == "learn" and p["level"] == 0 else p["reason"]
        recommendation = dict(id=key, label=titles[key], kind=kind, reason=reason, unit=unit,
                              ref=review_refs[key] if kind == "review" else p["ref"],
                              concept=p["concept"], canReview=p["canReview"])
    for ident in focus:
        points[ident]["pathState"] = ("current" if ident==active_id else "visited" if ident in visited
                                      else "next" if ident==next_core else "locked")
    summary = {field: sum(p[field] for p in points.values())
               for field in ("verified", "mastered", "eligible", "reviewDue")}
    summary["topics"] = len(points)
    return dict(points=points, next=recommendation, nextLesson=next_lesson, summary=summary, focus=active,
                pathProgress=dict(active=active_id,next=next_core,visited=sum(ident in visited for ident in focus)))
