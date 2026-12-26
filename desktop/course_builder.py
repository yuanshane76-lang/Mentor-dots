"""Consent-bound course preparation. Drafts live in RAM; publication is atomic."""
from contextlib import closing
from copy import deepcopy
from dataclasses import dataclass, field
import json
import secrets
import sqlite3
import threading
import time

import course_author as author
import course_path
import page_review
import syllabus
from materials import check
from course_graph import _would_cycle


@dataclass
class Session:
    course: str
    revision: str
    route: dict
    docs: dict
    files: list
    token: str = field(default_factory=lambda: secrets.token_urlsafe(24))
    touched: float = field(default_factory=time.monotonic)
    changes: dict = field(default_factory=dict)
    groups: list = field(default_factory=list)
    nodes: list = field(default_factory=list)
    flags: list = field(default_factory=list)
    stage: str = "preview"
    ticket: str = ""
    index: int = 0
    calls: int = 0
    busy: bool = False
    picture: tuple = ()
    draft: dict = field(default_factory=dict)
    objective: str = ""

    def rows(self):
        for doc, (plan, pages) in self.docs.items():
            edited = list(pages)
            for (i, p), edit in self.changes.items():
                if doc == i:
                    new = edit["text"].splitlines()
                    edited[p-1] = pages[p-1]+new if edit["append"] else new
            yield plan, edited

    def preview(self):
        self.groups = author.segments(self.rows())
        self.ticket = secrets.token_urlsafe(20)
        n = len(self.groups)
        maximum = author.combine_calls(min(author.MAX_NODES, n*author.MAX_TOPICS))
        return dict(token=self.token, ticket=self.ticket, files=self.files, model=self.route["model"],
                    provider=self.route["providerLabel"], flags=self.flags,
                    corrected=list(self.changes.values()), maxCalls=2*n+maximum,
                    groups=[dict(doc=g[0]["doc"], start=g[0]["page"], end=g[-1]["page"],
                                 rows=author.preview(g)) for g in self.groups])

    def finish(self, graph):
        marks = set()
        for n in graph["nodes"]:
            for r in n["refs"]:
                key = (r["doc"], r["page"])
                if key in self.changes:
                    edit = self.changes[key]
                    if not edit["append"] or r["line"] >= len(self.docs[r["doc"]][1][r["page"]-1]):
                        r["corrected"] = True
                marks.add(key)
        for doc, (_, pages) in self.docs.items():
            absent = [str(i) for i in range(1,len(pages)+1) if (doc,i) not in marks]
            if absent:
                name = next(f["name"] for f in self.files if f["id"] == doc)
                graph["warnings"].append(f"{name} · 未直接引用第 { '、'.join(absent) } 页，仍可查看原文。")
        graph.update(mode="wiki", model=self.route["model"], objective=self.objective,
                     corrections=list(self.changes.values()), calls=self.calls)
        graph["studyPath"] = course_path.derive(graph, self.rows())
        self.draft = graph
        self.stage = "edit"


def edited(graph, data):
    """Accept user edits, never renderer-supplied citations, endpoints or grades."""
    result = deepcopy(graph)
    patches = data.get("edits", {})
    ids = {n["id"] for n in result["nodes"]}
    check(isinstance(patches,dict) and set(patches)<=ids,"请重新打开草稿。")
    kept = []
    for n in result["nodes"]:
        patch = patches.get(n["id"], {})
        check(isinstance(patch,dict),"请检查修改。")
        if patch.get("remove") is True:
            continue
        for key, limit in (("label",100),("goal",400),("summary",600),("chapter",120)):
            if key not in patch:
                continue
            value = patch[key]
            check(isinstance(value,str) and 0<len(value.strip())<=limit,
                  f"请填写完整，字段最多 {limit} 字。")
            if value.strip() != n[key]:
                if key == "label" and n[key] not in n["aliases"]:
                    n["aliases"].append(n[key])
                n[key] = value.strip()
                n["edited"] = True
        kept.append(n)
    check(kept,"请至少保留一个知识点。")
    original_ids = ids
    ids = {n["id"] for n in kept}
    result["nodes"] = kept
    if "studyPath" in result:
        result["studyPath"] = course_path.units(result)
    result["checked"] = [n["id"] for n in kept]
    choices = data.get("choices", [])
    suggested = result.pop("suggestions", [])
    check(isinstance(choices,list) and all(type(i) is int and 0<=i<len(suggested) for i in choices),
          "学习顺序已过期。")
    edges = result["edges"] + [dict(e, suggested=True) for i,e in enumerate(suggested) if i in choices]
    result["edges"] = [e for e in edges if {e["before"],e["after"]}<=ids]
    links = data.get("links",[])
    check(isinstance(links,list) and len(links)<=author.MAX_NODES,"新增先修关系过多。")
    seen = {}
    for e in result["edges"]:
        seen.setdefault(e["before"],set()).add(e["after"])
    for e in links:
        check(isinstance(e,dict) and e.get("before") in original_ids and e.get("after") in original_ids,"知识点已变更。")
        before,after = e["before"],e["after"]
        if before not in ids or after not in ids or after in seen.get(before,()):
            continue
        check(not _would_cycle(seen,before,after),"手动顺序形成了循环，请移除冲突的关系。")
        seen.setdefault(before,set()).add(after)
        result["edges"].append(dict(before=before,after=after,suggested=True,manual=True,
                                    reason="由学习者指定的先修顺序"))
    return result


