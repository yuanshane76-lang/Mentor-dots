"""Course teachers, evidence and proposal-only scheduling for Mentor-dots."""
import hashlib
import json
import re
import sqlite3
import threading
import time
import uuid
from contextlib import closing
from datetime import datetime,timedelta
from materials import check
import teaching as tutor
import faculty
import tutor_agent as bots
import lesson_memory
import syllabus
import study_route
import preparation
import wiki_append
from availability import parse as parse_message

def token():
    return uuid.uuid4().hex

def clock(t):
    return t.strftime("%Y-%m-%dT%H:%M")

def room(name,ids):
    return dict(name=name,ids=ids,messages=[],unread=0,exam="",due="",scope="",mute=False,
                archive=False,seen=[],proof=[],quiz=None,bookmark=None,started="",snooze=0)

def set_identity(c,a,default):
    nickname=str(a.get("nickname","")).strip()
    avatar=a.get("avatar",default)
    check(type(avatar) is int and 0<=avatar<5,"请选择老师头像")
    check(len(nickname)<=12,"称呼最多 12 个字")
    c.update(nickname=nickname,avatar=avatar)

def teacher_label(c):
    names=["林老师","周老师","陈老师","Mia","许老师"]
    return (c.get("nickname") or names[c["avatar"]])+" · "+c["name"]

def say(c,body,mine=False,action="",reason=""):
    c["messages"].append(dict(text=body,mine=mine,at=clock(datetime.now()),action=action,reason=reason))
    if not mine:
        c["unread"]+=1

def prepare_message(c, added, docs, version, args):
    prep=preparation.begin(c,added,docs,version,args)
    say(c,preparation.RUNNING+"…")
    c["messages"][-1]["preparation"]=prep["id"]
    return prep


def initial():
    s=dict(rooms={"home":room("班主任",[])},plan=[],proposal=None,history=[],version=0,
           settings=dict(start="19:00",minutes=60,exceptions="",quiet="22:00",wake="08:00",limit=3,
                         enabled=True,alerts=True,hotkey="M"),silent="",sent={},bells=[],revision=0)
    say(s["rooms"]["home"],"我是你的班主任。先把一门课的 PPT 交给我，我会请学科老师接手。告诉我考试日期和每天的空档，我们一起定下第一张课表。",action="create")
    return s

def fingerprint(s,docs):
    data=[s["version"],[(k,c["exam"],c["due"],c["archive"],c["scope"],c.get("excluded",[]),c.get("combine",False),[(m.get("evidence"),m.get("due")) for m in c.get("learning",{}).get("state",{}).get("concepts",{}).values() if m.get("evidence")],[(i,docs[i]["version"]) for i in c["ids"] if i in docs]) for k,c in s["rooms"].items()]]
    return hashlib.sha256(json.dumps(data).encode()).hexdigest()

def apply_pages(pages,doc,graph):
    for row in graph.get("corrections",[]):
        if row["doc"]==doc:
            i=row["page"]-1
            lines=row["text"].splitlines()
            pages[i]=pages[i]+lines if row["append"] else lines
    return pages

def tasks(c,docs):
    return [dict(t,doc=i,index=n) for i in c["ids"] if i in docs and not docs[i]["paused"]
            for n,t in enumerate(docs[i]["tasks"]) if not t["done"]]

def deadline(c):
    return min(filter(None,[c["exam"],c["due"]+"T23:59" if c["due"] else ""]),default="9999")

def settings(base,args):
    b={**base,**{k:v for k,v in args.items() if k in base}}
    for k in ("start","quiet","wake"):
        datetime.strptime(b[k],"%H:%M")
    check(0<=int(b["minutes"])<=1440 and 0<=int(b["limit"])<=20,"请检查每日分钟数和提醒上限。")
    check(re.fullmatch("[A-Z]",b["hotkey"]),"快捷键应为一个大写字母。")
    for line in b["exceptions"].splitlines():
        if not line.strip():continue
        day,start,m=line.split()
        datetime.strptime(day+" "+start,"%Y-%m-%d %H:%M")
        check(0<=int(m)<=1440,"请检查例外时段。")
    return b

def schedule(s,docs,opts,now,today=None,reverse=False,slots=(),wiki=None,ai_only=False):
    # One shared daily capacity. Each exception replaces that day's free block.
    blocks={line.split()[0]:line.split()[1:] for line in opts["exceptions"].splitlines() if line.strip()}
    days=[]
    for n in range(90):
        day=(now+timedelta(days=n)).date().isoformat()
        start,size=blocks.get(day,(opts["start"],opts["minutes"]))
        start=datetime.fromisoformat(day+"T"+start)
        size=int(today if n==0 and today is not None else size)
        begin=max(start,now.replace(second=0,microsecond=0)+timedelta(minutes=1))
        end=(begin if n==0 and today is not None and day not in blocks else start)+timedelta(minutes=size)
        if day in blocks:end=min(end,start+timedelta(minutes=int(blocks[day][1])))
        midnight=datetime.fromisoformat(day)+timedelta(days=1)
        if n==0 and slots:
            for stamp,length in sorted(slots):
                first=datetime.fromisoformat(day+"T"+stamp)
                last=min(midnight,first+timedelta(minutes=length))
                check(not days or first>=days[-1][1],"两个学习时段重叠，请确认起止时间。")
                first=max(first,now.replace(second=0,microsecond=0)+timedelta(minutes=1))
                if first<last:days.append([first,last])
        else:
            days.append([begin,min(end,midnight)])
    bids=[]; materials={}
    for k,c in s["rooms"].items():
        if k=="home" or c["archive"]:continue
        prep = c.get("preparation", {})
        ready_graph = wiki(k,c) if wiki and c.get("outline",{}).get("mode") == "wiki" else None
        requires_wiki = ai_only or prep.get("requireAI")
        if requires_wiki and not ready_graph:
            continue
        pending_docs = set((ready_graph or {}).get("pendingDocs", []))
        review=tutor.plan_items(c,docs,now)
        todo=[t for t in tasks(c,docs) if t["doc"] not in c.get("excluded",[]) and t["doc"] not in pending_docs]
        order=c.get("studyOrder",{})
        if c.get("combine"):
            order={**order,"repeated":[[r for r in group if docs[r[0]]["goal"]=="points"]
                                       for group in order.get("repeated",[])]}
        lessons = review+todo
        if ready_graph:
            lessons=study_route.annotate(lessons,ready_graph)
        if requires_wiki:
            todo = [task for task in lessons if not task.get("review") and task.get("topicIds")]
            lessons = [task for task in lessons if task.get("review") or task.get("topicIds")]
        bids.append(faculty.bid(k,deadline(c),todo,review,order,c.get("combine",False)))
        materials[k]={t["uid"]:t for t in lessons}
    return faculty.publish(bids,materials,days,reverse)

def valid_proposal(p,s,docs,now,ai_only=False):
    return (p and (not ai_only or all(
                (s["rooms"].get(row["k"],{}).get("outline") or {}).get("mode")=="wiki"
                for row in p.get("plan",[]))) and p['basis']==fingerprint(s,docs) and p["at"][:10]==clock(now)[:10]
            and (not p["plan"] or p["plan"][0]["start"]>=clock(now)))

