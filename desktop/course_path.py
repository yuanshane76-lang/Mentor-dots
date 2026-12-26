"""A sequence of study units over verified concepts, independent of prerequisite edges."""
from bisect import bisect_right
from collections import defaultdict
import re

from course_graph import _INSTRUCTION, _key, _plain, _title

MAX_UNITS = 8
MAX_FOCUS = 5
MAX_CATALOG = 160
_NUMBERED = re.compile(r"^([1-9]\d?)[.、]?\s+([A-Z\u3400-\u9fff][^。！？!?.]{1,70})$")
_REFERENCES = re.compile(r"^(?:references|bibliography|acknowledg(?:e)?ments|参考文献|致谢)$", re.I)
_INTRO = re.compile(r"^(?:abstract|introduction|background|motivation|摘要|引言|绪论|背景|研究动机)\b", re.I)
_TRAINING = re.compile(r"^(?:training|implementation details|训练|实现细节)\b", re.I)
_EVALUATION = re.compile(r"评[价估测]|结果|实验|指标|泛化|evaluation|metrics?|results?|experiments?", re.I)
_METHOD = re.compile(r"^(?:methods?|approach|model architecture|model design|方法|模型架构)", re.I)
_SECTION_NAMES = {"model architecture": "模型架构", "results": "主要结果", "conclusion": "结论与延伸"}


def _name(node):
    return re.sub(r"^the ", "", _key(node["label"]))


def _heading_ref(node):
    return next((ref for ref in node["refs"] if _key(_title(ref["quote"])) == _name(node)), None)


def units(graph, mapping=None):
    """Omit stale members after publication, concept merging, or manual edits."""
    names = {node["id"]: _name(node) for node in graph["nodes"] if node["refs"]}
    result, used = [], set()
    for unit in graph.get("studyPath", ()):
        topics = []
        for original in unit["topics"]:
            ident = mapping.get(original, original) if mapping else original
            if ident in names and names[ident] not in used:
                used.add(names[ident])
                topics.append(ident)
        if topics:
            result.append(dict(title=unit["title"], outcome=unit.get("outcome", ""), topics=topics))
    return result


def priorities(graph):
    return {ident: index for index, ident in enumerate(ident for unit in units(graph) for ident in unit["topics"])}


def _headings(pages):
    # A consecutive top-level sequence avoids mistaking table numbers for headings.
    headings = []
    for page, lines in enumerate(pages, 1):
        for line, raw in enumerate(lines):
            title = _plain(raw)
            if _REFERENCES.fullmatch(title):
                if len(headings) >= 2:
                    return headings + [((page, line), None)]
                return []
            match = _NUMBERED.fullmatch(title)
            if match and int(match[1]) == len(headings) + 1 and not _INSTRUCTION.search(title):
                headings.append(((page, line), match[2]))
    return headings if len(headings) >= 2 else []


