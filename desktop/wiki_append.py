"""Join a newly authored batch to cached topics without sharing earlier lessons."""
from collections import defaultdict
from copy import deepcopy
import re

from course_author import _ambiguous, _distinct
from course_graph import MAX_NODES, MAX_REFS, _LEXICON, _key, _would_cycle
from course_path import units


def _term(name):
    word = _key(name)
    return _LEXICON.get(word, word)


def _index(nodes):
    # A short name alone (e.g. PCA) cannot establish that two courses agree
    # on its meaning. Full names and explicit bilingual forms can match.
    terms = defaultdict(set)
    for n in nodes:
        for name in (n["label"], *n["aliases"]):
            if re.fullmatch(r"[A-Z0-9./-]{1,8}|[a-zA-Z]{1,3}", name.strip()):
                continue
            word = _term(name)
            if len(word) >= 2:
                terms[word].add(n["id"])
    return terms


def _matches(old, new):
    # Only one-to-one matches. Never let an alias chain combine two older
    # identities, or overwrite a distinction the teacher deliberately kept.
    left, right = _index(old), _index(new)
    ambiguous = _ambiguous(old + new)
    previous = {n["id"]: n for n in old}
    current = {n["id"]: n for n in new}
    targets, sources = defaultdict(set), defaultdict(set)
    for term in left.keys() & right.keys():
        if len(left[term]) != 1 or len(right[term]) != 1:
            continue
        before, = left[term]
        after, = right[term]
        # An alias common to two different titles can be a broad category.
        if term in (_term(previous[before]["label"]), _term(current[after]["label"])):
            targets[after].add(before)
            sources[before].add(after)
    for n in new:
        options = targets[n["id"]]
        if len(options) == 1:
            key, = options
            if len(sources[key]) == 1 and not _distinct(previous[key], n, ambiguous):
                yield n["id"], previous[key]


def _retain(graph, added):
    if graph.get("mode") == "wiki":
        return graph["nodes"]
    kept = []
    for n in graph["nodes"]:
        # After a local rebuild the same topic can cite both old and new pages.
        # Do not let the discarded local analysis of a new page leak back in.
        n["refs"] = [r for r in n["refs"] if r["doc"] not in added]
        if n["refs"]:
            n.update(local=True, chapter="原课件", summary=n["refs"][0]["quote"],
                     goal=f"对照原页，说明「{n['label']}」的含义。")
            kept.append(n)
    return kept


def integrate(existing, generated, added):
    """Prefer the old Wiki and its hand edits. Never mutate either snapshot."""
    added = set(added)
    prior, result = deepcopy(existing or dict(nodes=[], edges=[])), deepcopy(generated)
    old, new = _retain(prior, added), result["nodes"]
    if not new or any(not n["refs"] or any(r["doc"] not in added for r in n["refs"]) for n in new):
        raise ValueError("新增知识点的引用超出本次上传范围。")
    if any(r["doc"] not in added for r in result.get("corrections", [])):
        raise ValueError("校读稿与本次上传范围不符。")
    if any(r["doc"] in added for n in old for r in n["refs"]):
        raise ValueError("本次材料已在课程 Wiki 中，请刷新。")

    retained = {n["id"] for n in old}
    matched = dict(_matches(old, new))
    mapped = {}
    nodes = list(old)
    for n in new:
        key = n["id"]
        if key in mapped:
            raise ValueError("本次知识点编号重复。")
        target = matched.get(key)
        if target is None:
            nodes.append(n)
            mapped[key] = key
            continue
        mapped[key] = target["id"]
        names = [target["label"], *target["aliases"], n["label"], *n["aliases"]]
        target["aliases"] = list(dict.fromkeys(names))[1:]
        target["refs"].extend(n["refs"])
        if target.get("local") and not target.get("edited"):
            for field in ("chapter", "summary", "goal"):
                target[field] = n[field]
            target.pop("local")
    if len(nodes) != len({n["id"] for n in nodes}):
        raise ValueError("新旧知识点编号冲突，请重新备课。")
    if len(nodes) > MAX_NODES or sum(len(n["refs"]) for n in nodes) > MAX_REFS:
        raise ValueError(f"合并后超过 {MAX_NODES} 个知识点或 {MAX_REFS} 条引用，请拆分课程。")

    # Remap the new endpoints, leaving earlier manual prerequisites intact.
    edges = [e for e in prior["edges"] if e["before"] in retained and e["after"] in retained
             and e.get("doc") not in added]
    for e in result["edges"]:
        if e.get("suggested"):
            continue
        if (e["before"] not in mapped or e["after"] not in mapped or
                e.get("doc") not in added or e.get("ref", {}).get("doc", e["doc"]) not in added):
            raise ValueError("新增先修关系缺少本次上传依据。")
        edges.append(dict(e, before=mapped[e["before"]], after=mapped[e["after"]]))
    linked, accepted, skipped = defaultdict(set), [], 0
    for edge in edges:
        start, end = edge["before"], edge["after"]
        if end in linked[start]:
            continue
        if _would_cycle(linked, start, end):
            skipped += 1
            continue
        linked[start].add(end)
        accepted.append(edge)

    checked = set(prior.get("checked", [])) | set(mapped.values())
    warnings = (prior.get("warnings", []) if old else []) + result.get("warnings", [])
    if skipped:
        warnings.append(f"已略过 {skipped} 条会造成循环的先修关系。")
    result.update(nodes=nodes, edges=accepted, warnings=list(dict.fromkeys(warnings)), mode="wiki",
                  objective=prior.get("objective") or result.get("objective", ""),
                  corrections=prior.get("corrections", []) + result.get("corrections", []),
                  checked=[n["id"] for n in nodes if n["id"] in checked])
    if "studyPath" in prior or "studyPath" in result:
        result["studyPath"] = units(dict(result, studyPath=[*prior.get("studyPath", ()), *result.get("studyPath", ())]),
                                    mapping=mapped)
    pending = [i for i in prior.get("pendingDocs", []) if i not in added]
    if pending:
        result["pendingDocs"] = pending
    for key in ("audits", "repeated"):
        if key in prior:
            result[key] = prior[key]
    return result