def propose(s,docs,now,opts,today=None,reverse=False,slots=(),source="home",alternative=None,wiki=None,ai_only=False):
    remembered=s.get("approvedSlots",{})
    if (not slots and today is None and remembered.get("day")==clock(now)[:10] and
            not any(row.split()[0]==clock(now)[:10] for row in opts["exceptions"].splitlines() if row.strip())):
        slots=remembered["slots"]
    plan,gaps,team=schedule(s,docs,opts,now,today,reverse,slots,wiki,ai_only=ai_only)
    for report in team["reports"]:
        report["today"]=sum(t["minutes"] for t in plan if t["k"]==report["k"] and t["start"][:10]==clock(now)[:10])
    if alternative:
        # Never silently trade an achievable deadline for a different sequence.
        if plan==alternative["plan"] or any(v>alternative["gaps"].get(k,0) for k,v in gaps.items()):
            s["proposal"]=alternative
            say(s["rooms"]["home"],"没有找到能兼顾各科截止时间的更好顺序。已保留草案，可以增加空档或缩小范围。",action="review")
            return alternative
    reasons=[]
    if plan:
        first=plan[0]
        owner=s["rooms"][first["k"]]
        limit=deadline(owner)
        reason=("上次还需独立验证或已到复测时间" if first["review"] else "按可用时段与截止时间安排")
        due=f"，{limit[5:10]} 截止" if limit!="9999" else ""
        reasons.append(f"先用 {first['minutes']} 分钟学{owner['name']}{due}。{reason}。")
    if any(report["promoted"] for report in team["reports"]):
        reasons.append("已按课件或已确认知识网络中的先修关系调整学习顺序。")
    if team["mode"]=="review":
        reasons.append("各科核对过截止时间，提前复测不会增加任何一科的缺口。")
    elif team["mode"]=="protected":
        reasons.append("如果所有复测都提前，会挤掉其他安排。已保留原有优先级。")
    old={t["uid"]:t for t in live(s,docs,now)}
    moved=[t for t in plan if t['uid'] in old and old[t['uid']]['start']!=t['start']]
    def when(t):return t['start'][5:].replace('T',' ')
    for t in moved[:2]:
        reasons.append(f"{s['rooms'][t['k']]['name']}《{t['title']}》从 {when(old[t['uid']])} 移至 {when(t)}。")
    if len(moved)>2:reasons.append(f"其余 {len(moved)-2} 处变动见对比。")
    if slots and any(row.split()[0]==clock(now)[:10] for row in opts["exceptions"].splitlines() if row.strip()):
        reasons.append("本次草案按你刚给的今日空档排课，暂时替代原有例外时段。")
    if slots:reasons.append("今日时段 " + "、".join(f"{x} 起 {m} 分钟" for x,m in slots))
    p=dict(id=token(),basis=fingerprint(s,docs),at=clock(now),opts=opts,today=today,
           plan=plan,gaps=gaps,team=team,reverse=reverse,source=source,slots=list(slots),explanation="\n".join(reasons))
    if s["proposal"]:
        # At most two pending versions. Never include a draft in confirmed history.
        p["previous"]={key:value for key,value in s["proposal"].items() if key!="previous"}
    s["proposal"]=p
    say(s["rooms"]["home"],("今天按 "+str(today)+" 分钟试排。" if today is not None else "")+
        ("上份草案仍可恢复。" if "previous" in p else "")+
        ("有 "+str(sum(gaps.values()))+" 分钟未排入，请检查截止时间和空档。" if gaps else "请核对课表，确认后才会生效。"),action="review")
    return p

def conversation(s,docs,now,k,text,load,wiki=None):
    c=s["rooms"][k]
    # Keep each teacher's unfinished clarification private and short-lived.
    pending=s.setdefault("clarifications",{})
    for key,entry in list(pending.items()):
        if (key not in s["rooms"] or s["rooms"][key]["archive"] or
                entry["day"]!=now.date().isoformat() or not 0<=now.timestamp()-entry["at"]<=900):
            pending.pop(key)
    previous=pending.pop(k,None) or s.get("dialogue",{})
    same_course=(previous.get("room")==k or
                 (previous.get("room")=="home" and (s["proposal"] or {}).get("source")==k))
    prior=previous.get("intent") if (same_course and
        previous.get("day")==now.date().isoformat() and 0<=now.timestamp()-previous["at"]<=900) else None
    intent=parse_message(text,now,prior)
    kind=intent["kind"]
    s.pop("dialogue",None)
    if kind in ("plan","clarify"):
        s["dialogue"]=dict(room="home" if kind=="plan" else k,at=now.timestamp(),day=now.date().isoformat(),intent=intent)
    if kind=="clarify":pending[k]=s["dialogue"]
    if kind=="plan" and k!="home":pending.pop("home",None)
    if kind=="quiet":
        s["silent"]=clock(now)[:10]
        say(c,"今天不再弹出提醒，课表不变。")
    elif kind=="clarify":
        say(c,intent["prompt"] or "这是今晚还可以学习的时间吗？课表和草案暂时不动。")
    elif kind=="plan":
        minutes=intent["minutes"]
        check(type(minutes)==int and 0<=minutes<=1440,"请检查时间")
        p=s["proposal"]
        source=k if k!="home" else (p or {}).get("source","home")
        if k!="home":
            say(c,f"今天可用 {minutes} 分钟。题目仍在，调课需要你确认。")
        if len(s["rooms"])==1:
            say(c,"请先创建一门课，再安排复习时间。",action="create")
            return k
        propose(s,docs,now,(p or {}).get("opts",s["settings"]),minutes,
                slots=intent.get("slots") or (),source=source,wiki=wiki)
        if intent.get("handoff") and k!="home":
            tutor.handle(c,docs,load,current_page(c,docs),"chat",{"text":"看不懂"},now)
            say(c,"班主任已拟好草案。先接着做这道题，稍后从学习计划查看。",action="review")
        else:k="home"
    elif k=="home":
        ts=live(s,docs,now)
        say(c,("下一项是「"+ts[0]["title"]+"」。" if ts else "还没有待学的已排任务。")+
            "可以告诉我「今晚只有半小时」，或打开排课方案设置每天空档。",action="draft" if len(s["rooms"])>1 else "create")
    else:
        tutor.handle(c,docs,load,current_page(c,docs),"chat",{"text":text},now)
    return k

def live(s,docs,now):
    pending={t["uid"] for c in s["rooms"].values() if not c["archive"] for t in tasks(c,docs)}
    pending.update(t["uid"] for c in s["rooms"].values() if not c["archive"] for t in tutor.plan_items(c,docs,now))
    return [t for t in s["plan"] if t["uid"] in pending and t["doc"] in s["rooms"][t["k"]]["ids"]]

def quiet_at(cfg,t):
    hm=t.strftime("%H:%M")
    a,b=cfg["quiet"],cfg["wake"]
    return a<=hm<b if a<=b else hm>=a or hm<b

def snooze(s,c,now):
    cfg=s["settings"]
    day=clock(now)[:10]
    target=now+timedelta(minutes=20)
    today=[t for t in s["bells"] if t[:10]==day]
    if not cfg["enabled"] or c["mute"] or c["archive"]:
        say(c,"当前提醒已关闭。恢复老师消息后可重新预约。")
        return
    if today:
        target=max(target,datetime.fromisoformat(today[-1])+timedelta(hours=1))
    if (clock(target)[:10]!=day or quiet_at(cfg,target) or s["silent"]==day
            or not cfg["alerts"] or len(today)>=cfg["limit"]):
        say(c,"预计时段在免打扰时间内或已达上限。不会发桌面通知，请从学习计划继续。",action="agenda")
        c["snooze"]=0
        return
    c["snooze"]=target.timestamp()
    prefix="为避免打扰，距离上条通知需满一小时。" if target>now+timedelta(minutes=20) else ""
    say(c,prefix+f"已约 {target:%H:%M}。请保持托盘运行。届时若正在学习或进入静默，只保留会话消息。")

def notice(s,k,identity,text,action,reason,now,focused=None):
    c=s["rooms"][k]; cfg=s["settings"]
    if not cfg["enabled"] or c["snooze"]>now.timestamp() or c["mute"] or c["archive"] or identity in s["sent"]:return
    if s.get("_dispatching"):
        queue_bot(s, "clock", k, reason, now, hint=text, action=action)
        s["sent"][identity]=clock(now)
        return
    say(c,text,action=action,reason=reason)
    s["sent"][identity]=clock(now)
    quiet=quiet_at(cfg,now)
    today=clock(now)[:10]
    stamps=[x for x in s["bells"] if x[:10]==today]
    if quiet or focused or s["silent"]==today or not cfg["alerts"] or len(stamps)>=int(cfg["limit"]):return
    if s["bells"] and now-datetime.fromisoformat(s["bells"][-1])<timedelta(hours=1):return
    s["bells"]=(s["bells"]+[clock(now)])[-30:]
    return (k,teacher_label(c) if "avatar" in c else c["name"],text)

