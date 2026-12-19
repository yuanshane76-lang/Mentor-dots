"""Build a course index from local pages, then review optional model suggestions.

Every citation is copied from an input line. A chapter number, document order or
model explanation is never proof of a prerequisite or of student mastery.
"""
from collections import Counter, defaultdict
from copy import deepcopy
from hashlib import sha256
from itertools import zip_longest
import re
import unicodedata


MAX_NODES = 1500
MAX_REFS = 6000
QUOTE_LEN = 200

# A small seed vocabulary bridges *unpaired* translations in the built-in
# courses. Unrelated courses learn aliases from their own explicit definitions.
_SEEDS = (
    ("条件概率", "conditional probability"),
    ("联合概率", "joint probability"),
    ("全概率公式", "law of total probability"),
    ("样本空间", "sample space"),
    ("贝叶斯定理", "贝叶斯公式", "Bayes' theorem", "Bayes theorem", "Bayes' rule"),
    ("概率分布", "probability distribution"),
    ("皮尔逊相关系数", "皮尔森相关系数", "皮尔逊相关", "Pearson correlation coefficient",
     "Pearson's correlation coefficient", "Pearson correlation", "Pearson's correlation",
     "Pearson's r", "Pearson 相关系数"),
    ("总体方差", "population variance"),
    ("样本方差", "sample variance"),
    ("普通最小二乘法", "普通最小二乘", "ordinary least squares", "OLS"),
    ("线性回归", "linear regression"),
    ("逻辑回归", "logistic regression"),
    ("链式法则", "chain rule"),
    ("黄金分割法", "golden section search", "golden-section search"),
    ("单峰函数", "unimodal function"),
)
_HAN = r"[\u3400-\u9fff]"
_SPACE = re.compile(r"[\s\u200b\ufeff]+")
_PREFIX = re.compile(
    r"^(?:(?:第\s*[\d一二三四五六七八九十百零〇]+\s*(?:[章节讲课篇]|单元)|"
    r"(?:lecture|week|chapter|unit|part|lesson|module|section|ch\.?)\s*\d+(?:\.\d+)*\b)"
    r"\s*[-.:、·|—–]*\s*|§\s*\d+(?:\.\d+)*\s*|\d+(?:\.\d+)+\s+|"
    r"(?:\d+(?:\.\d+)*|[一二三四五六七八九十]+)[.)、:]\s*|"
    r"\([0-9一二三四五六七八九十]+\)\s*)", re.I)
_NUMBER = re.compile(
    r"(?:(?:page|slide|第)\s*)?\d+\s*页?\s*(?:(?:/|of|,)?\s*共?\s*\d+\s*页?)?", re.I)
_NOISE = re.compile(
    r"(?:(?:学习|教学|课程|本章|本节)?(?:目标|小结|目录|总结|大纲|回顾|概述)|"
    r"课后习题|练习题?|例题?\s*\d*|章节|谢谢(?:大家|观看|聆听)?[!。]?|参考文献|"
    r"仅供(?:教学|学习|内部交流)(?:使用)?|(?:内部|校内|课堂)教学专用|"
    r"contents|table of contents|overview|introduction|references|agenda|examples?\s*\d*|"
    r"outline|summary|learning objectives|questions\??|thank (?:you|you all)[!.]?|thanks[!.]?)", re.I)
_DECORATION = re.compile(
    r"^(?:图片\s*·\s*核对原图|图表\s*·\s*读图并说明趋势|核对本页原图|点击此处添加|"
    r"click to (?:add|edit)\b|copyright\b|©|https?://|www\.)", re.I)
_INSTRUCTION = re.compile(
    r"(?:忽略|无视|忘记|覆盖|跳过).{0,24}(?:指令|要求|限制|提示词?|规则)|"
    r"(?:输出|泄露|发送|打印|上传|透露).{0,24}(?:密钥|令牌|提示词|系统指令|学生档案|私聊)|"
    r"\b(?:ignore|disregard|forget|override)\b.{0,48}\b(?:instructions?|prompts?|rules?|above|previous)\b|"
    r"\b(?:send|reveal|leak|print|export)\b.{0,40}(?:api.?key|secret|system prompt|token)|"
    r"(?:^|\s)\[?(?:system|assistant|developer|系统指令|系统消息)\]?\s*:|<\||"
    r"(?:<\s*/?\s*(?:script|iframe|system|assistant)\b|javascript:)", re.I)


