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
import course_path
import preparation
import wiki_append
from learning_model import LearningModel
from learning_model.policy import PRESETS, active_source
import learning_flow
import learning_review
from availability import parse as parse_message
from research import may_search, public_lookup

MENTOR_INTRO = "导入学习材料，或先告诉 Mentor 你想学什么。"
LEGACY_INTRO = "我是你的班主任。先把一门课的 PPT 交给我，我会请学科老师接手。告诉我考试日期和每天的空档，我们一起定下第一张课表。"
LEGACY_INTROS = {
    LEGACY_INTRO,
    "我是 Mentor，你的学习管理助手。我帮你跟进目标、记住进度，也可以根据你现在有的时间，推荐下一步先做什么。导入材料后，Dot 会陪你理解和练习。",
    "我是 Mentor。导入一门课的 PDF 或 PPTX，就会有一个 Dot 陪你学这门课。告诉我各科考试日期和你的空档，我可以帮你安排复习。",
}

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
    check(type(avatar) is int and 0<=avatar<5,"请选择头像")
    check(len(nickname)<=12,"称呼最多 12 个字")
    c.update(nickname=nickname,avatar=avatar)

def display_name(c, key):
    return c.get("nickname") or ("Mentor" if key == "home" else f'{c["name"]} Dot')


def conversation_label(c, key):
    name = display_name(c, key)
    if key != "home" and c.get("nickname"):
        return f'{name} · {c["name"]}'
    return name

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
    s=dict(rooms={"home":room("学习计划",[])},plan=[],proposal=None,history=[],version=0,
           settings=dict(start="19:00",minutes=60,exceptions="",quiet="22:00",wake="08:00",limit=3,
                         enabled=True,alerts=True,hotkey="M"),silent="",sent={},bells=[],revision=0)
    say(s["rooms"]["home"],MENTOR_INTRO,action="create")
    return s

def fingerprint(s,docs):
    data=[s["version"],[(k,c["exam"],c["due"],c["archive"],c["scope"],c.get("excluded",[]),c.get("combine",False),[(m.get("evidence"),m.get("due")) for m in c.get("learning",{}).get("state",{}).get("concepts",{}).values() if m.get("evidence")],[(i,docs[i]["version"]) for i in c["ids"] if i in docs]) for k,c in s["rooms"].items()]]
    intent_revisions = [(key, room["learningIntentRevision"]) for key, room in s["rooms"].items()
                        if room.get("learningIntentRevision")]
    if intent_revisions:
        data.append(intent_revisions)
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

def schedule(s,docs,opts,now,today=None,reverse=False,slots=(),wiki=None,ai_only=False,learning_gaps=None):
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
        gap=(learning_gaps or {}).get(k,{})
        goal=gap.get("intent",{})
        if goal.get("finished"):
            continue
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
        suggested=gap.get("suggested")
        if suggested and goal.get("mode") in ("course","session"):
            todo=sorted(todo,key=lambda task: (task["doc"],task["page"])!=(suggested["doc"],suggested["page"]))
        bids.append(faculty.bid(k,deadline(c),todo,review,order,c.get("combine",False)))
        materials[k]={t["uid"]:t for t in lessons}
    return faculty.publish(bids,materials,days,reverse)

def valid_proposal(p,s,docs,now,ai_only=False):
    return (p and (not ai_only or all(
                (s["rooms"].get(row["k"],{}).get("outline") or {}).get("mode")=="wiki"
                for row in p.get("plan",[]))) and p['basis']==fingerprint(s,docs) and p["at"][:10]==clock(now)[:10]
            and (not p["plan"] or p["plan"][0]["start"]>=clock(now)))

def propose(s,docs,now,opts,today=None,reverse=False,slots=(),source="home",alternative=None,wiki=None,ai_only=False,
            learning_gaps=None,announce=True):
    remembered=s.get("approvedSlots",{})
    if (not slots and today is None and remembered.get("day")==clock(now)[:10] and
            not any(row.split()[0]==clock(now)[:10] for row in opts["exceptions"].splitlines() if row.strip())):
        slots=remembered["slots"]
    plan,gaps,team=schedule(s,docs,opts,now,today,reverse,slots,wiki,ai_only=ai_only,learning_gaps=learning_gaps)
    for report in team["reports"]:
        report["today"]=sum(t["minutes"] for t in plan if t["k"]==report["k"] and t["start"][:10]==clock(now)[:10])
    if alternative:
        # Never silently trade an achievable deadline for a different sequence.
        if plan==alternative["plan"] or any(v>alternative["gaps"].get(k,0) for k,v in gaps.items()):
            s["proposal"]=alternative
            say(s["rooms"]["home"],"已保留上份建议。要腾出更多时间，可以缩小这次的学习范围。",action="review")
            return alternative
    reasons=[]
    if plan:
        first=plan[0]
        owner=s["rooms"][first["k"]]
        limit=deadline(owner)
        reason=("上次还需独立验证或已到复测时间" if first["review"] else "按可用时段与截止时间安排")
        due=f"，{limit[5:10]} 截止" if limit!="9999" else ""
        reasons.append(f"先用 {first['minutes']} 分钟学{owner['name']}{due}。{reason}。")
        learning_goal=(learning_gaps or {}).get(first["k"], {})
        suggested=learning_goal.get("suggested") or {}
        if (first["doc"],first["page"])==(suggested.get("doc"),suggested.get("page")) and learning_goal.get("target"):
            label=learning_goal["target"]
            if isinstance(label,str):
                reasons.append("这一步对应当前目标「"+label+"」。")
    if learning_gaps:
        finished=[s["rooms"][key]["name"] for key, gap in learning_gaps.items()
                  if gap.get("intent",{}).get("finished")]
        if finished:
            reasons.append("你已结束本次学习，草案暂停安排 "+"、".join(finished[:4])+"。")
    if any(report["promoted"] for report in team["reports"]):
        reasons.append("已按课件或已确认课程本体中的先修关系调整学习顺序。")
    if team["mode"]=="review":
        reasons.append("按现有截止日期，可以提前做复测。")
    elif team["mode"]=="protected":
        reasons.append("临近截止的学习任务优先，复测随后安排。")
    old={t["uid"]:t for t in live(s,docs,now)}
    moved=[t for t in plan if t['uid'] in old and old[t['uid']]['start']!=t['start']]
    def when(t):return t['start'][5:].replace('T',' ')
    for t in moved[:2]:
        reasons.append(f"{s['rooms'][t['k']]['name']}《{t['title']}》从 {when(old[t['uid']])} 移至 {when(t)}。")
    if len(moved)>2:reasons.append(f"其余 {len(moved)-2} 处变动见对比。")
    if slots and any(row.split()[0]==clock(now)[:10] for row in opts["exceptions"].splitlines() if row.strip()):
        reasons.append("这份建议采用你刚给的今日时段。")
    if slots:reasons.append("今日时段 " + "、".join(f"{x} 起 {m} 分钟" for x,m in slots))
    p=dict(id=token(),basis=fingerprint(s,docs),at=clock(now),opts=opts,today=today,
           plan=plan,gaps=gaps,team=team,reverse=reverse,source=source,slots=list(slots),explanation="\n".join(reasons))
    if s["proposal"]:
        # At most two pending versions. Never include a draft in confirmed history.
        p["previous"]={key:value for key,value in s["proposal"].items() if key!="previous"}
    s["proposal"]=p
    if announce:
        say(s["rooms"]["home"],("今天按 "+str(today)+" 分钟试排。" if today is not None else "")+
        ("上份草案仍可恢复。" if "previous" in p else "")+
        ("还有 "+str(sum(gaps.values()))+" 分钟待安排。" if gaps else "可以查看建议，确认后更新日程。"),action="review")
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
            say(c,"Mentor 拟好了新的学习安排。你可以先做完这道题，再去学习计划查看。",action="review")
        else:k="home"
    elif k=="home":
        ts=live(s,docs,now)
        say(c,("下一项是「"+ts[0]["title"]+"」。" if ts else "可以从现有材料接着学，或者导入一份新材料。"),
            action="agenda" if ts else "create")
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
        say(c,"当前提醒已关闭。取消会话静音后可重新预约。")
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
    return (k,conversation_label(c,k),text)