def tick(s,docs,now,focused=None):
    if not s["settings"]["enabled"]:return
    date=clock(now)[:10]; current=clock(now)
    active=live(s,docs,now)
    rooms=s["rooms"]
    behind=[t for t in active if t["doc"] not in rooms[t["k"]].get("excluded",[]) and t["end"]<=current and not rooms[t["k"]]["mute"] and (rooms[t["k"]]["exam"] or "9999")>current and t["uid"]!=rooms[t["k"]]["started"]]
    # A snooze is an explicit request. Do not let a newly overdue task take its slot.
    for k,c in rooms.items():
        if not c["snooze"] or c["snooze"]>now.timestamp():continue
        requested=datetime.fromtimestamp(c["snooze"])
        c["snooze"]=0
        if (requested.date()!=now.date() or now-requested>timedelta(minutes=15)
                or c["mute"] or c["archive"] or c["exam"] and c["exam"]<=current):
            continue
        reviews=tutor.reviews(c,docs,now)
        if reviews or tasks(c,docs):
            identity="retest"+str(reviews[0]["evidence"]) if reviews else "later"+token()
            return notice(s,k,identity+("-reserved"+clock(now) if identity in s["sent"] else ""),
                          "现在方便继续上次的学习吗？","reviews" if reviews else "read","你选择了稍后提醒",now,focused)
    if behind and not s["proposal"]:
        ident="late"+str(s["version"])+behind[0]["uid"]
        if ident not in s["sent"] and not rooms["home"]["mute"]:
            result=notice(s,"home",ident,f'有 {sum(t["minutes"] for t in behind)} 分钟的任务已过原时段。需要重排吗？',"draft","已确认的任务仍未完成",now,focused)
            return result
    for k,c in rooms.items():
        if k=="home" or c["archive"] or c["mute"] or (c["exam"] and c["exam"]<=current):continue
        if c["snooze"]:continue
        if hm_ready(s["settings"],now):
            for e in tutor.reviews(c,docs,now,True):
                ident="retest"+str(e["evidence"])
                if ident in s["sent"] or any(t["uid"]=="review-"+str(e["evidence"]) and t["start"]>=current for t in active):continue
                result=notice(s,k,ident,"「"+e["concept"]+"」到了复测时间。要用一道新题验证吗？","reviews","依据上次作答和复习间隔",now,focused)
                return result
        for t in active:
            if t["k"]==k and t["doc"] not in c.get("excluded",[]) and t["start"]<=current<t["end"] and c["started"]!=t["uid"]:
                ident="lesson"+t["uid"]+t["start"]
                if ident in s["sent"]:continue
                if t.get("review"):return notice(s,k,"retest"+t["uid"].removeprefix("review-"),t["title"],"reviews","已确认的复测时段",now,focused)
                # A reminder can suggest a handoff, but cannot move a live lesson.
                if c["quiz"] or c.get("learning",{}).get("position"):
                    return notice(s,k,ident,"已到「"+t["title"]+"」的学习时间。当前进度已保留。","agenda","已确认的课表",now,focused)
                c["bookmark"]=dict(doc=t["doc"],page=t["page"],uid=t["uid"])
                return notice(s,k,ident,"到约好的学习时间了。我们从「"+t["title"]+"」继续？","read","已确认的课表",now,focused)
        if (c["exam"] and c["exam"]<=clock(now+timedelta(days=1)) and tasks(c,docs)
                and not any(x.get("k")==k and x["start"]<=current<x["end"] for x in active)
                and not tutor.reviews(c,docs,now,True)):
            ident="exam"+k+c["exam"]
            if ident not in s["sent"]:
                return notice(s,k,ident,"考试还有不到一天，仍有未完成内容。先做一次短测？","quiz","考试日期与剩余任务",now,focused)

def hm_ready(cfg,now):
    return now.strftime("%H:%M")>=cfg["start"]

def current_page(c,docs):
    mark=c["bookmark"]
    if (mark and mark["doc"] in c["ids"] and mark["doc"] in docs and not docs[mark["doc"]]["paused"]
            and (not mark["uid"] or any(t["uid"]==mark["uid"] and not t["done"] for t in docs[mark["doc"]]["tasks"]))):
        return mark
    ts=tasks(c,docs)
    if ts:
        return {k:ts[0][k] for k in ("doc","page","uid")}

def queue_bot(s, source, target, reason, now, **data):
    inbox=s.setdefault("botInbox",[])
    # Latest availability supersedes a pending request from the same course.
    inbox[:]=[x for x in inbox if not (x["from"]==source and x["k"]==target
             and (x["reason"]==reason or source==target or type(data.get("minutes")) is int))]
    inbox.append({"from":source,"k":target,"reason":reason,"id":token(),"at":clock(now),
                  "version":s["version"],**data})


def dispatch(s, docs, now, focused):
    today=clock(now)[:10]
    if not s["settings"]["enabled"] or s["silent"]==today or quiet_at(s["settings"],now):
        return
    inbox=s.setdefault("botInbox",[])
    rooms=s["rooms"]
    def valid(job):
        if job.get("noteId"):
            c=rooms.get(job["k"])
            if not c or not lesson_memory.still_needed(c,docs,job):
                return False
        if job.get("opening"):
            c=rooms.get(job["k"])
            if (not c or c.get("preparation",{}).get("id")!=job["opening"]
                    or c["learning"].get("position") or c["quiz"] or c.get("started")):
                return False
        return (job["version"]==s["version"] and (job.get("due",job["at"])[:10]>=today) and
                all(i in rooms and not rooms[i]["archive"] for i in (job["k"],job["from"]) if i!="clock"))
    inbox[:]=[job for job in inbox if valid(job)]
    ledger=s["botBudget"]=[x for x in s.get("botBudget",[]) if x[:10]==today]
    if len(ledger)>=6 or (ledger and now-datetime.fromisoformat(ledger[-1])<timedelta(minutes=5)):
        return
    def ready(job):
        c=rooms[job["k"]]
        return (not c["mute"] and c["snooze"]<=now.timestamp() and job.get("attempts",0)<2
                and job.get("due","")<=clock(now))
    if not any(ready(job) for job in inbox):
        s["_dispatching"]=True
        tick(s,docs,now,focused)
        s.pop("_dispatching")
    for job in inbox:
        c=rooms[job["k"]]
        if not ready(job):
            continue
        job["attempts"]=job.get("attempts",0)+1
        ledger.append(clock(now))
        return dict(k=job["k"],id=job["id"],focused=focused)