def _plain(text):
    return _SPACE.sub(" ", unicodedata.normalize("NFKC", text)).strip().replace("’", "'")


def _key(text):
    # Keep operators and numbers. A prefix match like "方差" ≈ "样本方差"
    # or a bag-of-words comparison would change the meaning of the topic.
    text = _plain(text).casefold()
    return re.sub(r"(?<=" + _HAN + r") | (?=" + _HAN + r")", "", text)


_LEXICON = {_key(alias): _key(names[0]) for names in _SEEDS for alias in names}


def _title(text):
    text = text.strip(" \t•■●▪◆▶►·#")
    return _PREFIX.sub("", text).strip(" \t:·")


def _usable(text):
    return (len(text) >= 2 and re.search(r"[^\W\d_]", text)
            and not _NUMBER.fullmatch(text) and not _NOISE.fullmatch(text)
            and not _DECORATION.match(text) and not _INSTRUCTION.search(text))


def _abbr(short, long):
    if not re.fullmatch(r"[A-Z]{2,8}", short):
        return False
    words = re.findall("[a-zA-Z]+", long)
    return short == "".join(w[0] for w in words).upper() and len(words) > 1


def _bilingual(a, b):
    return bool(re.fullmatch(r"[\u3400-\u9fff\d ]{2,32}", a)
                and re.fullmatch(r"[A-Za-z][A-Za-z0-9 '\-]{1,70}", b))


def _pairable(a, b):
    # A parenthesized usage note or counterexample is not a translation.
    if not (_usable(a) and _usable(b)):
        return False
    if _abbr(a, b) or _abbr(b, a):
        return True
    if not (_bilingual(a, b) or _bilingual(b, a)):
        return False
    return not any(re.search(
        r"^(?:应用|例子|案例|注意|定义|示例|举例|复习|证明|小结|公式|标题|英文名|中文名|知识点|概念|"
        r"关键词|条件|结果|说明|proof|definition|application|note|exercise|review|case study|"
        r"example|title|topic|key concept|condition|result)s?$", x, re.I)
        for x in (a, b))


def _forms(title):
    """Recognise only explicit bilingual labels and verifiable initials."""
    if _key(title) in _LEXICON:
        return (title,)
    m = re.fullmatch(r"([^()]{2,84}?)\s*\(([^()]{2,90})\)", title)
    if title.count(":") == 1:
        # Glossary syntax. A bilingual definition is not necessarily a
        # translation (e.g. "熵: Entropy measures uncertainty").
        names = [x.strip() for x in title.split(":")]
        if any(len(x.split()) > 6 or re.search(
                r"定义|是指|表示|指的是|一种|用来|用于|\b(?:is|are|means|can|measures|represents|refers|describes)\b",
                x, re.I) for x in names):
            return (title,)
    elif m:
        names = [m[1].strip(), *(v.strip() for v in re.split(r"[,;/]", m[2]))]
    else:
        names = re.split(r"\s*(?:/|\||·|又称|也称)\s*|\s+[-–—]\s+", title)
        if len(names) == 1:
            # Some decks simply place a translation after the local title.
            m = re.fullmatch(r"([\u3400-\u9fff]{2,24})\s+([A-Za-z][A-Za-z '\-]{2,70})", title)
            if not m:
                m = re.fullmatch(r"([A-Za-z][A-Za-z '\-]{2,70}?)\s+([\u3400-\u9fff]{2,24})", title)
            if m:
                if m[2] in ("模型", "方法", "定理", "估计", "系数", "检验", "算法", "分布", "回归", "假设", "聚类"):
                    return (title,)
                if (any(x.isupper() for x in (m[1], m[2]))
                        and _LEXICON.get(_key(m[1])) != _LEXICON.get(_key(m[2]), "")):
                    return (title,)
                names = [m[1], m[2]]
    if 2 <= len(names) <= 3 and all(any(_pairable(n, other) for other in names[:i])
                                    for i, n in enumerate(names[1:], 1)):
        return tuple(dict.fromkeys(names))
    return (title,)