def _representatives(nodes, limit):
    themes = defaultdict(list)
    for node in nodes:
        themes[_key(node.get("chapter") or node["label"])].append(node)
    first = [group[0] for group in themes.values()]
    if len(first) > limit:
        return [first[i * (len(first) - 1) // (limit - 1)] for i in range(limit)]
    return (first + [node for node in nodes if node not in first])[:limit]


def derive(graph, documents):
    """Give older Wikis a usable outline from their citations and the source headings."""
    sections, overview = {}, {}
    for plan, pages in documents:
        overview[plan["id"]] = plan.get("goal") == "overview"
        headings = _headings(pages)
        if headings:
            sections[plan["id"]] = ([point for point, _ in headings], [title for _, title in headings])
    # Prefer the occurrence whose citation is the actual heading when multiple
    # extraction windows emitted the same name. The underlying IDs stay intact.
    canonical = {}
    for node in graph["nodes"]:
        if not node["refs"]:
            continue
        name = _name(node)
        exact = _heading_ref(node)
        if name not in canonical or (exact is not None and canonical[name][1] is None):
            canonical[name] = node, exact
    grouped = defaultdict(list)
    for node in graph["nodes"]:
        if not node["refs"] or canonical[_name(node)][0] is not node:
            continue
        ref = canonical[_name(node)][1] or node["refs"][0]
        doc = ref["doc"]
        if doc in sections:
            positions, titles = sections[doc]
            index = bisect_right(positions, (ref["page"], ref.get("line", 0))) - 1
            title = titles[index] if index >= 0 else ""
            if title is None or (overview[doc] and _TRAINING.match(title)):
                continue
            if not title or _INTRO.match(title):
                title, index = "问题与动机", -1
                if _EVALUATION.search(node.get("chapter", "")):
                    index = next((i for i,t in enumerate(titles) if t and _EVALUATION.search(t)), None)
                    if index is None:
                        continue
                    title = titles[index]
            group = (doc, index, title)
        else:
            title = node.get("chapter") or "核心概念"
            group = (doc, 0, title)
        grouped[group].append((node,ref))
    doc_order = {doc: index for index, doc in enumerate(dict.fromkeys(doc for doc, _, _ in grouped))}
    assembled = []
    for (doc,index,title), items in sorted(grouped.items(), key=lambda item: (doc_order[item[0][0]], item[0][1])):
        if doc in sections and index != -1:
            items = sorted(items,key=lambda item: (item[1]["page"],item[1].get("line",0)))
        limit = 3 if index == -1 or (overview.get(doc) and not _METHOD.match(title)) else MAX_FOCUS
        candidates = [node for node,_ in items]
        if overview.get(doc) and _EVALUATION.search(title):
            candidates = [node for node in candidates if _EVALUATION.search(
                node["label"] + " " + node.get("chapter", ""))] or candidates
        focus = _representatives(candidates,limit)
        assembled.append(dict(title=_SECTION_NAMES.get(_key(title),title), outcome="",
                              topics=[node["id"] for node in focus]))
        if len(assembled) == MAX_UNITS:
            break
    return assembled


def catalogue(graph):
    nodes = {node["id"]: node for node in graph["nodes"] if node["refs"]}
    sequence = list(dict.fromkeys([*priorities(graph), *nodes]))[:MAX_CATALOG]
    return [nodes[ident] for ident in sequence]


def named_topic(graph, text):
    candidates = [node for node in graph["nodes"] if node["refs"]]
    common, text = [], _key(text)
    for node in candidates:
        for label in (_name(node), *map(_key,node.get("aliases", ()))):
            if len(label) >= 2 and label in text and re.search(
                    r"(?<![a-z0-9])" + re.escape(label) + r"(?![a-z0-9])",text):
                common.append((len(label),node["id"]))
    longest = max((length for length,_ in common),default=0)
    matches = {ident for length,ident in common if length==longest}
    if len(matches)==1:
        return next(iter(matches))
    options = [node for node in candidates if node["id"] in matches]
    if len({_name(node) for node in options})==1:
        anchored = [node["id"] for node in options if _heading_ref(node)]
        if len(anchored)==1:
            return anchored[0]


def discussion_point(graph, turn, position, topic, reply):
    """Record a discussed concept, independent of assessment or completion."""
    candidates = [node for node in graph["nodes"] if node["refs"]]
    explicit = turn.get("focus_topic")
    if any(node["id"] == explicit for node in candidates):
        return explicit

    if turn["op"] == "chat" and turn.get("lesson_direction") in (None,"ask"):
        requested, taught = named_topic(graph,turn.get("question","")), named_topic(graph,topic)
        if taught and (not requested or taught==requested):
            return taught
        return requested if requested and named_topic(graph,reply)==requested else None
    if position and turn.get("lesson_direction") in ("start","continue","point","example","stuck"):
        location = (position.get("doc"),position.get("page"),position.get("i"))
        at = [node["id"] for node in candidates if any((ref["doc"],ref["page"],ref.get("line"))==location
                                                        for ref in node["refs"])]
        if len(at)==1:
            return at[0]
        selected = named_topic(graph,topic)
        if selected in at:
            return selected
    return None


def from_agent(values, shown):
    """Resolve task-local indices to real concepts. A unit creates no graph edge."""
    if not isinstance(values, list) or not 1 <= len(values) <= MAX_UNITS:
        raise ValueError(f"学习主线需要 1 至 {MAX_UNITS} 个主题。")
    result, picked = [], set()
    for unit in values:
        if not isinstance(unit, dict) or unit.keys() != {"title", "outcome", "topics"}:
            raise ValueError("请为每个主题填写标题、学完能做什么，以及知识点编号。")
        title, outcome, selected = unit["title"], unit["outcome"], unit["topics"]
        if not all(isinstance(text, str) and 0 < len(text.strip()) <= limit and not _INSTRUCTION.search(text)
                   for text, limit in ((title, 48), (outcome, 180))):
            raise ValueError("请用简短文字写主题标题和可检验的学习结果。")
        if not isinstance(selected, list) or not 1 <= len(selected) <= MAX_FOCUS:
            raise ValueError(f"每个主题选 1 至 {MAX_FOCUS} 个能支撑学习结果的知识点。")
        ids = []
        for index in selected:
            if type(index) is not int or not 1 <= index <= len(shown):
                raise ValueError("知识点编号需要来自本轮课程本体返回的清单。")
            node = shown[index-1]
            label = _name(node)
            if label in picked:
                raise ValueError("同一个知识点只在最合适的主题里出现一次。")
            picked.add(label)
            ids.append(node["id"])
        result.append(dict(title=_plain(title), outcome=_plain(outcome), topics=ids))
    return result