def respond(s,k,c,docs,now,agent,ref,pages,graph_for):
    effects=agent["effects"]
    reply=agent["reply"]
    job=agent.get("job")
    alert=None
    if job:
        if not reply and job.get("attempts",0)<2:
            return
        s["botInbox"].remove(job)
        if not reply:
            if agent.get("requireAI"):
                return
            return notice(s,k,"offline-"+job["id"],job.get("hint","有待跟进的学习安排，请查看进度。"),
                          job.get("action",""),"本机提醒 · 老师暂时离线",now,agent["focused"])
        if reply=="NO_REPLY":
            return
    memory=c.setdefault("bot",{})
    home=k=="home"
    action=""
    if not home:
        note=lesson_memory.retain(c,ref,docs,now,agent)
        if (note and agent.get("stuck") and not c["quiz"] and s["settings"]["enabled"] and not c["mute"]
                and (c["learning"].get("position") or {}).get("scaffold",0)>=2
                and "schedule_followup" not in effects
                and not any(j["k"]==k and j.get("due") and not j.get("noteId") for j in s.get("botInbox",[]))):
            tomorrow=(now+timedelta(days=1)).date().isoformat()+"T"+s["settings"]["start"]
            if not c["exam"] or c["exam"]>tomorrow:
                queue_bot(s,k,k,"未解卡点",now,due=tomorrow,noteId=note["id"],proofCount=len(c["proof"]))
    if agent["op"]=="quiz":
        memory["exercise"]=reply[:1400]
    elif agent["op"] in ("startPrepared","teachPoint","lesson") or "start_practice" in effects:
        memory.pop("exercise",None)
    if "remember_focus" in effects:
        memory["note"]=effects["remember_focus"]["note"]
    if "schedule_followup" in effects:
        request=effects["schedule_followup"]
        due=now+timedelta(minutes=request["after_minutes"])
        if quiet_at(s["settings"],due):
            wake=datetime.fromisoformat(clock(due)[:10]+"T"+s["settings"]["wake"])
            due=wake if wake>=due else wake+timedelta(days=1)
        queue_bot(s,k,k,request["reason"],now,due=clock(due))
    if "start_practice" in effects:
        tutor.handle(c,docs,pages,ref,"quiz",{},now)
    decision=agent.get("availability",{})
    schedule=decision.get("kind")=="plan"
    can_plan = not agent.get("requireAI") or any(
        not room["archive"] and room.get("outline",{}).get("mode")=="wiki" for room in s["rooms"].values())
    if home and can_plan and decision.get("kind")!="clarify" and ("propose_plan" in effects or schedule) and len(s["rooms"])>1:
        minutes=decision["minutes"] if schedule else effects["propose_plan"]["minutes"]
        propose(s,docs,now,s["settings"],None if minutes==-1 else minutes,
                slots=decision.get("slots",()),wiki=graph_for,ai_only=agent.get("requireAI",False))
        action="review"
    if not home and not job and ("contact_homeroom" in effects or schedule):
        reason=effects.get("contact_homeroom",{}).get("reason","调整学习时间")
        queue_bot(s,k,"home",reason,now,minutes=decision.get("minutes"),slots=decision.get("slots",[]))
    if "ask_subject" in effects:
        request=effects["ask_subject"]
        queue_bot(s,k,request["course"],request["reason"],now)
    if not reply:
        say(c,"作答操作已保留。"+agent["failure"],reason="在线反馈暂不可用")
        return
    history=memory.setdefault("history",[])
    history.append(dict(question=(agent["question"] or agent.get("event",{}).get("原因") or agent["op"])[:800],
                        reply=reply[:1100]))
    del history[:-6]
    reason=""
    if agent["op"]=="quiz":
        reason="自编练习 · 在下方作答，讨论不计入独立通过"
    if "contact_homeroom" in effects or (schedule and not home):
        reason="已请班主任协调 · 课表未改动"
    if "ask_subject" in effects:
        reason="已委托"+s["rooms"][effects["ask_subject"]["course"]]["name"]+"老师跟进"
    if any(j.get("noteId") and j["k"]==k for j in s.get("botInbox",[])) and agent.get("stuck"):
        reason+=" · " if reason else ""
        reason+="明天再看看这个卡点"
    if "schedule_followup" in effects:
        reason=(reason+" · " if reason else "")+due.strftime("%m-%d %H:%M")+" 跟进"
    if job:
        origin=job["from"]
        reason=("来自"+teacher_label(s["rooms"][origin])+" · " if origin in s["rooms"] and origin!=k else "")+job["reason"]
        alert=notice(s,k,"bot-"+job["id"],reply,action or job.get("action",""),reason,now,agent["focused"])
    else:
        lesson=bool(ref and not c["quiz"] and not home and not agent.get("feedback") and not agent.get("graded"))
        prefix=f'{docs[ref["doc"]]["name"]} · 第 {ref["page"]} 页\n\n' if lesson else ""
        say(c,prefix+reply,action=action,reason=reason)
        if lesson:c["messages"][-1].update(lessonStep=True)
    message=c["messages"][-1]
    message["botReply"]=True
    if "show_steps" in effects:
        message["demo"]=effects["show_steps"]
    message["tools"]=agent.get("tools",[])
    message["usage"]=agent.get("usage",{})
    if ref and not home:
        sources=agent.get("sources",[]) if "read_study_context:related_materials" in message["tools"] else agent.get("shownSources",[])
        if sources:
            message["references"]=[{field:r[field] for field in ("doc","page","kind")} for r in sources]
            message["resumePage"]=dict(doc=ref["doc"],page=ref["page"])
    return alert


