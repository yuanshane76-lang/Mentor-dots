"""Bounded teacher -> coordinator -> teacher protocol for a single plan.

The coordinator sees only time requirements and opaque item handles. The local
publisher joins source labels back for the student after timing is settled.
"""
from dataclasses import dataclass
from datetime import datetime,timedelta


@dataclass(frozen=True)
class Bid:
    course: str
    cutoff: str
    items: tuple                  # (opaque handle, minutes, due review)
    combined: int=0
    promoted: int=0


def bid(course,cutoff,lessons,reviews,order=None,combine=False):
    order=order or {}
    weak={(r["doc"],r["page"]) for r in reviews}
    by_page={}
    for t in lessons:
        by_page.setdefault((t["doc"],t["page"]),[]).append(t)
    skipped={}
    # Exact text matches only. Retain distinct goals, edited tasks, OCR,
    # same-deck repetitions and independent review opportunities.
    if combine:
        for group in order.get("repeated",[]):
            seen={}
            for ref in group:
                page=tuple(ref)
                if page not in by_page or page in weak:continue
                signature=tuple((t["title"],t["detail"],t["minutes"]) for t in by_page[page])
                first=seen.setdefault(signature,page)
                if first[0]!=page[0]:skipped[page]=first

    def canonical(p):
        return skipped.get(tuple(p),tuple(p))

    # Move a prerequisite directly in front of its first dependent page. Do not
    # reorder unrelated tasks, including items the student moved by hand.
    before={}
    for start,target in order.get("before",[]):
        left,right=canonical(start),canonical(target)
        if left in by_page and right in by_page and left!=right:
            before.setdefault(right,[]).append(left)
    items=list(reviews)
    promoted=set(); emitted=set()
    for t in sorted(lessons,key=lambda t:(t["doc"],t["page"]) not in weak):
        key=(t["doc"],t["page"])
        if key in skipped or t["uid"] in promoted:continue
        if key in before:
            stack=[(x,False) for x in reversed(before[key])]
            visited={key}
            while stack:
                ref,ready=stack.pop()
                if ready:
                    for entry in by_page[ref]:
                        if entry["uid"] not in emitted:
                            items.append(entry)
                            emitted.add(entry["uid"])
                            promoted.add(entry["uid"])
                elif ref not in visited:
                    visited.add(ref)
                    stack.append((ref,True))
                    stack.extend((x,False) for x in reversed(before.get(ref,[])))
        items.append(t)
        emitted.add(t["uid"])
    # No transcript, raw material, student profile, mistake or answer crosses here.
    return Bid(course,cutoff,tuple((t["uid"],t["minutes"],bool(t.get("review"))) for t in items),len(skipped),len(promoted))


def allocate(bids,windows,review_first):
    slots=[list(w) for w in windows]
    offers=[]; gaps={}
    for report in bids:
        for uid,minutes,due in report.items:
            offers.append((report.course,report.cutoff,uid,minutes,due))
    if review_first:
        offers.sort(key=lambda row:not row[-1])
    booked=[]
    for key,cutoff,uid,minutes,due in offers:
        assigned=False
        for block in slots:
            begin,end=block
            if begin.isoformat(timespec="minutes")>=cutoff:break
            stop=begin+timedelta(minutes=minutes)
            if stop<=end and stop.isoformat(timespec="minutes")<=cutoff:
                booked.append((key,uid,begin,stop,due))
                block[0]=stop
                assigned=True
                break
        if not assigned:
            gaps[key]=gaps.get(key,0)+minutes
    return sorted(booked,key=lambda row:row[2]),gaps