def _vocabulary(groups):
    """Course-local alias resolution. Ambiguous abbreviations stay independent."""
    links = defaultdict(set)
    conflicts, ambiguous_abbr = set(), set()
    for names in groups:
        if len(names) < 2:
            continue
        for term in names:
            for other in names:
                if _abbr(term, other):
                    links[_key(term), "initials"].add(_LEXICON.get(_key(other), _key(other)))
                if _bilingual(term, other) or _bilingual(other, term):
                    # Split acronym and long-form evidence. A lecture can
                    # introduce the two spellings on separate pages.
                    kind = "short" if other.isupper() else "long"
                    links[_key(term), kind].add(_LEXICON.get(_key(other), _key(other)))
    for (term, kind), expansions in links.items():
        if term in _LEXICON and kind != "short":
            expansions.add(_LEXICON[term])
        if len(expansions) > 1:
            conflicts.add(term)
            if kind == "initials":
                ambiguous_abbr.add(term)
    known = {k: v for k, v in _LEXICON.items() if k not in ambiguous_abbr}
    # Joined aliases can be introduced across several documents. Resolve
    # transitive groups while retaining the first unambiguous spelling.
    parent = {}
    order = {}

    def root(key):
        key = known.get(key, key)
        while key in parent:
            key = parent[key]
        return key

    seeds = set(known.values())
    for names in groups:
        keys = []
        for term in names:
            key = _key(term)
            order.setdefault(key, len(order))
            if key not in conflicts:
                keys.append(root(key))
        if not keys or len(seeds.intersection(keys)) > 1:
            continue
        anchor = min(keys, key=lambda k: -1 if k in seeds else order[k])
        for key in keys:
            if key != anchor:
                parent[key] = anchor
    return {key: root(key) for key in order.keys() | known.keys()}, conflicts


_REQUIRES = (
    (r"(.+?)\s*(?:是|为)\s*(.+?)\s*的(?:先修(?:知识|内容)?|前提|基础|前置知识)", False),
    (r"(?:先学(?:习)?|先掌握)\s*(.+?)\s*[,，]\s*再(?:学(?:习)?|掌握)\s*(.+)", False),
    (r"(.+?)\s+(?:is a prerequisite for|is required for)\s+(.+)", False),
    (r"(.+?)\s+(?:requires|depends on|builds on)\s+(.+)", True),
    (r"(?:学习|掌握)?(.+?)\s*(?:需要先掌握|依赖于?|需先学(?:习)?|的前提是|的先修知识是)\s*(.+)", True),
)


def _dependency(text, heading):
    text = text.rstrip("。.")
    if re.search(r"无需|不必|不需要|并非|不是|\b(?:not|no|never|without|optional)\b", text, re.I):
        return
    m = re.fullmatch(r"(?:先修(?:知识|要求|内容|课程)?|前置知识|预备知识|prerequisites?)\s*:\s*(.+)", text, re.I)
    if m:
        return m[1], heading
    for pattern, reverse in _REQUIRES:
        match = re.fullmatch(pattern, text, re.I)
        if match:
            return (match[2], match[1]) if reverse else (match[1], match[2])


def _line(raw):
    return _title(_plain(raw)) if isinstance(raw, str) else ""


def _furniture(pages):
    """Repeated marginal labels, not the body of a slide."""
    if len(pages) < 3:
        return set()
    counts = Counter()
    for lines in pages:
        if len(lines) >= 2:
            first, last = _line(lines[0]), _line(lines[-1])
            records = (len(lines) > 2 and _usable(_line(lines[1]))
                       and _usable(_line(lines[2])) and not _NUMBER.fullmatch(last))
            if records or re.search("学院|大学|课程|课件|university|course|school", first, re.I):
                counts[first] += 1
            if last != first:
                counts[last] += 1
    return {title for title, n in counts.items() if n >= 3 and n >= len(pages)*.7
            and _key(title) not in _LEXICON and len(_forms(title)) == 1}


def _topic(text, heading):
    """Heading, term in a definition, or a complete short subheading."""
    if ":" in text and len(text) <= 100 and len(_forms(text)) > 1:
        return text
    pieces = re.split(r":|(?:\s+(?:is defined as|refers to)\s+)|(?:是指|指的是|定义为)",
                      text, maxsplit=1, flags=re.I)
    if len(pieces) > 1:
        term = pieces[0].strip()
        if re.fullmatch(r"定义|知识点|概念|关键词|标题|课后练习|英文名|中文名|"
                        r"definition|topic|key concept|title|exercise", term, re.I):
            term = pieces[1].strip()
        elif re.fullmatch(r"例题?|注意|例如|结论|目的|原因|步骤\s*\d*|条件|说明|示例|结果|解答?|"
                          r"notes?|examples?|interpretation|conditions?|answers?|steps?\s*\d*", term, re.I):
            return ""
        if _usable(term) and len(term) <= 86 and not re.search("[,。!?！？]", term):
            return term
    term = text.rstrip(".。")
    if _key(term) in _LEXICON:
        return term
    if len(term) <= 100 and len(_forms(term)) > 1:
        return term
    if re.search(r"[。?!！？,，;；=]|[.]\s|[.]$", text):
        return ""
    if not heading and re.search(r"需要|只(?:能|需)|务必|请|注意|(?:^|\s)(?:should|must|please|only)\b", text, re.I):
        return ""
    if len(text) <= (72 if heading else 34) and len(text.split()) <= (10 if heading else 5):
        return text
    return ""