class CourseBuilder:
    operations = {"buildStart","buildPage","buildRead","buildCorrect","buildRun","buildStop",
                  "buildApply","buildEdit"}

    def __init__(self, school, status, sender, vision):
        self.school, self.status, self.sender, self.vision = school, status, sender, vision
        self.lock = threading.RLock()
        self.jobs = {}

    def forget(self, doc):
        with self.lock:
            for k,j in list(self.jobs.items()):
                if doc in j.docs:
                    del self.jobs[k]

    def revoke(self, k):
        with self.lock:
            self.jobs.pop(k,None)

    def _guard(self, j, graph=None):
        from study_route import order
        with self.school.lock, closing(sqlite3.connect(self.school.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            state = json.loads(db.execute("SELECT body FROM school WHERE id=1").fetchone()[0])
            room = state["rooms"].get(j.course)
            check(room and not room["archive"] and room.get("outline",{}).get("revision")==j.revision,
                  "课程已更新，请重新打开备课。")
            with closing(sqlite3.connect(self.school.lib.db)) as src:
                ids = syllabus.membership(room,{r[0] for r in src.execute("SELECT id FROM docs")})
            check(ids==list(j.docs),"材料已变化，请重新打开备课。")
            with self.lock:
                check(self.jobs.get(j.course) is j and time.monotonic()-j.touched < 3600,
                      "已停止或预览已失效，请重新打开。")
                j.touched = time.monotonic()
                check(j.route["revision"]==self.status()["revision"],"模型设置已变化，请重新预览。")
                if graph is None:
                    return
                graph.pop("automatic",None)
                room.setdefault("studyOrder",{})["before"] = order(graph)
                stamp = syllabus.store(db,j.course,room,ids,graph)
                # Only retire an unconfirmed proposal. Never replace the live timetable.
                state["proposal"] = None
                state["revision"] += 1
                db.execute("UPDATE school SET body=? WHERE id=1",(json.dumps(state),))
                del self.jobs[j.course]
                return dict(revision=stamp)

    def _start(self, k, a, editing):
        view = self.school.call("courseMap",dict(k=k))
        check(not view["archive"] and view["files"],"请先恢复课程或添加课件。")
        check(view["revision"]==a.get("revision"),"课程本体已更新，请刷新。")
        lib = self.school.lib
        docs = {f["id"]:(lib.get(f["id"]), self.school.pages(f["id"])) for f in view["files"]}
        j = Session(k,view["revision"],self.status(),docs,view["files"])
        g = view["graph"]
        j.changes = {(e["doc"],e["page"]):e for e in g.get("corrections",[])}
        if editing:
            check(g.get("mode")=="wiki","请先生成课程 Wiki。")
            j.stage = "edit"
            g["suggestions"] = [e for e in g["edges"] if e.get("suggested")]
            g["edges"] = [e for e in g["edges"] if not e.get("suggested")]
            j.draft = g
            result = dict(token=j.token,draft=g,files=j.files,editing=True)
        else:
            for doc,(plan,pages) in docs.items():
                for p,lines in enumerate(pages,1):
                    reasons = page_review.inspect_page(plan,p,lines)
                    if reasons:
                        rank = page_review.priority(plan,p,lines)
                        j.flags.append(dict(doc=doc,page=p,reasons=reasons,priority=rank))
            j.flags.sort(key=lambda f:f["priority"])
            result = j.preview()
        with self.lock:
            self.jobs = {key:value for key,value in self.jobs.items() if time.monotonic()-value.touched<3600}
            self.jobs[k] = j
        self._guard(j)
        return result


    def call(self, op, k, a):
        if op in ("buildStart","buildEdit"):
            return self._start(k,a,op=="buildEdit")
        with self.lock:
            j = self.jobs.get(k)
            check(j and j.token==a.get("token"),"备课已关闭，请重新打开。")
            if op=="buildStop":
                self.revoke(k)
                return {}
            check(not j.busy,"本课程正在处理，请稍候。")
            j.busy = True
        try:
            self._guard(j)
            if op=="buildRun":
                return self._advance(j,a)
            if op=="buildApply":
                check(j.stage=="edit","请先完成复核。")
                return self._guard(j,edited(j.draft,a))
            check(j.stage=="preview","请先完成当前备课。")
            if op=="buildPage":
                return self._page(j,a)
            check(j.picture and a.get("picture")==j.picture[0],"请重新预览该页。")
            _,doc,p,url,vision = j.picture
            j.picture = ()
            if op=="buildRead":
                check(vision and url,"请配置百炼密钥并启用模型后再预览。")
                model,send = vision
                result = page_review.parse_vision(send(page_review.vision_payload(model,url)))
                self._guard(j)
                j.picture = (secrets.token_urlsafe(20),doc,p,None,None)
                return dict(result,picture=j.picture[0])
            check(op=="buildCorrect","无法识别的操作。")
            text = a.get("text")
            check(isinstance(text,str) and len(text)<=8000,"本页文字最多 8000 字。")
            prev = j.changes.copy()
            if not text.strip():
                j.changes.pop((doc,p),None)
            else:
                j.changes[doc,p] = dict(doc=doc,page=p,text=text.strip(),append=j.docs[doc][0]["ext"]=="pptx")
            try:
                return j.preview()
            except Exception:
                j.changes = prev
                raise
        finally:
            with self.lock:
                j.busy = False

    def _page(self, j, a):
        doc,p = a.get("doc"),a.get("page")
        check(doc in j.docs and type(p) is int and 1<=p<=len(j.docs[doc][1]),"请从本课程选择原页。")
        plan,pages = j.docs[doc]
        url,warning = "",""
        try:
            url = page_review.render_page(self.school.lib,doc,p)
        except ValueError as exc:
            warning = str(exc)
        vision = self.vision(j.route["revision"]) if url else None
        token = secrets.token_urlsafe(20)
        j.picture = (token,doc,p,url,vision)
        return dict(picture=token,image=url,warning=warning,model=vision[0] if vision else "",
                    original="\n".join(pages[p-1]),ppt=plan["ext"]=="pptx",
                    correction=j.changes.get((doc,p),{}).get("text",""))

    def _advance(self, j, a):
        check(j.route["model"],"请先配置并启用文本模型。")
        check(j.groups and j.stage in ("preview","extract","combine") and a.get("ticket")==j.ticket
              and type(a.get("index")) is int and j.index==a["index"],"请按预览的顺序进行，或重新打开备课。")
        if j.stage=="preview":
            goal = a.get("objective","")
            check(isinstance(goal,str) and len(goal)<=500,"学习目标最多 500 字。")
            j.objective = goal.strip()
        send = self.sender(j.route["revision"])

        def checked(payload):
            self._guard(j)
            j.calls += 1
            response = send(payload)
            self._guard(j)
            return response

        if j.stage in ("preview","extract"):
            nodes = author.extract(j.groups[j.index],j.route["model"],checked,j.objective)
            check(len(nodes)+len(j.nodes)<=author.MAX_NODES,"课程过大，请拆分材料。")
            if j.index+1==len(j.groups):
                check(nodes or j.nodes,"未能提取有可靠出处的知识点。可重试本批或返回核对课件。")
                j.stage = "combine"
            else:
                j.stage = "extract"
            j.nodes.extend(nodes)
            j.index += 1
        else:
            result = author.combine(j.nodes,j.route["model"],checked)
            self._guard(j)
            j.finish(result)
        return dict(index=j.index,stage=j.stage,count=len(j.nodes),calls=j.calls,
                    draft=j.draft if j.stage=="edit" else None)