def coordinate(bids,windows,reverse=False):
    ordered=sorted(bids,key=lambda b:b.cutoff,reverse=reverse)
    booked,gaps=allocate(ordered,windows,False)
    mode="deadline"
    if not reverse and len(bids)>1 and any(due for b in bids for _,_,due in b.items):
        alternative,missing=allocate(ordered,windows,True)
        before={(k,u):start for k,u,start,_,due in booked if due}
        after={(k,u):start for k,u,start,_,due in alternative if due}
        # A subject can veto an earlier review if its own coverage would shrink.
        safe=all(missing.get(b.course,0)<=gaps.get(b.course,0) for b in bids)
        safe=safe and all(after.get(key,datetime.max)<=t for key,t in before.items())
        if safe and any(t<before.get(key,datetime.max) for key,t in after.items()):
            booked,gaps,mode=alternative,missing,"review"
        elif not safe:
            mode="protected"
    return booked,gaps,mode


def publish(bids,materials,windows,reverse=False):
    rows,gaps,mode=coordinate(bids,windows,reverse)
    plan=[]; allocations={}; used=set()
    for key,uid,start,end,due in rows:
        t=materials[key][uid]
        # Validate ownership and identity before binding a timing offer to a lesson.
        if ((key,uid) in used or bool(t.get("review"))!=due
                or end-start!=timedelta(minutes=t["minutes"])
                or plan and plan[-1]["end"]>start.isoformat(timespec="minutes")):
            raise ValueError("学习时段有冲突，请重新排课。")
        used.add((key,uid))
        allocations[key]=allocations.get(key,0)+t["minutes"]
        plan.append(dict(k=key,review=due,concept=t.get("concept",""),uid=uid,
                         doc=t["doc"],page=t["page"],title=t["title"],
                         start=start.isoformat(timespec="minutes"),end=end.isoformat(timespec="minutes"),
                         minutes=t["minutes"],**({field:t[field] for field in
                         ("topicIds","topicTitle","goal","step") if field in t} if t.get("topicIds") else {})))
    reports=[]
    for b in bids:
        requested=sum(m for _,m,_ in b.items)
        allocated=allocations.get(b.course,0)
        if requested!=allocated+gaps.get(b.course,0):
            raise ValueError("学科用时不一致，请刷新后重新排课。")
        reports.append(dict(k=b.course,cutoff="" if b.cutoff=="9999" else b.cutoff,
                            requested=requested,allocated=allocated,combined=b.combined,promoted=b.promoted,
                            reviews=sum(due for _,_,due in b.items),remaining=requested-allocated))
    return plan,gaps,dict(mode=mode,reports=reports)


def acknowledge(rooms,old_plan,plan,proposal_id,version,at,enabled,say):
    """Exactly one final receipt per affected course. Receipts cannot spawn proposals."""
    def grouped(rows):
        out={}
        for t in rows:
            out.setdefault(t["k"],{})[t["uid"]]=(t["start"],t["end"])
        return out
    old,new=grouped(old_plan),grouped(plan)
    receipts=[]
    for k,subject in rooms.items():
        if k=="home" or subject["archive"]:continue
        was,now=old.get(k,{}),new.get(k,{})
        if was==now:continue
        moved=sum(now[u]!=was[u] for u in was.keys()&now.keys())
        add,drop=len(now.keys()-was.keys()),len(was.keys()-now.keys())
        receipt=dict(k=k,root=proposal_id,version=version,at=at,
                     added=add,moved=moved,removed=drop,notified=bool(enabled and not subject["mute"]))
        if subject.get("receipt",{}).get("root")==proposal_id:continue
        subject["receipt"]=receipt
        receipts.append(receipt)
        if receipt["notified"]:
            changes="、".join(f"{label} {n} 项" for label,n in (("新增",add),("调整",moved),("移出",drop)) if n)
            first=min((a for a,_ in now.values()),default=None)
            tail=f"下次在 {first[5:].replace('T',' ')}。" if first else "本轮没有排入任务。"
            say(subject,f"收到第 {version} 版课表，{changes}。{tail}",action="agenda",reason="来自 Mentor · 已同步你确认的本课安排")
    return receipts