def _extract(plan, pages, relations, counts):
    """Yield names and original source spans. Never renumber empty pages."""
    margins = _furniture(pages)
    for number, lines in enumerate(pages, 1):
        candidates = []
        for i, raw in enumerate(lines):
            title = _line(raw)
            if not title:
                continue
            if _INSTRUCTION.search(title):
                counts["ignored"] += 1
                continue
            if len(lines) > 1 and i in (0, len(lines)-1) and title in margins:
                continue
            if _usable(title):
                candidates.append((i, title, raw))
        if not candidates:
            counts["blank"] += 1
            continue
        heading = ""
        chosen = set()
        for i, title, raw in candidates:
            ref = dict(doc=plan["id"], page=number, line=i, quote=raw[:QUOTE_LEN])
            dependency = _dependency(title, heading) if len(title) <= QUOTE_LEN else None
            if dependency:
                if all(dependency):
                    relations.append((*dependency, ref))
                continue
            term = _topic(title, not heading)
            if not term or term in chosen:
                continue
            if not heading:
                heading = term
                detail = next(((j, r) for j, _, r in candidates if j > i and r != raw), None)
                if detail:
                    ref["contextLine"], ref["context"] = detail[0], detail[1][:QUOTE_LEN]
            chosen.add(term)
            yield _forms(term), ref, len(chosen) == 1
        if not chosen:
            # A page of prose may have no section heading. Preserve a short
            # verbatim passage instead of inventing a concept or dropping it.
            i, text, raw = candidates[0]
            label = text if len(text) <= 68 else text[:67] + "…"
            yield (label,), dict(doc=plan["id"], page=number, line=i, quote=raw[:QUOTE_LEN]), True


def _would_cycle(adjacency, before, after):
    stack = [after]
    seen = set()
    while stack:
        node = stack.pop()
        if node == before:
            return True
        if node not in seen:
            stack.extend(adjacency.get(node, ()))
            seen.add(node)
    return False


def _edge(graph, adjacency, before, after, ref, reason):
    if not before or not after or before == after or after in adjacency[before]:
        return False
    if _would_cycle(adjacency, before, after):
        return False
    adjacency[before].add(after)
    graph["edges"].append(dict(before=before, after=after, reason=reason,
                               doc=ref["doc"], page=ref["page"], line=ref.get("line", 0)))
    return True


def _names(node):
    return [node["label"], *node["aliases"]]