class School:
    def __init__(self,lib,*,ai_only=False):
        self.ai_only=ai_only
        self.simulated_time=None
        self._openings={}
        self.lib=lib
        self.lock=threading.RLock()
        self.path=lib.db.parent/"teaching-v2.sqlite3"
        legacy=lib.db.parent/"teachers.sqlite3"
        if legacy.exists() and not self.path.exists():
            with closing(sqlite3.connect(legacy)) as src,closing(sqlite3.connect(self.path)) as dst:
                src.backup(dst)
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("CREATE TABLE IF NOT EXISTS course_maps(course TEXT PRIMARY KEY, revision TEXT, body TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS school(id INTEGER PRIMARY KEY, body TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS preparation_checkpoints(course TEXT PRIMARY KEY, body TEXT)")
            db.execute("INSERT OR IGNORE INTO school VALUES(1,?)",(json.dumps(initial()),))

    def pages(self,key):
        with closing(sqlite3.connect(self.lib.db)) as db:
            return json.loads(db.execute("SELECT pages FROM docs WHERE id=?",(key,)).fetchone()[0])

    def _opening(self, key, room, rows, docs, graph_for):
        """Resolve the exact teaching anchor once per plan entry, never per UI poll."""
        from lesson_steps import preview

        prep=room.get("preparation")
        if (not prep or prep["phase"]=="running" or ((self.ai_only or prep.get("requireAI")) and prep["phase"]!="ready")
                or room["archive"] or room["quiz"]
                or (room["learning"].get("position") or {}).get("line")):
            self._openings.pop(key,None)
            return
        excluded=room.get("excluded",[])
        row=next((r for r in rows if r["k"]==key and r["doc"] not in excluded),None)
        if row is None and not (self.ai_only or prep.get("requireAI")):
            row=next((r for r in tasks(room,docs) if r["doc"] not in excluded),None)
        if not row or row["doc"] not in room["ids"] or row["doc"] not in docs or docs[row["doc"]]["paused"]:
            self._openings.pop(key,None)
            return
        doc=row["doc"]
        stamp=(prep["id"],prep["revision"],row["uid"],row["page"],docs[doc]["version"],row.get("topicIds"))
        cached=self._openings.get(key)
        if cached and cached[0]==stamp:
            return dict(cached[1])
        start=dict(doc=doc,uid=row["uid"],page=row["page"],minutes=row["minutes"])
        if row.get("review"):
            start.update(review=True,concept=row["concept"])
        else:
            graph=graph_for(key,room) if row.get("topicIds") or room.get("outline",{}).get("mode")=="wiki" else None
            pages=apply_pages(self.pages(doc),doc,graph or {})
            i=next((r["line"] for n in (graph or {}).get("nodes",[]) if n["id"] in row.get("topicIds",[])
                    for r in n["refs"] if r["doc"]==doc and r["page"]==row["page"]),0)
            point=preview(docs[doc],pages,row["page"],i)
            if point:
                # Keep the plan uid as an optimistic lock, even if a title page
                # was skipped. The bookmark must instead use the actual page.
                start.update(page=point["page"],i=point["i"],line=point["line"][:250],
                             question=point["question"][:240])
                # Preserve any OCR gaps on the path to the first usable line.
                start.update(fromPage=row["page"],fromIndex=i)
                if row.get("topicIds"):
                    first_topic = next((n for n in (graph or {}).get("nodes",[])
                                        if n["id"] == row["topicIds"][0]), None)
                    if first_topic:
                        start.update(title=first_topic["label"], goal=first_topic["goal"])
                if docs[doc]["goal"] == "overview" and not row.get("topicIds"):
                    task = next((t for t in docs[doc]["tasks"] if t["uid"] == row["uid"]), None)
                    if task:
                        start["question"] = task["detail"]
                target=next((t for t in docs[doc]["tasks"] if t["uid"]==point.get("uid")),None)
                if target and row["page"]!=point["page"]:
                    start.update(target=target["uid"],minutes=target["minutes"])
            else:
                start.update(missing=True)
        self._openings[key]=(stamp,start)
        return dict(start)

    def call(self,op="get",a=None,now=None,*,agent=None):
        a=a or {}; now=now or self.simulated_time or datetime.now()
        with self.lock,closing(sqlite3.connect(self.path)) as db,db:
            db.execute("BEGIN IMMEDIATE")
            raw=db.execute("SELECT body FROM school").fetchone()[0]
            s=json.loads(raw)
            if op=="saveSplitWidths":
                widths=a.get("widths")
                check(isinstance(widths,dict) and all(
                    name in ("teachers","reader") and type(px) is int and 1<=px<=16384
                    for name,px in widths.items()),"请检查分栏宽度。")
                if s.get("splitWidths",{})!=widths:
                    s["splitWidths"]=widths
                    s["revision"]+=1
                    db.execute("UPDATE school SET body=?",(json.dumps(s),))
                return {}
            docs={p["id"]:p for p in self.lib.list()}
            rooms=s["rooms"];k=a.get("k","home")

            def discard_preparation(course, room):
                db.execute("DELETE FROM preparation_checkpoints WHERE course=?", (course,))
                preparation.discard(room)

            for index,(key,room_data) in enumerate(rooms.items()):
                if key!="home":
                    ids=syllabus.membership(room_data,docs)
                    if ids!=room_data["ids"]:
                        # A deleted material must not silently rejoin a class if the
                        # same bytes are later imported under a different teacher.
                        discard_preparation(key, room_data)
                        tutor.detach(room_data,set(room_data["ids"])-set(ids))
                        room_data.pop("bot",None)
                        rooms["home"].pop("bot",None)
                        s["botInbox"]=[j for j in s.get("botInbox",[]) if key not in (j["from"],j["k"])]
                        room_data["ids"]=ids
                        room_data["excluded"]=[i for i in room_data.get("excluded",[]) if i in ids]
                        if (room_data.get("bookmark") or {}).get("doc") not in ids:room_data["bookmark"]=None
                    outline=room_data.get("outline",{})
                    if outline and (ids!=outline.get("docs") or outline.get("schema")!=syllabus.SCHEMA):
                        db.execute("DELETE FROM course_maps WHERE course=?",(key,))
                        room_data.pop("outline",None)
                        room_data.pop("studyOrder",None)
                prep=room_data.get("preparation")
                if prep and prep["revision"]!=room_data.get("outline",{}).get("revision"):
                    discard_preparation(key, room_data)
                tutor.initialize(room_data,key)
                room_data.setdefault("avatar",0 if key=="home" else 1+(index-1)%4)
            check(k in rooms,"找不到老师")
            c=rooms[k];p=s["proposal"];result=None
            active=(c["quiz"] or {}).get("id")
            message_start=len(c["messages"])
            if agent:
                if active:
                    quiz=tutor.public_quiz(c["learning"],active)
                    agent["exercise"]={i:quiz[i] for i in ("q","options","stage","studentStep","draftAnswer")}
                    if op=="answer":
                        if "choice" in a and a["choice"] in (0,1) and quiz["options"]:
                            agent["exercise"]["选择"]=quiz["options"][a["choice"]]
                        agent["exercise"]["依据"]=str(a.get("reason",""))[:300]
                check(not c["archive"],"这门课程已经归档。")
                stamp=bots.stamp(s,k,docs)
                if agent["preview"]:
                    agent["stamp"]=stamp
                else:
                    check(stamp==agent["stamp"],"课程、作答或日程刚刚更新，请从当前进度重试。")
                agent["stuck"]=bool(op in ("chat","lesson") and re.search(tutor.STUCK,agent["question"]))
                c["_agentTeaching"]=True
            if op in ("draft","chat","other"):
                # Old courses and surviving documents after removal may not have
                # a local index yet. Never trigger a cloud request to rebuild it.
                for key,subject in rooms.items():
                    if (key!="home" and subject["ids"] and not subject["archive"]
                            and "studyOrder" not in subject and (op!="chat" or key==k or k=="home")):
                        syllabus.rebuild(db,key,subject,docs,self.pages)
            if p and not valid_proposal(p,s,docs,now,ai_only=self.ai_only):
                s["proposal"]=None
                say(rooms["home"],"原提案的时间或学习进度已变化，已作废。请重新生成。",action="draft")
            p=s["proposal"]
            def graph_for(key, room):
                # Reading a portrait must never trigger OCR, AI, or rebuild a course.
                outline = room.get("outline") or {}
                record=db.execute("SELECT body FROM course_maps WHERE course=? AND revision=?",
                                  (key,outline.get("revision"))).fetchone()
                if record:
                    try:
                        return json.loads(record[0])
                    except (ValueError, TypeError):
                        return None
            def course_pages(doc):
                pages=self.pages(doc)
                for owner,room in rooms.items():
                    if doc in room["ids"] and room.get("outline",{}).get("mode")=="wiki":
                        graph=graph_for(owner,room)
                        if graph:apply_pages(pages,doc,graph)
                        break
                return pages
            def prepared_graph(generated):
                graph=wiki_append.integrate(graph_for(k,c) or {},generated,c["preparation"]["added"])
                graph["automatic"]=True
                return graph

            def prepared(phase,reason="",generated=None):
                prep=c["preparation"]
                if generated is not None:
                    graph=prepared_graph(generated)
                    c.setdefault("studyOrder",{})["before"]=study_route.order(graph)
                    prep["revision"]=syllabus.store(db,k,c,c["ids"],graph)
                prep.update(phase=phase,step="",reason=reason)
                # The coordinator proposes a plan. Never approve one, replace a user
                # draft or resurrect a proposal the student has already declined.
                pending=s["proposal"]
                if ((phase == "ready" or not (self.ai_only or prep.get("requireAI"))) and s["version"]==prep["version"] and
                    (pending is None or pending.get("automatic")) and not prep.get("manualPlan")):
                    proposal=propose(s,docs,now,s["settings"],source=k,wiki=graph_for,ai_only=self.ai_only)
                    proposal["automatic"]=True
                    proposal.pop("previous",None)
                text={"ready":"教学计划已制定","local":"已按课件制定学习计划",
                      "failed":"AI 备课未完成","stopped":"备课已停止"}[phase]
                preparation.status_text(c,text)
                if (phase=="ready" and a.get("invite") and not c["learning"]["position"] and not c["quiz"]
                        and not c["mute"] and s["settings"]["enabled"]):
                    queue_bot(s,k,k,"首课邀请",now,opening=prep["id"])
            if op=="portrait":
                from portrait import build_portrait
                return build_portrait(s,docs,now,graph_for)
            if op=="reviseNote":
                check(k!="home" and not c["archive"],"请选择在学课程。")
                lesson_memory.correct(c,a,now)
                s["botInbox"]=[j for j in s.get("botInbox",[]) if not (
                    j["k"]==k and (j.get("noteId")==a["id"] or (j["from"]==k and j["reason"]=="未解卡点")))]
            elif op=="_dispatch":
                result=dispatch(s,docs,now,a.get("focused"))
            elif op=="_deliver" and agent:
                job=next((j for j in s.get("botInbox",[]) if j["id"]==a["id"] and j["k"]==k),None)
                check(job and not c["mute"] and s["settings"]["enabled"] and c["snooze"]<=now.timestamp()
                      and job["version"]==s["version"],"跟进已失效。")
                source=job["from"]
                agent.update(job=job,focused=a["focused"],handoff=source!="clock",
                             event={"来源":teacher_label(rooms[source]) if source in rooms else "到期检查",
                                    "原因":job["reason"],"依据":job.get("hint","")})
                if job.get("noteId"):
                    check(lesson_memory.still_needed(c,docs,job),"卡点已有变化。")
                    agent["event"]["任务"]="核对这次困难是否已有进展，未解决时简短邀请学生试一个不同的例子。已解决则 NO_REPLY。"
                if job.get("opening"):
                    rows=s["proposal"]["plan"] if s["proposal"] else live(s,docs,now)
                    opening=self._opening(k,c,rows,docs,graph_for)
                    if (not opening or opening.get("review") or opening.get("missing") or
                            job["opening"]!=c.get("preparation",{}).get("id")):
                        s["botInbox"].remove(job)
                        return {}
                    agent["invitation"]=opening
                    agent["event"]["任务"]="结合首个知识点提出一个具体的生活问题，简短说明学它的用处并邀请开始。不要替学生推进进度。"
                    agent["event"]["开场小点"]=opening["line"]
                if type(job.get("minutes")) is int:
                    agent["availability"]=dict(kind="plan",minutes=job["minutes"],slots=job["slots"])
                    agent["event"]["今天可用分钟"]=job["minutes"]
            elif op=="tick":
                result=tick(s,docs,now,a.get("focused"))
            elif op=="_prepare":
                result=preparation.current(c,a.get("job"))
                if result:
                    if a.get("preview") == "profile":
                        graph = prepared_graph(a["graph"])
                        profile = study_route.network(graph,c,docs,now)["summary"]
                        return dict(知识点=profile["topics"], 已独立验证=profile["verified"],
                                    尚待验证=profile["topics"]-profile["verified"], 到期复测=profile["reviewDue"])
                    if a.get("preview") == "plan":
                        prepared("ready", generated=a["graph"])
                        proposal = s["proposal"]
                        rows = [task for task in (proposal or {}).get("plan",[]) if task["k"]==k]
                        draft = dict(状态="课表草案待学生确认" if rows else "知识网络已就绪，当前可用时段内没有新任务",
                                     本科任务数=len(rows), 本科学习分钟=sum(task["minutes"] for task in rows),
                                     第一项=rows[0].get("topicTitle",rows[0]["title"]) if rows else "")
                        # The agent gets a preview. Persist only on final
                        # publication, through the same guarded transaction.
                        db.rollback()
                        return draft
                    if a.get("loadCheckpoint"):
                        row = db.execute("SELECT body FROM preparation_checkpoints WHERE course=?", (k,)).fetchone()
                        return json.loads(row[0]) if row else {}
                    if "checkpoint" in a:
                        db.execute("INSERT OR REPLACE INTO preparation_checkpoints VALUES(?,?)",
                                   (k, json.dumps(a["checkpoint"], ensure_ascii=False)))
                    if a.get("phase"):
                        prepared(a["phase"],a.get("reason",""),a.get("graph"))
                        if a.get("unverified"):
                            c["preparation"]["unverified"] = a["unverified"]
                        if a["phase"] == "ready":
                            if a.get("summary"):
                                c["preparation"]["summary"] = a["summary"]
                            db.execute("DELETE FROM preparation_checkpoints WHERE course=?", (k,))
                    elif "step" in a:
                        c["preparation"].update(step=a["step"],calls=a.get("calls",c["preparation"].get("calls",0)))
            elif op=="stopPreparation":
                check(preparation.current(c,a.get("job")),"老师已完成备课或课件已经更新。")
                prepared("stopped",preparation.STOPPED)
            elif op=="prepareExisting":
                outline=c.get("outline",{})
                previous=c.get("preparation",{})
                check(k!="home" and c["ids"]==a.get("ids") and previous.get("phase") in (None,"local")
                      and outline.get("revision")==a.get("revision")
                      and outline.get("mode")!="wiki" and not outline.get("checked"),
                      "课程已变化，请刷新后查看。")
                prep=prepare_message(c,c["ids"][:],docs,s["version"],a)
                if not prep["cloud"]:
                    prepared("local",a.get("localReason",""))
            elif op=="retryPreparation":
                prev=c.get("preparation",{})
                check(prev.get("phase") in ("failed","stopped") and prev.get("id")==a.get("job")
                      and prev["revision"]==c.get("outline",{}).get("revision"),"请从当前课件重新发起备课。")
                prepare_message(c,prev["added"],docs,s["version"],
                                dict(notes=prev["notes"],cloud=True,requireAI=a.get("requireAI")))
            elif op=="enroll":
                ids=list(dict.fromkeys(a["ids"]))
                check(ids and all(i in docs for i in ids),"请先选择材料")
                for r in rooms.values():
                    check(r==c or not set(ids)&set(r["ids"]),"已有材料属于「"+r["name"]+"」，请在原老师处继续。")
                if k=="home":
                    name=a["name"].strip()[:40]
                    check(name and all(name!=r["name"] for r in rooms.values()),"请用不同的课程名，或在原老师处追加。")
                    k=token();rooms[k]=c=room(name,[])
                    set_identity(c,a,1+(len(rooms)-2)%4)
                tutor.initialize(c,k)
                added=[i for i in ids if i not in c["ids"]]
                quick=a.get("quick") is True
                if quick:
                    check(added and not c["archive"],"没有可添加的新课件。")
                    check(c.get("preparation",{}).get("phase")!="running","正在为这门课备课，请稍后追加。")
                    preparation.apply_exam(c,a)
                c["ids"].extend(added)
                if added:
                    discard_preparation(k, c)
                    if not quick:
                        todo=tasks(c,docs)
                        title=todo[0]["title"] if todo else "已有材料"
                        say(c,f'我是你的{c["name"]}老师，收到 {len(added)} 份材料。共 {sum(docs[i]["count"] for i in c["ids"] if i in docs)} 页。我们从「{title}」继续？',action="read")
                        say(rooms["home"],c["name"]+"的材料有更新。核对考试节点后，可以一起排课。",action="draft")
                    try:
                        syllabus.rebuild(db,k,c,docs,self.pages,append=True)
                    except (ValueError,KeyError,IndexError,TypeError,RecursionError):
                        db.execute("DELETE FROM course_maps WHERE course=?",(k,))
                        c.pop("outline",None)
                        c.pop("studyOrder",None)
                        say(c,"材料已保存。自动整理中断，可以在「课程知识体系」重试。")
                    if quick:
                        s["proposal"]=None
                        prep=prepare_message(c,added,docs,s["version"],a)
                        if not prep["cloud"]:
                            prepared("local",a.get("localReason",""))
            elif op in ("courseMap","resetMap"):
                check(k!="home","请选择学科老师。")
                if op=="resetMap":
                    check(a.get("revision")==c.get("outline",{}).get("revision"),"知识体系已更新，请重新打开。")
                    graph=syllabus.rebuild(db,k,c,docs,self.pages)
                    discard_preparation(k, c)
                    s["proposal"]=None
                else:graph=syllabus.read(db,k,c,docs,self.pages)
                result=dict(graph=graph,network=study_route.network(graph,c,docs,now),revision=c["outline"]["revision"],archive=c["archive"],
                            files=[dict(id=i,name=docs[i]["name"],pages=docs[i]["count"],
                                ocr=docs[i].get("ocrPages",[]),missing=docs[i].get("unreadablePages",[]),
                                warnings=docs[i].get("parseWarnings",[]),paused=docs[i]["paused"],
                                excluded=i in c.get("excluded",[])) for i in c["outline"]["docs"]])
            elif op=="teachPoint":
                check(k!="home" and not c["archive"] and not c["quiz"],"请先完成或暂放当前题，再讲解其他知识点。")
                check(c.get("outline") and c["outline"]["revision"]==a.get("revision"),"课件已更新，请重新打开知识体系。")
                doc,page,line=a["doc"],a["page"],a["line"]
                check(doc in c["ids"] and doc in docs and not docs[doc]["paused"]
                      and type(page)==int and type(line)==int,"课件不可用，请检查材料或恢复计划。")
                index=syllabus.read(db,k,c,docs,self.pages)
                node=next((n for n in index["nodes"] if n["id"]==a.get("topic",n["id"]) and any(
                    (r["doc"],r["page"],r["line"])==(doc,page,line) for r in n["refs"])),None)
                check(node,"请从课程知识体系选择原文。")
                pages=apply_pages(self.pages(doc),doc,index)
                match=next((t for t in docs[doc]["tasks"] if t["page"]==page and not t["done"]),None)
                ref=dict(doc=doc,page=page,uid=match["uid"] if match else "")
                c["learning"]["position"]=dict(**ref,i=line)
                tutor.teach(c,ref,pages,docs,now,"anchor")
                if not agent and index.get("mode")=="wiki":
                    say(c,"课程 Wiki · "+node["label"]+"\n"+node["summary"]+"\n学习目标 · "+node["goal"],
                        reason=("本地原页" if node.get("local") else "AI 备课" if index.get("automatic") else "已确认的备课内容")+" · 请结合原页核对")
            elif op=="identity":
                set_identity(c,a,c["avatar"])
            elif op=="course":
                check(k!="home","请选择学科")
                exam=a["exam"];due=a["due"]
                if exam:datetime.fromisoformat(exam)
                if due:datetime.strptime(due,"%Y-%m-%d")
                check(not due or not exam or due<=exam[:10],"第一轮不能晚于考试")
                c["combine"]=a.get("combine",c.get("combine",False)) is True
                c.update(exam=exam,due=due,scope=a["scope"][:180],excluded=[i for i in a.get("excluded",[]) if i in c["ids"]])
                say(c,"已记录目标，现有课表未移动。",action="draft")
            elif op in ("archive","mute"):
                check(k!="home" or op!="archive","班主任不可归档")
                c[op]=not c[op]
                if op=="archive":
                    if c["archive"]:discard_preparation(k, c)
                    s.get("clarifications",{}).pop(k,None)
                    if s.get("dialogue",{}).get("room")==k:s.pop("dialogue",None)
            elif op=="seen":
                c["unread"]=0
            elif op=="answerScratch":
                qid=a.get("id")
                check(k!="home" and not c["archive"] and qid and (c["quiz"] or {}).get("id")==qid,
                      "这道题已切换，草稿未覆盖当前题。")
                item=c["learning"]["bank"][qid]
                check(a.get("revision")==item.get("inputRev",0),"另一窗口已更新答案草稿，请核对后再提交。")
                item.update(inputText=str(a["text"])[:120],inputRev=item.get("inputRev",0)+1)
                result=dict(revision=item["inputRev"])
            elif op=="scratch":
                expected=a.get("revision")
                check(expected==c.get("draftVersion",0),"另一窗口已更新草稿。已保留本窗口内容，请核对后发送。")
                c.update(draft=str(a["text"])[:800],draftVersion=expected+1)
            elif op=="clear":
                discard_preparation(k, c)
                c.pop("bot",None)
                rooms["home"].pop("bot",None)
                s["botInbox"]=[j for j in s.get("botInbox",[]) if k not in (j["from"],j["k"])]
                if k!="home":
                    path=(self.path.parent/"labs"/k/"studio.sqlite3").resolve()
                    check(path.parent.parent==(self.path.parent/"labs").resolve() and
                          path.parent.name==k,"课程实验路径不正确。")
                    if path.is_file():
                        # Commit both resets together. Keep imported materials intact.
                        db.execute("ATTACH DATABASE ? AS course_lab",(str(path),))
                        for table in ("events","journal","session"):
                            db.execute("DELETE FROM course_lab."+table)
                c.update(draft="",draftVersion=c.get("draftVersion",0)+1,snooze=0,started="")
                if s.get("dialogue",{}).get("room")==k:s.pop("dialogue",None)
                s.get("clarifications",{}).pop(k,None)
                c.pop("receipt",None)
                c.pop("outline",None)
                c.pop("studyOrder",None)
                db.execute("DELETE FROM course_maps WHERE course=?",(k,))
                if k=="home":s.pop("coordination",None)
                else:
                    log=s.get("coordination",{})
                    if log:log["receipts"]=[r for r in log["receipts"] if r["k"]!=k]
                c.pop("learning",None)
                c.pop("previous",None)
                c.update(messages=[],proof=[],seen=[],bookmark=None,quiz=None,unread=0)
                tutor.initialize(c,k)
            elif op=="later":
                snooze(s,c,now)
            elif op=="quiet":
                s["silent"]="" if s["silent"]==clock(now)[:10] else clock(now)[:10]
            elif op=="settings":
                opts={i:a[i] for i in ("quiet","wake","enabled","alerts","limit","hotkey")}
                s["settings"]=settings(s["settings"],opts)
            elif op=="draft":
                if self.ai_only:
                    check(any(not r["archive"] and r.get("outline",{}).get("mode")=="wiki" for r in rooms.values()),
                          "完成至少一门课的 AI 备课后，就可以安排课表。")
                s.pop("dialogue",None)
                s.pop("clarifications",None)
                opts={i:a[i] for i in ("minutes","start","exceptions") if i in a}
                today=a.get("today")
                check(today is None or 0<=today<=1440,"请输入有效分钟数")
                propose(s,docs,now,settings(s["settings"],opts),today,wiki=graph_for,ai_only=self.ai_only)
                k="home"
            elif op=="restoreProposal":
                check(p and a["id"]==p["id"] and valid_proposal(p.get("previous"),s,docs,now,ai_only=self.ai_only),"上份草案已失效。")
                s["proposal"]=p["previous"]
                s.pop("dialogue",None)
                say(rooms["home"],"已恢复上份草案，已确认的课表没有变化。",action="review")
                k="home"
            elif op in ("approve","reject","other"):
                s.pop("dialogue",None)
                s.pop("clarifications",None)
                check(p and a["id"]==p["id"],"方案已失效，请重新生成。")
                s["proposal"]=None
                if op=="approve":
                    if p.get("slots"):
                        # Once approved these slots supersede this date's old exception.
                        p["opts"]["exceptions"]="\n".join(
                            line for line in p["opts"]["exceptions"].splitlines()
                            if line.strip() and line.split()[0]!=clock(now)[:10])
                        s["approvedSlots"]={"day":clock(now)[:10],"slots":p["slots"]}
                    elif p.get("today") is not None:s.pop("approvedSlots",None)
                    old_plan=live(s,docs,now)
                    s["history"].append(dict(plan=s["plan"],at=clock(now),version=s["version"]))
                    s["plan"]=p["plan"];s["version"]+=1
                    for field in ("start","minutes","exceptions"):s["settings"][field]=p["opts"][field]
                    for r in rooms.values():r.update(started="")
                    say(rooms["home"],"新课表已经生效。各科将按你确认的时间跟进。")
                    receipts=faculty.acknowledge(rooms,old_plan,s["plan"],p["id"],s["version"],
                                                  clock(now),s["settings"]["enabled"],say)
                    s["coordination"]=dict(version=s["version"],root=p["id"],receipts=receipts)
                elif op=="reject":say(rooms["home"],"保留原课表，不做调整。")
                else:propose(s,docs,now,p["opts"],p["today"],not p["reverse"],p.get("slots",()),p.get("source","home"),p,wiki=graph_for,ai_only=self.ai_only)
            elif op=="chat":
                q=a["text"].strip()[:800];check(q,"请先输入消息")
                if "draftVersion" in a:
                    check(a["draftVersion"]==c.get("draftVersion",0),"草稿在另一个窗口更新过，请重新核对。")
                if "readingPage" in a:
                    source=a["readingPage"]
                    doc,page=source["doc"],int(source["page"])
                    check(k!="home" and not c["archive"] and doc in c["ids"] and doc in docs
                          and not docs[doc]["paused"] and 0<page<=docs[doc]["count"],"该课件页已不可用于提问。")
                    check(not c["quiz"],"请先答完或暂放手上的题，再问这页。")
                    match=next((t for t in tasks(c,docs) if t["doc"]==doc and t["page"]==page),None)
                    c["bookmark"]=dict(doc=doc,page=page,uid=match["uid"] if match else "")
                    say(c,f"《{docs[doc]['name']}》第 {page} 页\n{q}",True)
                else:
                    say(c,q,True)
                if c.get("draft","").strip()==q:
                    c.update(draft="",draftVersion=c.get("draftVersion",0)+1)
                if not agent:
                    k=conversation(s,docs,now,k,q,course_pages,graph_for)
                else:
                    prior=s.setdefault("clarifications",{}).pop(k,None)
                    recent=prior and 0<=now.timestamp()-prior["at"]<=900 and prior["day"]==clock(now)[:10]
                    intent=parse_message(q,now,prior["intent"] if recent else None)
                    if intent["kind"]=="clarify":
                        s["clarifications"][k]=dict(intent=intent,day=clock(now)[:10],at=now.timestamp())
                    if intent["kind"]=="quiet":
                        if agent["preview"]:
                            db.rollback()
                            return None
                    agent["availability"]=intent
                    control=tutor.question_intent(q)
                    if k!="home" and intent["kind"]!="plan":
                        ref=current_page(c,docs)
                        if re.search("我懂了|我会了|明白了|已经理解",q) and not re.search(tutor.STUCK,q):
                            l=c["learning"]
                            tutor.event(l,"understood",l["state"]["last_concept"] or "自报理解",now)
                            s["botInbox"]=[j for j in s.get("botInbox",[]) if not (
                                j["k"]==k and j["from"]==k and j["reason"]=="未解卡点")]
                        elif c["quiz"]:
                            agent["graded"]=True
                            tutor.handle(c,docs,course_pages,ref,"chat",{"text":q},now)
                        elif ref and (control in ("continue","hint") or re.search(tutor.STUCK,q)
                                      or not c["learning"]["position"] or "readingPage" in a):
                            intent="continue" if control=="continue" else "stuck" if re.search(tutor.STUCK,q) else "ask"
                            tutor.teach(c,ref,course_pages(ref["doc"]),docs,now,intent)
            elif op=="answerAI":
                say(c,a["reply"][:4500],reason=a.get("providerLabel","AI")+" · 依据已确认的课件摘录")
            elif op in ("select","visit","follow"):
                doc=a["doc"];page=int(a["page"])
                check(doc in c["ids"] and doc in docs and 0<page<=docs[doc]["count"],"未关联此页")
                match=next((t for t in tasks(c,docs) if t["doc"]==doc and t["page"]==page),None)
                ref=dict(doc=doc,page=page,uid=match["uid"] if match else "")
                c["bookmark"]=ref
                if op!="select":
                    if ref not in c["seen"]:c["seen"].append(ref)
                    if op=="visit":c["started"]=ref["uid"]
                if op=="follow" and a.get("repeat") and (not c["exam"] or c["exam"]>clock(now)):
                    for row in tutor.reviews(c,docs,now):
                        if row["doc"]==doc and row["page"]==page:
                            result=notice(s,k,"repeat"+str(row["evidence"]),f"又回到第 {page} 页。「{row['concept']}」还需要复测，来试试？","reviews","当前页与待验证的作答记录相符",now,a.get("focused"))
                            break
            elif op=="startPrepared":
                check(k!="home" and not c["archive"] and not c["quiz"],"请先完成或暂放当前练习。")
                rows=s["proposal"]["plan"] if s["proposal"] else live(s,docs,now)
                first=self._opening(k,c,rows,docs,graph_for)
                check(first and first["uid"]==a.get("uid") and
                      ("job" not in a or a["job"]==c["preparation"]["id"]),
                      "已开始学习或课表有变动，请从当前进度继续。")
                if first.get("review"):
                    tutor.handle(c,docs,course_pages,current_page(c,docs),"reviewPoint",
                                 dict(concept=first["concept"]),now)
                else:
                    ref=dict(doc=first["doc"],page=first.get("fromPage",first["page"]),uid=first["uid"])
                    c["learning"]["position"]=dict(**ref,i=first.get("fromIndex",0))
                    tutor.teach(c,ref,course_pages(ref["doc"]),docs,now,"ask")
            elif op=="labResult":
                tutor.lab_result(c,a["ref"],a["row"],now)
            elif agent and op=="quiz":
                check(k!="home","请选择一门课。")
                ref=current_page(c,docs)
                check(ref,"请先选择一页课件。")
                lines,index=tutor.focus(c,ref,course_pages(ref["doc"]))
                if agent["preview"] and (c["quiz"] or not lines):
                    # A supported local exercise owns its answer key and grading lifecycle.
                    db.rollback()
                    return None
                agent["question"]="用刚才的知识点出一道能独立作答的情境题。只给题干和必要条件，等我作答。"
            elif agent and op=="reflect":
                pass
            elif agent and op=="lesson" and c["quiz"]:
                agent["graded"]=True
                tutor.handle(c,docs,course_pages,current_page(c,docs),"lesson",a,now)
            elif agent and op=="lesson":
                check(k!="home","请选择一位学科老师。")
                ref=current_page(c,docs)
                check(ref,"请先选择一页课件。")
                intent="stuck" if re.search(tutor.STUCK,a.get("text","")) else "continue"
                tutor.teach(c,ref,course_pages(ref["doc"]),docs,now,intent)
            elif op in tutor.OPS:
                check(k!="home","请选择一位学科老师。")
                if op=="answer" and "inputRevision" in a:
                    item=c["learning"]["bank"].get(a.get("id"),{})
                    check(item.get("inputRev",0)==a["inputRevision"],"另一窗口已更新答案，请核对后再提交。")
                tutor.handle(c,docs,course_pages,current_page(c,docs),op,a,now)
            else:check(op=="get","未知操作")
            if agent:
                c.pop("_agentTeaching")
                recent=[m for m in c["messages"][message_start:] if not m["mine"]]
                if any(m.get("lessonEnd") for m in recent) or (c["quiz"] and op=="startPrepared"):
                    if agent["preview"]:
                        db.rollback()
                        return None
                ref=agent.get("invitation") or current_page(c,docs)
                if agent["preview"]:
                    if recent:agent["feedback"]="\n".join(m["text"] for m in recent)[-1000:]
                    context=bots.build(s,k,docs,now,course_pages,graph_for(k,c),ref,teacher_label(c),agent)
                    db.rollback()
                    return context
                if agent["reply"] and agent.get("exercise") and c["quiz"] and recent:
                    # A hint is delivered once. The original grading outcome remains in the evidence ledger.
                    for msg in recent:
                        if msg.get("reason","").startswith(("核对步骤","L")):
                            c["messages"].remove(msg)
                            c["unread"]=max(0,c["unread"]-1)
                result=respond(s,k,c,docs,now,agent,ref,course_pages,graph_for)
            if active and op in ("answer","chat","reveal"):
                item=c["learning"]["bank"].get(active)
                if item and (op in ("answer","reveal") or (c["learning"]["state"]["questions"][active]["status"]!="open")):
                    item.pop("inputText",None)
                    item["inputRev"]=item.get("inputRev",0)+1
            if s["proposal"] and s["proposal"]["basis"]!=fingerprint(s,docs):
                s["proposal"]=None
                say(rooms["home"],"材料或节点已变，旧提案失效。",action="draft")
            if self.simulated_time is not None:
                for key,room_data in rooms.items():
                    for message in room_data["messages"]:
                        if not message.get("simulated"):
                            message.update(at=clock(now),simulated=True)
            if op in ("reject","approve","restoreProposal","draft","other") or (
                    op=="chat" and s.get("proposal") and not s["proposal"].get("automatic")):
                for subject in rooms.values():
                    if subject.get("preparation",{}).get("phase")=="running":
                        subject["preparation"]["manualPlan"]=True
            if json.dumps(s)!=raw:
                s["revision"]+=1
                db.execute("UPDATE school SET body=?",(json.dumps(s),))
            if op in ("_dispatch","_deliver","tick","follow","courseMap","resetMap","_prepare","answerScratch"):return result
            s["plan"]=live(s,docs,now)
            rows=s["proposal"]["plan"] if s["proposal"] else s["plan"]
            for key,r in rooms.items():
                r["next"]=current_page(r,docs)
                if (prep := r.get("preparation")):
                    r["opening"]=self._opening(key,r,rows,docs,graph_for)
                    if prep.get("unverified") or preparation.legacy_coverage(prep):
                        legacy = preparation.legacy_coverage(prep)
                        graph = (graph_for(key, r) or {}) if legacy else {}
                        affected = preparation.coverage(prep, docs, graph.get("warnings", ()))
                        r["preparation"] = dict(prep, coverage=affected)
                        r["preparation"].pop("unverified", None)
                        if legacy:
                            r["preparation"]["reason"] = "" if affected else "有部分内容未纳入知识网络。原课件仍可打开。"
                if r["quiz"]:
                    item=r["learning"]["bank"][r["quiz"]["id"]]
                    r["answerInput"]=dict(text=item.get("inputText",""),revision=item.get("inputRev",0))
                r.pop("bot",None)
                r["messages"]=r["messages"][-100:]
                r.pop("studyOrder",None)
                tutor.project(r,docs,now)
            s["docs"]={i:dict(name=d["name"],count=d["count"],done=sum(t["done"] for t in d["tasks"]),total=len(d["tasks"]),paused=d["paused"],version=d["version"],
                         **(dict(parser=d["parser"],warnings=d["parseWarnings"],ocr=len(d["ocrPages"]),
                                 missing=len(d["unreadablePages"])) if "parseWarnings" in d else {}))
                       for i,d in docs.items()}
            s["selected"]=k;s["today"]=clock(now)[:10]
            s.pop("botInbox",None)
            s.pop("botBudget",None)
            return s