def tick(s,docs,now,focused=None,finished=()):
    if not s["settings"]["enabled"]:return
    date=clock(now)[:10]; current=clock(now)
    active=live(s,docs,now)
    rooms=s["rooms"]
    behind=[t for t in active if t["k"] not in finished and t["doc"] not in rooms[t["k"]].get("excluded",[]) and t["end"]<=current and not rooms[t["k"]]["mute"] and (rooms[t["k"]]["exam"] or "9999")>current and t["uid"]!=rooms[t["k"]]["started"]]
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
        if k=="home" or k in finished or c["archive"] or c["mute"] or (c["exam"] and c["exam"]<=current):continue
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


def dispatch(s, docs, now, focused, learning=None):
    today=clock(now)[:10]
    if not s["settings"]["enabled"] or s["silent"]==today or quiet_at(s["settings"],now):
        return
    inbox=s.setdefault("botInbox",[])
    rooms=s["rooms"]
    def valid(job):
        if job.get("ontology") and learning and not learning.dependencies_valid(job["ontology"], rooms, docs, now=now):
            return False
        if learning and job["k"]!="home" and learning.intent_record(job["k"])[3] and job.get("reason")!="稍后提醒":
            return False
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
        finished={key for key in rooms if key!="home" and learning and learning.intent_record(key)[3]}
        tick(s,docs,now,focused,finished)
        s.pop("_dispatching")
    for job in inbox:
        c=rooms[job["k"]]
        if not ready(job):
            continue
        job["attempts"]=job.get("attempts",0)+1
        ledger.append(clock(now))
        return dict(k=job["k"],id=job["id"],focused=focused)


def respond(s,k,c,docs,now,agent,ref,pages,graph_for,learning=None,plan_gaps=None):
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
                          job.get("action",""),"本机提醒 · 模型暂时未连接",now,agent["focused"])
        if reply=="NO_REPLY":
            return
    memory=c.setdefault("bot",{})
    home=k=="home"
    action=""
    studying = not (agent.get("officeWork") or agent.get("research"))
    if not home and not agent.get("clarification") and studying:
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
    elif (agent["op"] in ("startPrepared","teachPoint") or "start_practice" in effects
          or agent.get("lesson_direction") in ("start","continue","stuck")):
        memory.pop("exercise",None)
    if "remember_focus" in effects:
        memory["note"]=effects["remember_focus"]["note"]
    if "schedule_followup" in effects:
        request=effects["schedule_followup"]
        due=now+timedelta(minutes=request["after_minutes"])
        if quiet_at(s["settings"],due):
            wake=datetime.fromisoformat(clock(due)[:10]+"T"+s["settings"]["wake"])
            due=wake if wake>=due else wake+timedelta(days=1)
        dependence = {"ontology": agent["ontology"]} if agent.get("ontology") else {}
        queue_bot(s,k,k,request["reason"],now,due=clock(due),**dependence)
    if "start_practice" in effects:
        tutor.handle(c,docs,pages,ref,"quiz",{},now)
    decision=agent.get("availability",{})
    has_budget=decision.get("kind")=="plan"
    can_plan = not agent.get("requireAI") or any(
        not room["archive"] and room.get("outline",{}).get("mode")=="wiki" for room in s["rooms"].values())
    if home and can_plan and "propose_plan" in effects and len(s["rooms"])>1:
        minutes=decision["minutes"] if has_budget else effects["propose_plan"]["minutes"]
        propose(s,docs,now,s["settings"],None if minutes==-1 else minutes,
                slots=decision.get("slots",()),wiki=graph_for,ai_only=agent.get("requireAI",False),
                learning_gaps=plan_gaps() if plan_gaps else None)
        action="review"
    if not home and not job and "contact_homeroom" in effects:
        reason=effects["contact_homeroom"]["reason"]
        queue_bot(s,k,"home",reason,now,minutes=decision.get("minutes"),slots=decision.get("slots",[]))
    if "ask_subject" in effects:
        request=effects["ask_subject"]
        queue_bot(s,k,request["course"],request["reason"],now)
    if not reply:
        say(c,"作答操作已保留。"+agent["failure"],reason="在线反馈暂不可用")
        return
    lesson=bool(ref and not job and not c["quiz"] and not home and not agent.get("feedback")
                and not agent.get("graded") and studying)
    presentation=effects.get("present_lesson")
    topic=""
    point=None
    wiki=False
    if lesson:
        topic,body=bots.split_lesson_reply(reply)
        reply=body or reply
        topic=topic or (presentation or {}).get("topic","") or agent.get("revisit_topic","")
        graph=graph_for(k,c)
        wiki=bool(graph and graph.get("mode")=="wiki")
        if wiki and not agent.get("cited_page"):
            point=agent.get("focus_topic")
            requested=agent.get("requested_topic")
            if not point and requested and course_path.discussion_point(graph,agent,None,topic,reply)==requested:
                position=c["learning"]["position"] or {}
                at=(ref["doc"],ref["page"],ref["line"])
                same=at==(position.get("doc"),position.get("page"),position.get("i"))
                if not same or position.get("topic")!=requested:
                    tutor.set_position(c,ref,ref["line"],pages(ref["doc"])[ref["page"]-1][ref["line"]],
                                       topic=requested,scaffold=position.get("scaffold",0) if same else 0)
                point=requested
            if point:
                topic=topic or agent.get("display_topic","")
    history=memory.setdefault("history",[])
    # A button without a message, an automatic start and a background event
    # all have replies, but none of them is a sentence spoken by the learner.
    history.append(dict(question=agent["question"][:800], reply=reply[:1100]))
    if not agent["question"]:
        history[-1]["trigger"] = agent.get("event",{}).get("原因") or {
            "lesson":"按学习进度讲解", "startPrepared":"按计划开讲", "teachPoint":"从课程本体开讲",
            "quiz":"发起练习"}.get(agent["op"], "课程操作")
    if agent.get("research"):
        history[-1]["research"] = True
    if agent.get("officeWork"):
        history[-1]["officeWork"] = True
    if topic:
        history[-1]["topic"]=topic
    if lesson and not agent.get("cited_page"):
        history[-1]["anchor"]=bots.lesson_anchor(c,ref,docs)
    if point:
        history[-1]["point"]=point
    if agent.get("related_sources"):
        history[-1]["learningSources"]=agent["related_sources"]
    del history[:-6]
    reason=""
    if agent["op"]=="quiz":
        reason="自编练习 · 在下方作答，讨论不计入独立通过"
    if "contact_homeroom" in effects:
        reason="已请 Mentor 跟进"
    if "ask_subject" in effects:
        course = effects["ask_subject"]["course"]
        reason="已请 "+display_name(s["rooms"][course],course)+" 跟进"
    if any(j.get("noteId") and j["k"]==k for j in s.get("botInbox",[])) and agent.get("stuck"):
        reason+=" · " if reason else ""
        reason+="明天再看看这个卡点"
    if "schedule_followup" in effects:
        reason=(reason+" · " if reason else "")+due.strftime("%m-%d %H:%M")+" 跟进"
    if job:
        origin=job["from"]
        reason=("来自 "+conversation_label(s["rooms"][origin],origin)+" · " if origin in s["rooms"] and origin!=k else "")+job["reason"]
        alert=notice(s,k,"bot-"+job["id"],reply,action or job.get("action",""),reason,now,agent["focused"])
    else:
        say(c,reply,action=action,reason=reason)
        if lesson:
            c["messages"][-1].update(lessonStep=True, lessonTopic=topic, lessonSource=bots.lesson_source(ref,docs,agent),
                                     lessonIntent=agent.get("lesson_direction","ask"))
            if agent.get("lessonNextPage"):
                c["messages"][-1]["lessonNextPage"]=agent["lessonNextPage"]
    message=c["messages"][-1]
    message["botReply"]=True
    if wiki:
        message["lessonPoint"]=point
    if agent.get("officeWork"):
        message["officeWork"]=True
    if agent.get("timeline"):
        message["timeline"] = agent["timeline"]
        message["turnId"] = agent.get("clientTurn")
    if agent.get("artifacts"):
        message["artifacts"] = agent["artifacts"]
    if agent.get("research"):
        message.update(research=True, webSources=agent.get("webSources", []))
    if learning and not home and studying:
        related = agent.get("learning_context", {}).get("related_experience", [])
        if related:
            message["learning"] = {"related": [item["label"] for item in related if item.get("label")]}
        claim = effects.get("propose_learning_claim")
        if claim:
            saved = learning.propose_claim(k, claim["text"], claim["ref"], {"refs": agent.get("claim_sources", {})})
            if saved:
                message.setdefault("learning", {})["claims"] = [saved["id"]]
                for entry in reversed(s.get("botInbox", [])):
                    if entry["k"] == k and entry["from"] == k:
                        entry["claim"] = saved["id"]
                        break
    if "show_steps" in effects:
        message["demo"]=effects["show_steps"]
    if presentation:
        message["presentation"] = presentation
    message["tools"]=agent.get("tools",[])
    message["usage"]=agent.get("usage",{})
    if ref and not home:
        sources=agent.get("sources",[]) if "read_study_context:related_materials" in message["tools"] else agent.get("shownSources",[])
        if sources:
            message["references"]=[{field:r[field] for field in ("doc","page","kind")} for r in sources]
            message["resumePage"]=dict(doc=ref["doc"],page=ref["page"])
    return alert