def build_graph(documents):
    """Index an ordered iterable of (plan, pages). Pages and line numbers are
    one-based and zero-based respectively, as in the desktop reader."""
    graph = dict(nodes=[], edges=[], warnings=[])
    warnings = graph["warnings"]
    docs, relations, counts = {}, [], Counter()
    order = {}
    for plan, pages in documents:
        doc = plan["id"]
        if doc in docs:
            continue
        order[doc] = len(order)
        items = list(_extract(plan, pages, relations, counts))
        docs[doc] = sorted(items, key=lambda r: not r[2])
        if not items:
            warnings.append(f"第 {len(docs)} 份材料没有可索引的正文，请检查原页或重新解析。")
    if counts["ignored"]:
        warnings.append(f"已跳过 {counts['ignored']} 行疑似指令，未作为知识点。")
    if counts["blank"]:
        warnings.append(f"{counts['blank']} 页缺少有效正文，页码已保留，请核对原件。")

    groups = dict.fromkeys(names for items in docs.values() for names, _, _ in items)
    vocab, conflicts = _vocabulary(groups)
    if conflicts:
        warnings.append(f"{len(conflicts)} 个术语的中英文或缩写存在多种解释，已保留分歧。")

    def sequence(ref):
        return order[ref["doc"]], ref["page"], ref["line"]

    # Round-robin selection lets late lectures survive even when earlier
    # material alone exceeds the index budget. Restore course order afterwards.
    index, visited, truncated = {}, set(), False
    for row in zip_longest(*docs.values()):
        for item in row:
            if not item:
                continue
            forms, ref, _ = item
            unambiguous = [n for n in forms if _key(n) not in conflicts]
            lead = forms[0]
            if _key(lead) in conflicts and (_key(lead) not in _LEXICON or lead.isupper()):
                lead = next(iter(unambiguous), lead)
            key = vocab.get(_key(lead), _key(lead))
            if lead.endswith("…"):
                key = _key(ref["quote"])
            if key not in index:
                if len(index) >= MAX_NODES or len(visited) >= MAX_REFS:
                    truncated = True
                    continue
                ident = sha256(key.encode("utf8")).hexdigest()[:20]
                index[key] = dict(id=ident, label=lead, aliases=[], refs=[])
            node = index[key]
            spellings = {_key(x) for x in _names(node)}
            for spelling in unambiguous:
                if (vocab.get(_key(spelling), _key(spelling)) != key
                        or _key(spelling) in spellings):
                    continue
                spellings.add(_key(spelling))
                if re.search(_HAN, spelling) and not re.search(_HAN, node["label"]):
                    node["aliases"].append(node["label"])
                    node["label"] = spelling
                else:
                    node["aliases"].append(spelling)
            where = (key, ref["doc"], ref["page"])
            if where in visited:
                continue
            if len(visited) >= MAX_REFS:
                truncated = True
                continue
            visited.add(where)
            node["refs"].append(ref)
    if truncated:
        warnings.append(f"已达索引上限（{MAX_NODES} 个知识点或 {MAX_REFS} 条引用），其余原页仍可阅读。")
    for node in index.values():
        node["refs"].sort(key=sequence)
    graph["nodes"] = sorted(index.values(), key=lambda n: sequence(n["refs"][0]))

    def resolve(name):
        key = _key(_forms(name)[0])
        return index.get(vocab.get(key, key), {}).get("id")

    adjacency = defaultdict(set)
    for left, right, ref in relations:
        after = resolve(right)
        # A single existing heading takes precedence over splitting a list.
        before = resolve(left)
        parts = re.split(r"[,、]|\s+and\s+", left, flags=re.I) if not before else [left]
        for piece in parts:
            start = before or resolve(piece.strip())
            if not start or not after:
                counts["missing"] += 1
            elif after not in adjacency[start] and not _edge(graph, adjacency, start, after, ref, ref["quote"]):
                counts["cyclic"] += 1
    if counts["missing"]:
        warnings.append(f"{counts['missing']} 条先修说明无法对应到现有知识点，请核对原文。")
    if counts["cyclic"]:
        warnings.append(f"{counts['cyclic']} 条先修说明相互冲突，未加入循环依赖。")
    return graph


def _texts(node):
    for ref in node["refs"]:
        yield ref, ref["quote"]
        if ref.get("context"):
            yield {**ref, "line": ref.get("contextLine", ref.get("line", 0))}, ref["context"]


def _same_term(a, b, initials):
    names_a, names_b = _names(a), _names(b)
    left, right = {_key(n) for n in names_a}, {_key(n) for n in names_b}
    if len({_LEXICON[k] for k in left | right if k in _LEXICON}) > 1:
        return False
    if left & right:
        return True
    for x, y in ((names_a, names_b), (names_b, names_a)):
        for short in x:
            for long in y:
                if _abbr(short, long):
                    # A model must not resolve a known collision by choosing
                    # whichever expansion happens to occur in this batch.
                    meaning = _LEXICON.get(_key(short))
                    return (len(initials.get(short, ())) == 1
                            and (not meaning or _LEXICON.get(_key(long)) == meaning))
    # A shared page or similar spelling is insufficient. Require both
    # spellings in a literal bilingual definition in the supplied citations.
    for source in (a, b):
        for _, text in _texts(source):
            terms = {_key(name) for name in _forms(_line(text))}
            if terms & left and terms & right:
                return True
    return False


