"""Bounded, course-local teaching notes and source retrieval. Never writes grades."""
import re
from datetime import datetime
from uuid import uuid4

from materials import check


def terms(text):
    terms = set()
    for token in re.findall(r"[a-z0-9]{2,}|[\u3400-\u9fff]+", text.lower()):
        if token.isascii():
            terms.add(token)
        else:
            terms.update(token[i:i+2] for i in range(len(token)-1))
    return terms


def related_sources(c, docs, graph, ref, anchor, question):
    """Retrieve prerequisite edges first, then lexical matches. Never infer an edge from similarity."""
    current = (ref["doc"], ref["page"])
    active = set(c["ids"]) - set(c.get("excluded", []))
    nodes = (graph or {}).get("nodes", [])
    here = {n["id"] for n in nodes if any((r["doc"],r["page"]) == current for r in n["refs"])}
    direct = {e["before"] for e in (graph or {}).get("edges",[]) if e["after"] in here}
    query = terms(question)
    topic = terms(anchor)
    candidates = []
    for n in nodes:
        for row in n["refs"]:
            doc = row["doc"]
            if doc not in active or doc not in docs or docs[doc]["paused"]:
                continue
            if current == (doc,row["page"]):
                continue
            quote = row.get("quote","").strip()[:320]
            if not quote:
                continue
            tokens = terms(quote+" "+n["label"])
            dependency = n["id"] in direct
            score = 30*dependency + 4*len(query & tokens) + len(topic & tokens)
            if score and (dependency or doc!=ref["doc"] or row["page"] < ref["page"]):
                candidates.append((score,dict(doc=doc,page=row["page"],name=docs[doc]["name"],
                                  topic=n["label"],quote=quote,kind="先修" if dependency else "相关")))
    chosen = {}
    for _, source in sorted(candidates,key=lambda item:-item[0]):
        chosen.setdefault((source["doc"],source["page"]),source)
        if len(chosen)==3:
            break
    return list(chosen.values())


def retain(c, ref, docs, now, turn):
    if not ref or not turn.get("reply") or turn.get("event"):
        return
    bot=c["bot"]
    pos=c["learning"]["position"] or {}
    same=(pos.get("doc"),pos.get("page"))==(ref["doc"],ref["page"])
    point=pos.get("line","")[:120] if same else ""
    question=turn["question"]
    note=turn["effects"].get("remember_focus",{}).get("note")
    if not note and turn.get("stuck"):
        note=question if len(question)>6 else "这里还没听懂，换个例子再讲。"
    if not note:
        return
    notes=bot.setdefault("notes",[])
    key=(ref["doc"],ref["page"],point)
    notes[:]=[row for row in notes if (row["doc"],row["page"],row["point"])!=key]
    notes.append(dict(id=uuid4().hex, doc=ref["doc"], version=docs[ref["doc"]]["version"], page=ref["page"],
                      point=point, text=note[:220], at=now.isoformat(timespec="minutes"),
                      kind="卡点" if turn.get("stuck") else "教学记录"))
    del notes[:-48]
    return notes[-1]


def still_needed(c,docs,job):
    note=next((r for r in visible(c,docs) if r["id"]==job["noteId"]),None)
    if not note or note["doc"] in c.get("excluded",[]) or docs[note["doc"]]["paused"]:
        return False
    pos=c["learning"].get("position") or {}
    here=(pos.get("doc"),pos.get("page"),pos.get("line","")[:120])
    if here!=(note["doc"],note["page"],note["point"]):
        return False
    return not any(r.get("status")=="独立通过" and not r.get("detached") and
                   r.get("doc")==note["doc"] and r.get("page")==note["page"]
                   for r in c["proof"][job["proofCount"]:])


def visible(c,docs):
    return [dict(row,name=docs[row["doc"]]["name"]) for row in reversed(c.get("bot",{}).get("notes",[]))
            if row["doc"] in docs and row["doc"] in c["ids"] and row["version"]==docs[row["doc"]]["version"]]


def recall(c,docs,ref,question,now):
    query=terms(question)
    found=[]
    for row in visible(c,docs):
        if docs[row["doc"]]["paused"] or row["doc"] in c.get("excluded",[]):
            continue
        days=(now-datetime.fromisoformat(row["at"])).days
        same=ref and (row["doc"],row["page"])==(ref["doc"],ref["page"])
        match=len(query & terms(row["point"]+" "+row["text"]))
        if not match and not same and days>1:
            continue
        score=match*4+(6 if same else 0)+max(0,4-days)
        found.append((score,{"时间":row["at"],"课件":row["name"],"页":row["page"],
                             "原位置":row["point"],"记录":row["text"],"类型":row["kind"]}))
    return [r for _,r in sorted(found,key=lambda x:-x[0])[:3]]


def correct(c,args,now):
    bot=c.get("bot",{})
    row=next((r for r in bot.get("notes",[]) if r["id"]==args.get("id")),None)
    check(row and isinstance(args.get("text"),str) and len(args["text"])<=220,"记录有变化，请刷新画像。")
    bot["notes"].remove(row)
    if args["text"].strip():
        bot["notes"].append(dict(row,id=uuid4().hex,kind="本人修订",text=args["text"].strip(),
                                 at=now.isoformat(timespec="minutes")))
    # Do not reintroduce a superseded note from a model summary or a recent reply.
    for key in ("history","note","exercise"):
        bot.pop(key,None)