class School:
    def __init__(self,lib,*,ai_only=False,review=False):
        self.ai_only=ai_only
        self.simulated_time=None
        self.review=review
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
            learning = LearningModel(db)
            learning.migrate()
            docs = {row["id"]: row for row in self.lib.list()}
            state = json.loads(db.execute("SELECT body FROM school").fetchone()[0])
            for course, room in state["rooms"].items():
                learning.sync_course(course,room,docs)
            if review and (state.get("learningReview") or {}).get("active"):
                learning_review.restore(state)
                db.execute("UPDATE school SET body=?",(json.dumps(state),))

    def learning_turn_current(self, dependency, now):
        if not dependency:
            return True
        with self.lock, closing(sqlite3.connect(self.path)) as db, db:
            state = json.loads(db.execute("SELECT body FROM school").fetchone()[0])
            docs = {row["id"]: row for row in self.lib.list()}
            return LearningModel(db).dependencies_valid(dependency, state["rooms"], docs, now=now)

    def learning_review_current(self,ticket):
        now=self.simulated_time or datetime.now()
        with self.lock,closing(sqlite3.connect(self.path)) as db,db:
            state=json.loads(db.execute("SELECT body FROM school").fetchone()[0])
            docs={row["id"]:row for row in self.lib.list()}
            scope=learning_review.current_scope(state,docs,LearningModel(db),now,ticket)
            return scope.keys()==ticket["scope"].keys()

    def office_file(self, course, ident):
        from office_workspace import recent_files, stored_path

        with self.lock, closing(sqlite3.connect(self.path)) as db:
            state = json.loads(db.execute("SELECT body FROM school").fetchone()[0])
            room = state["rooms"].get(course)
            if room:
                for entry in recent_files(room):
                    if entry["id"] == ident:
                        path = stored_path(self.path.parent / "office-files", entry)
                        if path.is_file():
                            return path
                        break
        raise ValueError("找不到这份文件，请检查当前会话。")

    def pages(self,key):
        with closing(sqlite3.connect(self.lib.db)) as db:
            return json.loads(db.execute("SELECT pages FROM docs WHERE id=?",(key,)).fetchone()[0])

    def _study_graph(self, graph, room, docs):
        if not graph or graph.get("mode")!="wiki":
            return graph
        path=course_path.units(graph)
        if not path:
            sources=((docs[i],apply_pages(self.pages(i),i,graph)) for i in room["ids"] if i in docs)
            path=course_path.derive(graph,sources)
        return dict(graph,studyPath=path)

    def _opening(self, key, room, rows, docs, graph_for, now, *, finished=False):
        """Resolve the exact teaching anchor once per plan entry, never per UI poll."""
        from lesson_steps import preview

        prep=room.get("preparation")
        if (not prep or prep["phase"]=="running" or ((self.ai_only or prep.get("requireAI")) and prep["phase"]!="ready")
                or finished or room["archive"] or room["quiz"]
                or (room["learning"].get("position") or {}).get("line")):
            self._openings.pop(key,None)
            return
        if room.get("outline",{}).get("mode")=="wiki":
            stamp=("wiki",prep["id"],room["outline"]["revision"],room.get("learningIntentRevision"),
                   tuple((i,docs[i]["version"],docs[i]["paused"]) for i in room["ids"] if i in docs),
                   tuple(room.get("excluded",())),len(room["proof"]),len(room["messages"]))
            cached=self._openings.get(key)
            if cached and cached[0]==stamp:
                return dict(cached[1]) if cached[1] else None
            graph=self._study_graph(graph_for(key,room),room,docs)
            if not graph:
                return
            network=study_route.network(graph,room,docs,now)
            upcoming=network["nextLesson"] if not network["focus"] else None
            if not upcoming:
                self._openings[key]=(stamp,None)
                return
            ref=upcoming["ref"]
            node=next(n for n in graph["nodes"] if n["id"]==upcoming["id"])
            task=next((t for t in docs[ref["doc"]]["tasks"] if t["uid"]==ref["uid"]),None)
            start=dict(doc=ref["doc"],page=ref["page"],i=ref["line"],line=ref["quote"],
                       uid=ref["uid"],topic=node["id"],title=node["label"],goal=node.get("goal",""),
                       question=node.get("goal","") or node["label"],minutes=task["minutes"] if task else 0)
            self._openings[key]=(stamp,start)
            return dict(start)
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
            learning = LearningModel(db)
            rooms=s["rooms"];k=a.get("k","home")
            mentor = rooms["home"]
            if mentor["name"] == "班主任":
                mentor["name"] = "学习计划"
            for message in mentor["messages"]:
                if (not message.get("mine") and message.get("action") == "create"
                        and (message.get("text") == MENTOR_INTRO or message.get("text") in LEGACY_INTROS)):
                    message.update(text=MENTOR_INTRO,welcome=True)

            def discard_preparation(course, room):
                db.execute("DELETE FROM preparation_checkpoints WHERE course=?", (course,))
                preparation.discard(room)

            def clear_course_lab(course):
                path=(self.path.parent/"labs"/course/"studio.sqlite3").resolve()
                check(path.parent.parent==(self.path.parent/"labs").resolve() and
                      path.parent.name==course,"课程实验路径不正确。")
                if path.is_file():
                    db.execute("ATTACH DATABASE ? AS course_lab",(str(path),))
                    for table in ("events","journal","session"):
                        db.execute("DELETE FROM course_lab."+table)

            for index,(key,room_data) in enumerate(rooms.items()):
                if key!="home":
                    ids=syllabus.membership(room_data,docs)
                    if ids!=room_data["ids"]:
                        # A deleted material must not silently rejoin a class if the
                        # same bytes are later imported under a different teacher.
                        discard_preparation(key, room_data)
                        tutor.detach(room_data,set(room_data["ids"])-set(ids))
                        learning.revoke_authorization(key, set(room_data["ids"])-set(ids))
                        room_data.pop("bot",None)
                        rooms["home"].pop("bot",None)
                        s["botInbox"]=[j for j in s.get("botInbox",[]) if key not in (j["from"],j["k"])]
                        room_data["ids"]=ids
                        room_data["excluded"]=[i for i in room_data.get("excluded",[]) if i in ids]
                        if (room_data.get("bookmark") or {}).get("doc") not in ids:room_data["bookmark"]=None
                        learning.sync_course(key,room_data,docs)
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
            if k not in rooms:
                if op=="_prepare":return False
                if op=="_deliver":return {}
                if op=="follow":return None
                if op in ("get","seen","deleteCourse"):op,k="get","home"
            check(k in rooms,"找不到会话")
            c=rooms[k];p=s["proposal"];result=None
            if k != "home":
                learning.sync_course(k,c,docs)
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
                    check(not agent.get("ontology") or learning.dependencies_valid(agent["ontology"], rooms, docs, now=now),
                          "学习依据已更新，本轮回复未保存。你可以按最新进度重试。")
                agent["stuck"]=bool(op in ("chat","lesson") and re.search(tutor.STUCK,agent["question"]))
                c["_agentTeaching"]=True
            legacy_outline = None
            if op in ("draft","chat","other"):
                # Old courses and surviving documents after removal may not have
                # a local index yet. Never trigger a cloud request to rebuild it.
                for key,subject in rooms.items():
                    if (key!="home" and subject["ids"] and not subject["archive"]
                            and "studyOrder" not in subject and (op!="chat" or key==k or k=="home")):
                        if key==k and agent and agent["preview"]:
                            legacy_outline = dict(subject)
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
                if k!="home" and doc in c["ids"]:
                    return apply_pages(pages,doc,graph_for(k,c) or {})
                for owner,room in rooms.items():
                    if doc in room["ids"] and room.get("outline",{}).get("mode")=="wiki":
                        graph=graph_for(owner,room)
                        if graph:apply_pages(pages,doc,graph)
                        break
                return pages

            def study_view(graph):
                return study_route.network(graph,c,docs,now,course_pages,
                                           finished=learning.intent_record(k)[3])

            def lesson_page():
                focused=study_route.focus(graph_for(k,c),c,docs) if k!="home" else None
                return focused["ref"] if focused else current_page(c,docs)

            def model_view(*, outgoing=True, ref=None, question="", graph=None, intent_override=None, focus_node=None):
                graph=graph if graph is not None else graph_for(k,c)
                if ref is None:
                    focused=study_route.focus(graph,c,docs)
                    ref=focused["ref"] if focused else current_page(c,docs)
                    if focused:
                        focus_node=focused["id"]
                return learning.context(k,c,docs,graph,
                                        rooms=rooms,ref=ref,question=question,outgoing=outgoing,now=now,
                                        intent_override=intent_override,focus_node=focus_node)

            def plan_gaps(outgoing=False):
                choices=[(key,room) for key,room in rooms.items() if key!="home" and not room["archive"] and room["ids"]]
                gaps = {key:learning.gaps(key,room,docs,graph_for(key,room),rooms=rooms,now=now,outgoing=outgoing)
                        for key,room in (choices[:18] if outgoing else choices)}
                return {key:learning_flow.mentor_report(gap) for key,gap in gaps.items()} if outgoing else gaps

            def safe_history(entries, anchor=None):
                for entry in entries:
                    if entry.get("research") or (entry.get("officeWork") and agent.get("lesson_direction")):
                        continue
                    if anchor is not None and entry.get("anchor") != anchor:
                        continue
                    if anchor is not None and entry.get("point") and entry["point"]!=agent.get("previous_topic"):
                        continue
                    sources=entry.get("learningSources",[])
                    if all(learning.cross_course and active_source(rooms.get(course),docs,doc,page)
                           and learning.authorization(course,[doc])
                           for course,doc,page in sources):
                        record = {field:entry[field] for field in ("question","reply","topic","trigger") if field in entry}
                        yield record

            def teach_focus(target, direction):
                ref=target["ref"]
                rows=course_pages(ref["doc"])
                pos=c["learning"]["position"] or {}
                same=(pos.get("doc"),pos.get("page"),pos.get("i"))==(ref["doc"],ref["page"],ref["line"])
                if not same:
                    c["learning"]["position"]=dict(**tutor.ref_of(ref),i=ref["line"])
                if direction in ("example","locate","paused"):
                    tutor.set_position(c,ref,ref["line"],rows[ref["page"]-1][ref["line"]],
                                       topic=target["id"],scaffold=pos.get("scaffold",0) if same else 0)
                else:
                    tutor.teach(c,ref,rows,docs,now,"stuck" if direction=="stuck" else "anchor",topic=target["id"])
                if agent:
                    agent.update(lesson_direction=direction,focus_topic=target["id"],lesson_ref=ref,
                                 within_topic=target.get("kind")=="step")

            def navigate(control, ref):
                """Buttons and typed requests replay the same teaching transition at commit."""
                direction=control
                if control=="continue":
                    if tutor.UNDERSTOOD_PREFIX.match(agent["question"].strip()):
                        acknowledge_understanding()
                    if learning.intent_record(k)[3]:
                        direction="paused"
                    elif not c["learning"]["position"]:
                        direction="start"
                agent["lesson_direction"]=direction
                if ref and (direction in bots.NAVIGATION or direction=="stuck"):
                    agent["previous_anchor"]=bots.lesson_anchor(c,ref,docs)
                graph=graph_for(k,c)
                if graph and graph.get("mode")=="wiki" and not c["quiz"]:
                    if "nextPoint" in a:
                        check(direction in ("continue","start"),"学习进度已更新，请重新打开学习地图。")
                    focused=study_route.focus(graph,c,docs)
                    if focused:
                        agent["previous_topic"]=focused["id"]
                    target=focused
                    if direction in ("continue","start") or (direction=="stuck" and not target):
                        target=study_view(self._study_graph(graph,c,docs))["nextLesson"]
                        if "nextPoint" in a:
                            expected=a["nextPoint"]
                            check(isinstance(expected,dict) and target and c.get("outline",{}).get("revision")==expected.get("revision")
                                  and target["id"]==expected.get("topic") and target["ref"]==expected.get("ref"),
                                  "学习进度已更新，请重新打开学习地图。")
                        if not target:
                            say(c,"当前学习主线暂时没有下一点。可以打开地图选一个知识点回顾。")
                            c["messages"][-1]["lessonEnd"]=True
                            return
                        if not focused and direction!="stuck":
                            direction="start"
                    if target:
                        teach_focus(target,direction)
                    return
                if direction in ("continue","start","stuck","ask"):
                    tutor.teach(c,ref,course_pages(ref["doc"]),docs,now,
                                "ask" if direction=="start" else direction)

            def acknowledge_understanding():
                l=c["learning"]
                tutor.event(l,"understood",l["state"]["last_concept"] or "自报理解",now)
                s["botInbox"]=[j for j in s.get("botInbox",[]) if not (
                    j["k"]==k and j["from"]==k and j["reason"]=="未解卡点")]

            def save_intent(mode, text="", revision=None, *, preset="", notify=True):
                learning.set_intent(k,text,mode,revision,preset=preset)
                c["learningIntentRevision"] = c.get("learningIntentRevision",0)+1
                learning_flow.discard_followups(s,k)
                if notify and self.ai_only and learning.proactive and not c["mute"] and c.get("outline",{}).get("mode")=="wiki" and (
                        mode!="finish" or any(task["k"]==k for task in s["plan"])):
                    dependency=model_view().get("dependency_stamp")
                    queue_bot(s,k,"home","学习目标已变化",now,due=clock(now),ontology=dependency)

            def start_preparation(added, options):
                intent=learning.intent(k,c,{})
                goal=dict(preset=intent.selection,detail=intent.detail) if intent.mode!="material" else None
                return prepare_message(c,added,docs,s["version"],dict(options,learningGoal=goal,goalRevision=intent.revision))

            def revise_claim(claim_id, revision, edit="", action="withdraw"):
                saved=learning.correct_claim(k,claim_id,revision,edit,action)
                learning_flow.clear_inference(c,saved)
                learning_flow.discard_followups(s,k)
                s["botInbox"] = [entry for entry in s.get("botInbox",[]) if entry.get("claim") != claim_id]
                if action=="forget":
                    for message in c["messages"]:
                        display=message.get("learning")
                        if not display or claim_id not in display.get("claims",[]):
                            continue
                        display["claims"].remove(claim_id)
                        if not display["claims"]:
                            display.pop("claims")
                        if not display:
                            message.pop("learning")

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
                    proposal=propose(s,docs,now,s["settings"],source=k,wiki=graph_for,ai_only=self.ai_only,
                                     learning_gaps=plan_gaps())
                    proposal["automatic"]=True
                    proposal.pop("previous",None)
                text={"ready":"学习计划已生成","local":"已按课件制定学习计划",
                      "failed":"AI 备课未完成","stopped":"备课已停止"}[phase]
                preparation.status_text(c,text)
                if (phase=="ready" and a.get("invite") and not c["learning"]["position"] and not c["quiz"]
                        and not c["mute"] and s["settings"]["enabled"]):
                    queue_bot(s,k,k,"首课邀请",now,opening=prep["id"])
            if op=="portrait":
                from portrait import build_portrait
                return build_portrait(s,docs,now,graph_for)
            if op=="learningContext":
                check(k!="home" and not c["archive"],"请选择在学课程。")
                view=model_view(outgoing=False)
                authorized=learning.authorization(k,c["ids"])
                return {key:view[key] for key in ("intent","target","related","claims") if key in view} | {
                    "sharing": [dict(doc=doc,title=docs[doc]["name"],enabled=doc in authorized)
                                for doc in c["ids"] if doc in docs]}
            elif op=="setLearningIntent":
                check(k!="home" and not c["archive"],"请选择在学课程。")
                check(type(a.get("revision")) is int,"学习目标已更新，请刷新后再修改。")
                mode=a.get("mode")
                save_intent(mode,a.get("text",""),a.get("revision"),preset=a.get("preset",""))
                say(c,"这次学习已结束。" if mode=="finish" else "学习目标已更新。")
                c["messages"][-1]["goalUpdate"]=True
            elif op=="correctLearningClaim":
                check(k!="home" and not c["archive"],"请选择在学课程。")
                revise_claim(a.get("id"),a.get("revision"),a.get("text",""),a.get("action","withdraw"))
            elif op=="setLearningSharing":
                doc=a.get("doc")
                check(k!="home" and not c["archive"] and isinstance(doc,str) and doc in c["ids"]
                      and type(a.get("enabled")) is bool,"请选择可用的课件。")
                if a["enabled"]:
                    learning.authorize(k,[doc])
                else:
                    learning.revoke_authorization(k,[doc])
            elif op=="reviseNote":
                check(k!="home" and not c["archive"],"请选择在学课程。")
                lesson_memory.correct(c,a,now)
                s["botInbox"]=[j for j in s.get("botInbox",[]) if not (
                    j["k"]==k and (j.get("noteId")==a["id"] or (j["from"]==k and j["reason"]=="未解卡点")))]
            elif op=="_reviewBegin" and self.review:
                result=learning_review.begin(s,docs,learning,now,a.get("focused",False))
            elif op=="_reviewFinish" and self.review:
                outcome=a.get("outcome")
                fresh=learning_review.finish(s,docs,learning,now,a["ticket"],outcome)
                if fresh and outcome:
                    review=learning_review.ledger(s)
                    for course, row in outcome.claims.items():
                        if course in fresh:
                            snap=fresh[course]
                            learning.propose_claim(course,row["text"],row["ref"],{
                                "refs":snap["refs"],"capability":snap["basis"]["capability"],
                            })
                    for course, row in outcome.checks.items():
                        if course in fresh:
                            snap=fresh[course]
                            if not row["minutes"]:
                                review["checks"].pop(course,None)
                            elif snap["public"]["unfinished"]:
                                review["checks"][course]=dict(id=token(),purpose=row["purpose"],
                                    at=(now+timedelta(minutes=row["minutes"])).timestamp(),basis=snap["basis"])
                    suggestion=outcome.suggestion
                    delivered=None
                    if suggestion and (snap:=fresh.get(suggestion["course"])) and snap["public"]["unfinished"]:
                        course=suggestion["course"]
                        basis=snap["basis"]
                        identity="review-"+a["ticket"]["id"]
                        used=a["ticket"]["consume"][course]
                        keys=[]
                        if proof_id:=basis.get("proofId"):
                            keys.append("retest"+proof_id)
                        if exam:=used["exam"]:
                            keys.append("exam"+course+exam)
                        already_sent=any(key in s["sent"] for key in keys) and not used["check"]
                        if not already_sent and identity not in s["sent"] and rooms["home"]["snooze"]<=now.timestamp():
                            draft=None
                            if suggestion["draft"] and not s["proposal"]:
                                draft=propose(s,docs,now,s["settings"],source=course,wiki=graph_for,
                                              ai_only=self.ai_only,learning_gaps=plan_gaps(),announce=False)
                            recommendation=("练一道题" if suggestion["action"]=="practice" else "再讲一步")
                            name=rooms[course]["name"]
                            text=f'{name} · {recommendation}，预计 {suggestion["minutes"]} 分钟。\n{suggestion["reason"]}'
                            before=len(rooms["home"]["messages"])
                            result=notice(s,"home",identity,text,"review" if draft else "",
                                          "学习回顾 · 根据最近的学习证据",now,a.get("focused"))
                            if len(rooms["home"]["messages"])>before:
                                delivered=course
                                s["sent"].update({key:clock(now) for key in keys})
                                rooms["home"]["messages"][-1]["studyReview"]=dict(
                                    id=identity,course=course,basis=basis,action=suggestion["action"],
                                )
                                s["botInbox"]=[row for row in s.get("botInbox",[]) if not (
                                    row["k"]==course and row["reason"] in {"未解卡点","考试日期与剩余任务"})]
                    for course,snap in fresh.items():
                        actions=[]
                        if course in outcome.claims:actions.append("claim")
                        if course in outcome.checks:actions.append("check")
                        if course==delivered:actions.append("delivered")
                        learning_review.record(s,a["ticket"],course,snap,now,actions or ["quiet"])
            elif op in ("reviewTarget","dismissReview") and self.review:
                row=next((msg["studyReview"] for msg in reversed(rooms["home"]["messages"][-100:])
                          if msg.get("studyReview",{}).get("id")==a.get("id")),None)
                check(row and not row.get("dismissed"),"这条学习建议已失效。")
                course=row["course"]
                if op=="reviewTarget":
                    check(learning_review.source_current(learning,course,rooms.get(course),docs,row["basis"],unresolved=True),
                          "学习进展已更新。请从当前课程继续。")
                    basis=row["basis"]
                    target={"course":course,"doc":basis["doc"],"page":basis["page"],"action":row["action"]}
                    concept=basis.get("concept")
                    if concept:
                        refs=rooms[course]["learning"]["refs"].get(concept,[])
                        ref=next((item for item in reversed(refs) if learning_review.active_source(
                            rooms[course],docs,item["doc"],item["page"])),None)
                        if ref and (ref["doc"],ref["page"])==(target["doc"],target["page"]):
                            target["concept"]=concept
                    return target
                row["dismissed"]=True
                if a.get("later") is True and learning_review.source_current(
                        learning,course,rooms.get(course),docs,row["basis"],unresolved=True):
                    learning_review.ledger(s)["checks"][course]=dict(
                        id=token(), at=(now+timedelta(minutes=30)).timestamp(),
                        purpose="学生希望稍后再看学习建议",basis=row["basis"],
                    )
            elif op=="_dispatch":
                result=dispatch(s,docs,now,a.get("focused"),learning)
            elif op=="_deliver" and agent:
                job=next((j for j in s.get("botInbox",[]) if j["id"]==a["id"] and j["k"]==k),None)
                check(job and not c["mute"] and s["settings"]["enabled"] and c["snooze"]<=now.timestamp()
                      and job["version"]==s["version"],"跟进已失效。")
                check(not job.get("ontology") or learning.dependencies_valid(job["ontology"],rooms,docs,now=now),
                      "跟进所依赖的学习情况已变化。")
                source=job["from"]
                agent.update(job=job,focused=a["focused"],handoff=source!="clock",
                             event={"来源":conversation_label(rooms[source],source) if source in rooms else "到期检查",
                                    "原因":job["reason"],"依据":job.get("hint","")})
                if job.get("noteId"):
                    check(lesson_memory.still_needed(c,docs,job),"卡点已有变化。")
                    agent["event"]["任务"]="核对这次困难是否已有进展，未解决时简短邀请学生试一个不同的例子。已解决则 NO_REPLY。"
                if job.get("opening"):
                    rows=s["proposal"]["plan"] if s["proposal"] else live(s,docs,now)
                    opening=self._opening(k,c,rows,docs,graph_for,now,finished=learning.intent_record(k)[3])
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
                                    尚待验证=profile["topics"]-profile["verified"], 到期复测=profile["reviewDue"],
                                    学习依据=learning_flow.outbound(model_view(graph=graph)))
                    if a.get("preview") == "plan":
                        previous=s["proposal"]
                        prepared("ready", generated=a["graph"])
                        proposal = s["proposal"] if s["proposal"] is not previous else None
                        rows = [task for task in (proposal or {}).get("plan",[]) if task["k"]==k]
                        graph = self._study_graph(graph_for(k,c),c,docs)
                        next_point = study_view(graph)["nextLesson"]
                        draft = dict(状态="学习路径已整理",
                                     本主题任务数=len(rows), 预计学习分钟=sum(task["minutes"] for task in rows),
                                     第一项=next_point["label"] if next_point else "",
                                     学习主线=[unit["title"] for unit in course_path.units(graph)],
                                     目标缺口=learning_flow.mentor_report(
                                         learning.gaps(k,c,docs,graph,rooms=rooms,now=now,outgoing=True)))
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
                        if a["phase"]=="ready" and a.get("sourceVersions"):
                            current_versions={doc:docs[doc]["version"]
                                              for doc in c["preparation"]["added"] if doc in docs}
                            check(a["sourceVersions"]==current_versions,"课件在备课期间已修改，请重新备课。")
                        prepared(a["phase"],a.get("reason",""),a.get("graph"))
                        if a.get("unverified"):
                            c["preparation"]["unverified"] = a["unverified"]
                        if a["phase"] == "ready":
                            if a.get("summary") and learning.intent_record(k)[2]==c["preparation"].get("goalRevision",0):
                                c["preparation"]["summary"] = a["summary"]
                            db.execute("DELETE FROM preparation_checkpoints WHERE course=?", (k,))
                    elif "step" in a:
                        c["preparation"].update(step=a["step"],calls=a.get("calls",c["preparation"].get("calls",0)))
            elif op=="stopPreparation":
                check(preparation.current(c,a.get("job")),"备课已完成或课件已经更新。")
                prepared("stopped",preparation.STOPPED)
            elif op=="prepareExisting":
                outline=c.get("outline",{})
                previous=c.get("preparation",{})
                check(k!="home" and c["ids"]==a.get("ids") and previous.get("phase") in (None,"local")
                      and outline.get("revision")==a.get("revision")
                      and outline.get("mode")!="wiki" and not outline.get("checked"),
                      "课程已变化，请刷新后查看。")
                prep=start_preparation(c["ids"][:],a)
                if not prep["cloud"]:
                    prepared("local",a.get("localReason",""))
            elif op=="retryPreparation":
                prev=c.get("preparation",{})
                check(prev.get("phase") in ("failed","stopped") and prev.get("id")==a.get("job")
                      and prev["revision"]==c.get("outline",{}).get("revision"),"请从当前课件重新发起备课。")
                start_preparation(prev["added"],dict(notes=prev["notes"],cloud=True,requireAI=a.get("requireAI")))
            elif op=="enroll":
                ids=list(dict.fromkeys(a["ids"]))
                check(ids and all(i in docs for i in ids),"请先选择材料")
                for r in rooms.values():
                    check(r==c or not set(ids)&set(r["ids"]),"已有材料属于「"+r["name"]+"」，请在原课程继续。")
                new_course=k=="home"
                if new_course:
                    name=a["name"].strip()[:40]
                    check(name and all(name!=r["name"] for key,r in rooms.items() if key!="home"),"请用不同的课程名，或在原课程追加。")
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
                    if quick and "learningGoal" in a:
                        goal=a["learningGoal"]
                        check(isinstance(goal,dict) and set(goal)=={"preset","detail"} and
                              isinstance(goal["preset"],str) and isinstance(goal["detail"],str),"请检查学习目标。")
                        if goal["preset"]!="auto" or goal["detail"].strip():
                            save_intent("course" if new_course else "session",goal["detail"],
                                        preset=goal["preset"],notify=False)
                    discard_preparation(k, c)
                    if not quick:
                        todo=tasks(c,docs)
                        title=todo[0]["title"] if todo else "已有材料"
                        say(c,f'收到 {len(added)} 份材料。当前课程共 {sum(docs[i]["count"] for i in c["ids"] if i in docs)} 页。我们从「{title}」开始？',action="read")
                        say(rooms["home"],c["name"]+"的材料有更新。核对考试节点后，可以一起排课。",action="draft")
                    try:
                        syllabus.rebuild(db,k,c,docs,self.pages,append=True)
                    except (ValueError,KeyError,IndexError,TypeError,RecursionError):
                        db.execute("DELETE FROM course_maps WHERE course=?",(k,))
                        c.pop("outline",None)
                        c.pop("studyOrder",None)
                        say(c,"材料已保存。自动整理中断，可以在「课程本体」重试。")
                    if quick:
                        s["proposal"]=None
                        prep=start_preparation(added,a)
                        if prep["cloud"] and a.get("shareLearningEvidence") is True:
                            learning.authorize(k,added)
                        if not prep["cloud"]:
                            prepared("local",a.get("localReason",""))
            elif op in ("courseMap","resetMap"):
                check(k!="home","请选择一门课程。")
                if op=="resetMap":
                    check(a.get("revision")==c.get("outline",{}).get("revision"),"课程本体已更新，请重新打开。")
                    graph=syllabus.rebuild(db,k,c,docs,self.pages)
                    discard_preparation(k, c)
                    s["proposal"]=None
                else:graph=syllabus.read(db,k,c,docs,self.pages)
                graph=self._study_graph(graph,c,docs)
                network=study_view(graph)
                result=dict(graph=graph,network=network,revision=c["outline"]["revision"],archive=c["archive"],
                            files=[dict(id=i,name=docs[i]["name"],pages=docs[i]["count"],
                                ocr=docs[i].get("ocrPages",[]),missing=docs[i].get("unreadablePages",[]),
                                warnings=docs[i].get("parseWarnings",[]),paused=docs[i]["paused"],
                                excluded=i in c.get("excluded",[])) for i in c["outline"]["docs"]])
            elif op=="teachPoint":
                check(k!="home" and not c["archive"] and not c["quiz"],"请先完成或暂放当前题，再讲解其他知识点。")
                check(c.get("outline") and c["outline"]["revision"]==a.get("revision"),"课件已更新，请重新打开课程本体。")
                doc,page,line=a["doc"],a["page"],a["line"]
                check(doc in c["ids"] and doc in docs and not docs[doc]["paused"] and doc not in c.get("excluded",())
                      and type(page)==int and type(line)==int,"课件不可用，请检查材料或恢复计划。")
                index=syllabus.read(db,k,c,docs,self.pages)
                node=next((n for n in index["nodes"] if n["id"]==a.get("topic",n["id"]) and any(
                    (r["doc"],r["page"],r["line"])==(doc,page,line) for r in n["refs"])),None)
                check(node and doc not in index.get("pendingDocs",()),"请从学习地图选择已整理的原文。")
                match=next((t for t in docs[doc]["tasks"] if t["page"]==page and not t["done"]),None)
                ref=dict(doc=doc,page=page,uid=match["uid"] if match else "")
                if index.get("mode")=="wiki":
                    teach_focus(dict(id=node["id"],ref=dict(ref,line=line)),"point")
                else:
                    c["learning"]["position"]=dict(**ref,i=line)
                    if agent:agent.update(lesson_direction="point",focus_topic=node["id"])
                    tutor.teach(c,ref,course_pages(doc),docs,now,"anchor")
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
                say(c,"学习目标已更新。可以按新目标继续。",action="draft")
            elif op in ("archive","mute"):
                check(k!="home" or op!="archive","Mentor 会话不可归档")
                c[op]=not c[op]
                if op=="archive":
                    if c["archive"]:discard_preparation(k, c)
                    s.get("clarifications",{}).pop(k,None)
                    if s.get("dialogue",{}).get("room")==k:s.pop("dialogue",None)
            elif op=="seen":
                c["unread"]=0
            elif op=="deleteCourse":
                check(k!="home","Mentor 主会话不可删除。")
                clear_course_lab(k)
                discard_preparation(k,c)
                db.execute("DELETE FROM course_maps WHERE course=?",(k,))
                learning.clear(k)
                if self.review:
                    learning_review.remove_course(s,k)
                self._openings.pop(k,None)
                del rooms[k]
                s["plan"]=[t for t in s["plan"] if t["k"]!=k]
                for entry in s["history"]:
                    entry["plan"]=[t for t in entry["plan"] if t["k"]!=k]
                s["proposal"]=None
                s["botInbox"]=[j for j in s.get("botInbox",[]) if k not in (j["from"],j["k"])]
                s.get("clarifications",{}).pop(k,None)
                if s.get("dialogue",{}).get("room")==k:s.pop("dialogue",None)
                log=s.get("coordination")
                if log:log["receipts"]=[r for r in log["receipts"] if r["k"]!=k]
                k="home"
                c=rooms[k]
                c.pop("bot",None)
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
                    clear_course_lab(k)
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
                if k!="home":
                    learning.clear(k)
                    c.pop("learningIntentRevision",None)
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
                propose(s,docs,now,settings(s["settings"],opts),today,wiki=graph_for,ai_only=self.ai_only,
                        learning_gaps=plan_gaps())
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
                    say(rooms["home"],"学习安排已更新。Mentor 会按你确认的时间提醒。")
                    receipts=faculty.acknowledge(rooms,old_plan,s["plan"],p["id"],s["version"],
                                                  clock(now),s["settings"]["enabled"],say)
                    s["coordination"]=dict(version=s["version"],root=p["id"],receipts=receipts)
                elif op=="reject":say(rooms["home"],"已保留原有学习安排。")
                else:propose(s,docs,now,p["opts"],p["today"],not p["reverse"],p.get("slots",()),p.get("source","home"),p,
                             wiki=graph_for,ai_only=self.ai_only,learning_gaps=plan_gaps())
            elif op=="chat":
                q=a["text"].strip()[:800];check(q,"请先输入消息")
                previous=c["messages"][-1] if c["messages"] else {}
                if agent and agent["preview"] and not a.get("attachments") and "readingPage" not in a:
                    agent["research"] = public_lookup(q, previous.get("research"))
                lookup = agent and agent.get("research")
                change=None
                if "draftVersion" in a:
                    check(a["draftVersion"]==c.get("draftVersion",0),"草稿在另一个窗口更新过，请重新核对。")
                if "readingPage" in a:
                    source=a["readingPage"]
                    doc,page=source["doc"],int(source["page"])
                    check(k!="home" and not c["archive"] and doc in c["ids"] and doc in docs
                          and not docs[doc]["paused"] and 0<page<=docs[doc]["count"],"该课件页已不可用于提问。")
                    check(not c["quiz"],"请先答完或暂放手上的题，再问这页。")
                    if agent:
                        agent["cited_page"] = (doc, page)
                    match=next((t for t in tasks(c,docs) if t["doc"]==doc and t["page"]==page),None)
                    c["bookmark"]=dict(doc=doc,page=page,uid=match["uid"] if match else "")
                    if agent:
                        agent["lesson_ref"]=c["bookmark"]
                    say(c,f"《{docs[doc]['name']}》第 {page} 页\n{q}",True)
                else:
                    say(c,q,True)
                if agent and agent.get("attachments"):
                    c["messages"][-1]["attachments"] = agent["attachments"]
                if not lookup and k!="home" and not c["archive"] and not c["quiz"]:
                    change=learning_flow.explicit_intent(q)
                    correction=learning_flow.clarification(q)
                    if change or correction:
                        before=model_view(question=q,outgoing=False)
                        preview=bool(agent and agent["preview"])
                        if change:
                            if preview:
                                agent["intent_override"]=change
                            else:
                                save_intent(*change)
                        if correction:
                            active_claims=[claim for claim in before.get("claims",[])
                                           if claim["state"]=="active" and claim.get("focused")]
                            if preview:
                                learning_flow.clear_inference(c)
                            elif len(active_claims)==1:
                                item=active_claims[0]
                                revise_claim(item["id"],item["revision"])
                            if agent:
                                agent["clarification"]=True
                if c.get("draft","").strip()==q:
                    c.update(draft="",draftVersion=c.get("draftVersion",0)+1)
                if not agent:
                    k=conversation(s,docs,now,k,q,course_pages,graph_for)
                elif lookup:
                    # Search must not submit an answer, move a lesson or change a pending plan.
                    if agent["preview"]:
                        context=bots.research_context(k,q,now,c.get("bot",{}).get("history",[]))
                        db.rollback()
                        return context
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
                    # Bare "continue" follows a file task. Explicit "continue learning" returns to the lesson.
                    if (control=="continue" and not c["quiz"] and "readingPage" not in a
                            and (previous.get("officeWork") or previous.get("artifacts"))
                            and re.fullmatch(r"(?:请)?(?:继续|接着)[。！!？?]*", q)):
                        agent["officeWork"]=True
                    if k!="home" and intent["kind"]!="plan" and not agent.get("officeWork"):
                        ref=lesson_page()
                        if control!="continue" and re.search("我懂了|我会了|明白了|已经理解",q) and not re.search(tutor.STUCK,q):
                            acknowledge_understanding()
                        elif agent.get("cited_page"):
                            # An attached page takes precedence over a bare navigation command.
                            # Don't let the automatic lesson cursor skip to the next passage.
                            agent["lesson_direction"]="ask"
                        elif (ref or c.get("outline",{}).get("mode")=="wiki") and not a.get("attachments") and (control=="locate" or
                                (not c["quiz"] and control in ("example","continue"))):
                            navigate(control,ref)
                        elif c["quiz"]:
                            agent["graded"]=True
                            tutor.handle(c,docs,course_pages,ref,"chat",{"text":q},now)
                        elif ref and (control=="hint" or agent["stuck"] or not c["learning"]["position"]) and not change:
                            if agent["stuck"] or control=="hint" or c.get("outline",{}).get("mode")!="wiki":
                                navigate("stuck" if agent["stuck"] else "ask",ref)
                        if (not control and not change and not c["quiz"] and not agent["stuck"]
                                and not agent.get("clarification") and not a.get("attachments") and "readingPage" not in a):
                            graph=graph_for(k,c)
                            if graph and graph.get("mode")=="wiki" and (ident:=course_path.named_topic(graph,q)):
                                focused=study_route.focus(graph,c,docs)
                                target=focused["ref"] if focused and focused["id"]==ident else study_route.topic_ref(graph,c,docs,ident)
                                if target:
                                    agent.update(requested_topic=ident,lesson_ref=target)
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
                first=self._opening(k,c,rows,docs,graph_for,now,finished=learning.intent_record(k)[3])
                check(first and first["uid"]==a.get("uid") and
                      ("topic" not in a or a["topic"]==first.get("topic")) and
                      ("job" not in a or a["job"]==c["preparation"]["id"]),
                      "已开始学习或课表有变动，请从当前进度继续。")
                if first.get("review"):
                    tutor.handle(c,docs,course_pages,current_page(c,docs),"reviewPoint",
                                 dict(concept=first["concept"]),now)
                elif first.get("topic"):
                    ref=dict(doc=first["doc"],page=first["page"],uid=first["uid"],line=first["i"])
                    teach_focus(dict(id=first["topic"],ref=ref),"start")
                else:
                    ref=dict(doc=first["doc"],page=first.get("fromPage",first["page"]),uid=first["uid"])
                    c["learning"]["position"]=dict(**ref,i=first.get("fromIndex",0))
                    if agent:agent["lesson_direction"]="start"
                    tutor.teach(c,ref,course_pages(ref["doc"]),docs,now,"ask")
            elif op=="labResult":
                tutor.lab_result(c,a["ref"],a["row"],now)
            elif agent and op=="quiz":
                check(k!="home","请选择一门课。")
                ref=lesson_page()
                check(ref,"请先选择一页课件。")
                lines,index=tutor.focus(c,ref,course_pages(ref["doc"]))
                if agent["preview"] and (c["quiz"] or not lines):
                    # A supported local exercise owns its answer key and grading lifecycle.
                    db.rollback()
                    return None
            elif agent and op=="reflect":
                pass
            elif agent and op=="lesson" and c["quiz"]:
                agent["graded"]=True
                tutor.handle(c,docs,course_pages,current_page(c,docs),"lesson",a,now)
            elif agent and op=="lesson":
                check(k!="home","请选择一门课程。")
                ref=lesson_page()
                check(ref or c.get("outline",{}).get("mode")=="wiki","请先选择一页课件。")
                if agent["question"]:
                    say(c,agent["question"],True)
                control=tutor.question_intent(agent["question"] or "继续")
                direction=control if control in ("locate","example") else "continue"
                navigate("stuck" if agent["stuck"] else direction,ref)
            elif op in tutor.OPS:
                check(k!="home","请选择一门课程。")
                if op=="answer" and "inputRevision" in a:
                    item=c["learning"]["bank"].get(a.get("id"),{})
                    check(item.get("inputRev",0)==a["inputRevision"],"另一窗口已更新答案，请核对后再提交。")
                tutor.handle(c,docs,course_pages,lesson_page() if op=="quiz" else current_page(c,docs),op,a,now)
            else:check(op=="get","未知操作")
            if agent:
                c.pop("_agentTeaching")
                recent=[m for m in c["messages"][message_start:] if not m["mine"]]
                boundary=any(m.get("lessonEnd") for m in recent)
                if agent["preview"] and (boundary or (c["quiz"] and op=="startPrepared")):
                    db.rollback()
                    return bots.LESSON_END if boundary else None
                check(boundary==bool(agent.get("boundary")),"讲解位置有变化，请从当前进度重试。")
                exercise_ref=(c["learning"]["bank"].get(active) or {}).get("ref") if active else None
                ref=agent.get("invitation") or agent.get("lesson_ref") or exercise_ref or lesson_page()
                if agent["preview"]:
                    navigating=agent.get("lesson_direction") in bots.NAVIGATION
                    if recent:agent["feedback"]="\n".join(m["text"] for m in recent)[-1000:]
                    graph=graph_for(k,c)
                    focus_node=agent.get("focus_topic") or agent.get("requested_topic")
                    if not focus_node and not agent.get("cited_page") and not agent.get("job") and not active and not c["quiz"]:
                        focused=study_route.focus(graph,c,docs)
                        if focused:
                            focus_node=agent["current_topic"]=focused["id"]
                    if k!="home":
                        view=model_view(ref=ref,question=agent["question"],graph=graph,
                                        intent_override=agent.get("intent_override"),focus_node=focus_node)
                        agent["ontology"]=view.get("dependency_stamp")
                        if legacy_outline is not None:
                            # The preview rebuild is rolled back with the operation.
                            # Guard the readable pre-existing snapshot before allowing a commit.
                            agent["ontology"]=learning.context(
                                k,legacy_outline,docs,graph_for(k,legacy_outline),rooms=rooms,ref=ref,
                                question=agent["question"],now=now,
                                intent_override=agent.get("intent_override"),focus_node=focus_node).get("dependency_stamp")
                        agent["learning_context"]=learning_flow.outbound(view)
                        sources={name:source for name,source in view.get("refs", {}).items()
                                 if source.get("course", k)==k and source["kind"]=="observation"}
                        agent["related_sources"]=[(source["course"],source["doc"],source["page"])
                                                  for source in view.get("refs",{}).values()
                                                  if source.get("course",k)!=k]
                        if (op=="chat" and not agent.get("clarification") and not change and not agent.get("graded")
                                and not navigating):
                            doc=ref["doc"] if ref else None
                            sources["u1"]=learning_flow.statement_ref(k,doc,ref["page"] if ref else None,
                                                                       docs[doc]["version"] if doc else None,q,now)
                        agent["claim_sources"]=sources
                        agent["claim_refs"]=list(sources) if not agent.get("event") and not agent.get("clarification") else []
                        if agent.get("clarification"):
                            agent["learning_context"]["active_claims"]=[]
                    else:
                        agent["goal_gaps"]=plan_gaps(outgoing=True)
                        agent["mentor_gaps"]=bots.digest(agent["goal_gaps"])
                    agent["history"]=list(safe_history((c.get("bot") or {}).get("history",[])[-6:],
                                                       agent.get("previous_anchor")))
                    if focus_node:
                        graph=self._study_graph(graph,c,docs)
                    context=bots.build(s,k,docs,now,course_pages,graph,ref,conversation_label(c,k),agent)
                    if "学习依据" not in context["lesson"]:
                        agent.pop("learning_context",None)
                    if op == "chat" and not navigating:
                        from itertools import islice
                        from office_workspace import recent_files

                        context["officeHistory"] = list(islice(recent_files(c), 12))
                        if (not c["quiz"] and not a.get("attachments") and "readingPage" not in a
                                and not change and not agent.get("graded") and not agent.get("clarification")
                                and not agent.get("officeWork") and not agent.get("lesson_direction")
                                and intent["kind"] == "none" and may_search(q)):
                            context["searchSkill"] = bots.research_context(k,q,now,[])
                    db.rollback()
                    return context
                if not boundary and agent["reply"] and agent.get("exercise") and c["quiz"] and recent:
                    # A hint is delivered once. The original grading outcome remains in the evidence ledger.
                    for msg in recent:
                        if msg.get("reason","").startswith(("核对步骤","L")):
                            c["messages"].remove(msg)
                            c["unread"]=max(0,c["unread"]-1)
                if k=="home" and agent.get("mentor_gaps"):
                    check(agent["mentor_gaps"]==bots.digest(plan_gaps(outgoing=True)),
                          "各科学习目标已更新，请按当前进度重新提议。")
                if not boundary:
                    result=respond(s,k,c,docs,now,agent,ref,course_pages,graph_for,learning,plan_gaps)
            if k!="home":
                learning.sync_course(k,c,docs)
            if self.review and k!="home" and k in rooms:
                observable = {
                    "setLearningIntent":"goal", "course":"goal", "setLearningSharing":"privacy",
                    "correctLearningClaim":"correction", "reviseNote":"correction", "clear":"privacy",
                }
                kind=observable.get(op)
                if op=="_prepare" and a.get("phase")=="ready" and result:
                    kind="material"
                if op in ("answer","reveal","labResult") or (op=="chat" and agent and agent.get("graded")):
                    kind="evidence"
                if (op=="chat" and agent and not any(agent.get(key) for key in ("research","officeWork","graded"))):
                    kind="correction" if agent.get("clarification") else "conversation"
                if kind:
                    learning_review.observe(s,k,now,kind)
            if active and op in ("answer","chat","reveal") and not (agent and agent.get("research")):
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
            if op in ("_dispatch","_deliver","tick","follow","courseMap","resetMap","_prepare","answerScratch",
                      "_reviewBegin","_reviewFinish"):return result
            s["plan"]=live(s,docs,now)
            rows=s["proposal"]["plan"] if s["proposal"] else s["plan"]
            for key,r in rooms.items():
                r["displayName"]=display_name(r,key)
                r["next"]=current_page(r,docs)
                if key==k and key!="home":
                    material=docs.get((r["next"] or {}).get("doc")) or next(
                        (docs[doc] for doc in r["ids"] if doc in docs),{})
                    intent=learning.intent(key,r,material)
                    r["goalBrief"]={name:getattr(intent,name) for name in
                                    ("text","strategy","finish_condition","preset","finished","revision")}
                if (prep := r.get("preparation")):
                    r["opening"]=self._opening(key,r,rows,docs,graph_for,now,finished=learning.intent_record(key)[3])
                    if prep.get("unverified") or preparation.legacy_coverage(prep):
                        legacy = preparation.legacy_coverage(prep)
                        graph = (graph_for(key, r) or {}) if legacy else {}
                        affected = preparation.coverage(prep, docs, graph.get("warnings", ()))
                        r["preparation"] = dict(prep, coverage=affected)
                        r["preparation"].pop("unverified", None)
                        if legacy:
                            r["preparation"]["reason"] = "" if affected else "有部分内容未纳入课程本体。原课件仍可打开。"
                    if prep["phase"] == "ready" and prep.get("summary"):
                        summary = preparation.learning_summary(
                            prep["summary"], has_coverage=bool(r["preparation"].get("coverage")))
                        if summary != prep["summary"]:
                            r["preparation"] = dict(r["preparation"], summary=summary)
                if r["quiz"]:
                    item=r["learning"]["bank"][r["quiz"]["id"]]
                    r["answerInput"]=dict(text=item.get("inputText",""),revision=item.get("inputRev",0))
                r.pop("bot",None)
                r["messages"]=r["messages"][-100:]
                if key=="home" and self.review:
                    r["messages"]=[m for m in r["messages"] if not (review:=m.get("studyReview"))
                        or (not review.get("dismissed") and learning_review.source_current(
                            learning,review["course"],rooms.get(review["course"]),docs,review["basis"],unresolved=True))]
                r.pop("studyOrder",None)
                tutor.project(r,docs,now)
            s["docs"]={i:dict(name=d["name"],count=d["count"],done=sum(t["done"] for t in d["tasks"]),total=len(d["tasks"]),paused=d["paused"],version=d["version"],goal=d.get("goal",""),
                         **(dict(parser=d["parser"],warnings=d["parseWarnings"],ocr=len(d["ocrPages"]),
                                 missing=len(d["unreadablePages"])) if "parseWarnings" in d else {}))
                       for i,d in docs.items()}
            s["selected"]=k;s["today"]=clock(now)[:10]
            s["goalPresets"]=PRESETS
            s.pop("botInbox",None)
            s.pop("botBudget",None)
            s.pop("learningReview",None)
            return s