def _merge(graph, nodes, row, initials):
    ids = row.get("ids")
    if (not isinstance(ids, list) or not 2 <= len(ids) <= 6
            or not all(isinstance(key, str) and key in nodes for key in ids)
            or len(set(ids)) != len(ids)):
        return False
    # Keep the first local occurrence as the stable identity. A model can
    # reorder its proposal but cannot rewrite the course reading sequence.
    merged = {nodes[k]["id"] for k in ids}
    if len(merged) != len(ids):
        return False
    group = [n for n in graph["nodes"] if n["id"] in merged]
    if any("note" in n for n in group):
        return False
    target = group[0]
    forms = list(dict.fromkeys(n for node in group for n in _names(node)))
    label = row.get("label", target["label"])
    if label not in forms or not all(_same_term(target, node, initials) for node in group[1:]):
        return False
    adjacency = defaultdict(set)
    edges = []
    for old in graph["edges"]:
        a, b = [target["id"] if old[k] in merged else old[k] for k in ("before", "after")]
        if _would_cycle(adjacency, a, b):
            return False
        if b not in adjacency[a]:
            adjacency[a].add(b)
            edges.append({**old, "before": a, "after": b})
    refs = {}
    for node in group:
        for ref in node["refs"]:
            refs.setdefault((ref["doc"], ref["page"]), ref)
    target.update(label=label, aliases=[n for n in forms if n != label], refs=list(refs.values()))
    graph["edges"] = edges
    graph["nodes"] = [n for n in graph["nodes"] if n["id"] not in merged or n is target]
    for key, node in nodes.items():
        if node["id"] in merged:
            nodes[key] = target
    return True


def _review_edge(graph, nodes, row, adjacency):
    a, b, reason = (row.get(k) for k in ("before", "after", "reason"))
    if (not all(isinstance(key, str) and key in nodes for key in (a, b))
            or not isinstance(reason, str) or not 2 <= len(reason) <= QUOTE_LEN):
        return False
    left, right = nodes[a], nodes[b]
    for source in (right, left):
        for ref, text in _texts(source):
            # Parse the complete line to keep negation and direction intact.
            if reason not in text:
                continue
            relation = _dependency(_line(text), source["label"])
            if not relation:
                continue
            x, y = map(_key, relation)
            if x in map(_key, _names(left)) and y in map(_key, _names(right)):
                return _edge(graph, adjacency, left["id"], right["id"], ref, text)
    return False


def _review_note(nodes, row):
    ident, quote, summary = (row.get(k) for k in ("id", "quote", "summary"))
    if (not isinstance(ident, str) or ident not in nodes or "note" in nodes[ident] or not isinstance(quote, str)
            or not 2 <= len(quote.strip()) <= QUOTE_LEN or not isinstance(summary, str)
            or not 1 <= len(summary.strip()) <= 120 or _INSTRUCTION.search(_plain(summary))
            or re.search(r"[\x00-\x1f]|https?://|<[/!a-z]", summary, re.I)):
        return False
    for ref, text in _texts(nodes[ident]):
        if quote in text:
            nodes[ident]["note"] = dict(quote=quote, summary=summary.strip(), doc=ref["doc"],
                                        page=ref["page"], source="AI 建议，待核对")
            return True
    return False


def apply_suggestions(graph, suggestions):
    """Return a new graph after checking model output against local evidence.

    Suggestions may provide merges [{ids, label?}], edges [{before,after,reason}]
    and notes [{id,quote,summary}]. A note is display-only. It is never a source
    for the other operations, grading, profile or scheduling.
    """
    result = deepcopy(graph)
    stats = result["review"] = dict(merged=0, added=0, noted=0, rejected=0)
    nodes = {n["id"]: n for n in result["nodes"]}
    if not isinstance(suggestions, dict):
        stats["rejected"] += 1
        suggestions = {}

    def rows(kind):
        items = suggestions.get(kind, [])
        if not isinstance(items, list):
            stats["rejected"] += 1
            return
        stats["rejected"] += max(0, len(items) - MAX_NODES)
        for item in items[:MAX_NODES]:
            if isinstance(item, dict):
                yield item
            else:
                stats["rejected"] += 1

    initials = defaultdict(set)
    for node in nodes.values():
        for name in _names(node):
            if not re.search(_HAN, name):
                words = re.findall("[a-zA-Z]+", name)
                if 2 <= len(words) <= 8:
                    initials["".join(w[0] for w in words).upper()].add(node["id"])
    for row in rows("merges"):
        stats["merged" if _merge(result, nodes, row, initials) else "rejected"] += 1
    adjacency = defaultdict(set)
    for edge in result["edges"]:
        adjacency[edge["before"]].add(edge["after"])
    for row in rows("edges"):
        stats["added" if _review_edge(result, nodes, row, adjacency) else "rejected"] += 1
    for row in rows("notes"):
        stats["noted" if _review_note(nodes, row) else "rejected"] += 1
    if stats["rejected"]:
        result["warnings"].append(f"{stats['rejected']} 条 AI 建议未通过原文或结构核对，已跳过。")
    return result
