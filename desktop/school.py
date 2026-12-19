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

def initial():
    s=dict(rooms={"home":room("班主任",[])},plan=[],proposal=None,history=[],version=0,
           settings=dict(start="19:00",minutes=60,exceptions="",quiet="22:00",wake="08:00",limit=3,
                         enabled=True,alerts=True,hotkey="M"),silent="",sent={},bells=[],revision=0)
    say(s["rooms"]["home"],"我是你的班主任。先把一门课的 PPT 交给我，我会请学科老师接手。告诉我考试日期和每天的空档，我们一起定下第一张课表。",action="create")
    return s

def fingerprint(s,docs):
    data=[s["version"],[(k,c["exam"],c["due"],c["archive"],c["scope"],c.get("excluded",[]),[(m.get("evidence"),m.get("due")) for m in c.get("learning",{}).get("state",{}).get("concepts",{}).values() if m.get("evidence")],[(i,docs[i]["version"]) for i in c["ids"] if i in docs]) for k,c in s["rooms"].items()]]
    return hashlib.sha256(json.dumps(data).encode()).hexdigest()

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

def schedule(s,docs,opts,now,today=None,reverse=False,slots=()):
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
    groups=[(k,c) for k,c in s["rooms"].items() if k!="home" and not c["archive"]]
    groups.sort(key=lambda x:deadline(x[1]),reverse=reverse)
    plan=[]; gaps={}
    for k,c in groups:
        review=tutor.plan_items(c,docs,now)
        weak={(r["doc"],r["page"]) for r in review}
        todo=[t for t in tasks(c,docs) if t["doc"] not in c.get("excluded",[])]
        todo.sort(key=lambda t:(t["doc"],t["page"]) not in weak)
        todo=review+todo
        for t in todo:
            for block in days:
                begin,end=block
                if clock(begin)>=deadline(c):break
                stop=begin+timedelta(minutes=t["minutes"])
                if stop<=end and clock(stop)<=deadline(c):
                    plan.append(dict(k=k,review=t.get("review",False),concept=t.get("concept",""),uid=t["uid"],doc=t["doc"],page=t["page"],title=t["title"],start=clock(begin),end=clock(stop),minutes=t["minutes"]))
                    block[0]=stop
                    break
            if not plan or plan[-1]["uid"]!=t["uid"]:
                gaps[k]=gaps.get(k,0)+t["minutes"]
    return sorted(plan,key=lambda t:t["start"]),gaps

def valid_proposal(p,s,docs,now):
    return (p and p['basis']==fingerprint(s,docs) and p["at"][:10]==clock(now)[:10]
            and (not p["plan"] or p["plan"][0]["start"]>=clock(now)))

def propose(s,docs,now,opts,today=None,reverse=False,slots=(),source="home",alternative=None):
    remembered=s.get("approvedSlots",{})
    if (not slots and today is None and remembered.get("day")==clock(now)[:10] and
            not any(row.split()[0]==clock(now)[:10] for row in opts["exceptions"].splitlines() if row.strip())):
        slots=remembered["slots"]
    plan,gaps=schedule(s,docs,opts,now,today,reverse,slots)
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
           plan=plan,gaps=gaps,reverse=reverse,source=source,slots=list(slots),explanation="\n".join(reasons))
    if s["proposal"]:
        # At most two pending versions. Never include a draft in confirmed history.
        p["previous"]={key:value for key,value in s["proposal"].items() if key!="previous"}
    s["proposal"]=p
    say(s["rooms"]["home"],("今天按 "+str(today)+" 分钟试排。" if today is not None else "")+
        ("上份草案仍可恢复。" if "previous" in p else "")+
        ("有 "+str(sum(gaps.values()))+" 分钟未排入，请检查截止时间和空档。" if gaps else "请核对课表，确认后才会生效。"),action="review")
    return p

def conversation(s,docs,now,k,text,load):
    c=s["rooms"][k]
    previous=s.get("dialogue",{})
    same_course=(previous.get("room")==k or
                 (previous.get("room")=="home" and (s["proposal"] or {}).get("source")==k))
    prior=previous.get("intent") if (same_course and
        previous.get("day")==now.date().isoformat() and 0<=now.timestamp()-previous["at"]<=900) else None
    intent=parse_message(text,now,prior)
    kind=intent["kind"]
    s.pop("dialogue",None)
    if kind in ("plan","clarify"):
        s["dialogue"]=dict(room="home" if kind=="plan" else k,at=now.timestamp(),day=now.date().isoformat(),intent=intent)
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
                slots=intent.get("slots") or (),source=source)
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
    return [t for t in s["plan"] if t["uid"] in pending]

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

class School:
    def __init__(self,lib):
        self.simulated_time=None
        self.lib=lib
        self.lock=threading.RLock()
        self.path=lib.db.parent/"teaching-v2.sqlite3"
        legacy=lib.db.parent/"teachers.sqlite3"
        if legacy.exists() and not self.path.exists():
            with closing(sqlite3.connect(legacy)) as src,closing(sqlite3.connect(self.path)) as dst:
                src.backup(dst)
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("CREATE TABLE IF NOT EXISTS school(id INTEGER PRIMARY KEY, body TEXT)")
            db.execute("INSERT OR IGNORE INTO school VALUES(1,?)",(json.dumps(initial()),))

    def pages(self,key):
        with closing(sqlite3.connect(self.lib.db)) as db:
            return json.loads(db.execute("SELECT pages FROM docs WHERE id=?",(key,)).fetchone()[0])

    def call(self,op="get",a=None,now=None):
        a=a or {}; now=now or self.simulated_time or datetime.now()
        with self.lock,closing(sqlite3.connect(self.path)) as db,db:
            db.execute("BEGIN IMMEDIATE")
            raw=db.execute("SELECT body FROM school").fetchone()[0]
            s=json.loads(raw); docs={p["id"]:p for p in self.lib.list()}
            rooms=s["rooms"];k=a.get("k","home")
            for index,(key,room_data) in enumerate(rooms.items()):
                tutor.initialize(room_data,key)
                room_data.setdefault("avatar",0 if key=="home" else 1+(index-1)%4)
            check(k in rooms,"找不到老师")
            c=rooms[k];p=s["proposal"];result=None
            if p and not valid_proposal(p,s,docs,now):
                s["proposal"]=None
                say(rooms["home"],"原提案的时间或学习进度已变化，已作废。请重新生成。",action="draft")
            p=s["proposal"]
            if op=="tick":
                result=tick(s,docs,now,a.get("focused"))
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
                c["ids"].extend(added)
                if added:
                    first=current_page(c,docs)
                    title=tasks(c,docs)[0]["title"] if first else "已有材料"
                    say(c,f'我是你的{c["name"]}老师，收到 {len(added)} 份材料。共 {sum(docs[i]["count"] for i in c["ids"] if i in docs)} 页。我们从「{title}」继续？',action="read")
                    say(rooms["home"],c["name"]+"的材料有更新。核对考试节点后，可以一起排课。",action="draft")
            elif op=="identity":
                set_identity(c,a,c["avatar"])
            elif op=="course":
                check(k!="home","请选择学科")
                exam=a["exam"];due=a["due"]
                if exam:datetime.fromisoformat(exam)
                if due:datetime.strptime(due,"%Y-%m-%d")
                check(not due or not exam or due<=exam[:10],"第一轮不能晚于考试")
                c.update(exam=exam,due=due,scope=a["scope"][:180],excluded=[i for i in a.get("excluded",[]) if i in c["ids"]])
                say(c,"已记录目标，现有课表未移动。",action="draft")
            elif op in ("archive","mute"):
                check(k!="home" or op!="archive","班主任不可归档")
                c[op]=not c[op]
            elif op=="seen":
                c["unread"]=0
            elif op=="scratch":
                expected=a.get("revision")
                check(expected==c.get("draftVersion",0),"另一窗口已更新草稿。已保留本窗口内容，请核对后发送。")
                c.update(draft=str(a["text"])[:800],draftVersion=expected+1)
            elif op=="clear":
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
                s.pop("dialogue",None)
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
                s.pop("dialogue",None)
                opts={i:a[i] for i in ("minutes","start","exceptions") if i in a}
                today=a.get("today")
                check(today is None or 0<=today<=1440,"请输入有效分钟数")
                propose(s,docs,now,settings(s["settings"],opts),today)
                k="home"
            elif op=="restoreProposal":
                check(p and a["id"]==p["id"] and valid_proposal(p.get("previous"),s,docs,now),"上份草案已失效。")
                s["proposal"]=p["previous"]
                s.pop("dialogue",None)
                say(rooms["home"],"已恢复上份草案，已确认的课表没有变化。",action="review")
                k="home"
            elif op in ("approve","reject","other"):
                s.pop("dialogue",None)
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
                    old_slots={t["uid"]:t["start"] for t in live(s,docs,now)}
                    s["history"].append(dict(plan=s["plan"],at=clock(now),version=s["version"]))
                    s["plan"]=p["plan"];s["version"]+=1
                    for field in ("start","minutes","exceptions"):s["settings"][field]=p["opts"][field]
                    for r in rooms.values():r.update(started="")
                    say(rooms["home"],"新课表已经生效。各科将按你确认的时间跟进。")
                    # One in-app reply per affected subject. No extra system notifications.
                    replied=set()
                    for t in s["plan"]:
                        subject=rooms[t["k"]]
                        old=old_slots.get(t["uid"])
                        if not old or old==t["start"] or t["k"] in replied:continue
                        if subject["mute"] or subject["archive"] or not s["settings"]["enabled"]:continue
                        replied.add(t["k"])
                        when=t["start"][5:].replace("T"," ")
                        say(subject,f"收到新课表了。「{t['title']}」改到 {when}。",action="agenda",reason="班主任已同步你确认的调整")
                elif op=="reject":say(rooms["home"],"保留原课表，不做调整。")
                else:propose(s,docs,now,p["opts"],p["today"],not p["reverse"],p.get("slots",()),p.get("source","home"),p)
            elif op=="chat":
                q=a["text"].strip()[:800];check(q,"请先输入消息")
                if "draftVersion" in a:
                    check(a["draftVersion"]==c.get("draftVersion",0),"草稿在另一个窗口更新过，请重新核对。")
                say(c,q,True)
                if c.get("draft","").strip()==q:
                    c.update(draft="",draftVersion=c.get("draftVersion",0)+1)
                k=conversation(s,docs,now,k,q,self.pages)
            elif op=="answerAI":
                say(c,a["reply"][:4500],reason="DeepSeek · 依据已确认的课件摘录")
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
            elif op=="labResult":
                tutor.lab_result(c,a["ref"],a["row"],now)
            elif op in tutor.OPS:
                check(k!="home","请选择一位学科老师。")
                tutor.handle(c,docs,self.pages,current_page(c,docs),op,a,now)
            else:check(op=="get","未知操作")
            if s["proposal"] and s["proposal"]["basis"]!=fingerprint(s,docs):
                s["proposal"]=None
                say(rooms["home"],"材料或节点已变，旧提案失效。",action="draft")
            if self.simulated_time is not None:
                for key,room_data in rooms.items():
                    for message in room_data["messages"]:
                        if not message.get("simulated"):
                            message.update(at=clock(now),simulated=True)
            if json.dumps(s)!=raw:
                s["revision"]+=1
                db.execute("UPDATE school SET body=?",(json.dumps(s),))
            if op in ("tick","follow"):return result
            s["plan"]=live(s,docs,now)
            for r in rooms.values():
                r["next"]=current_page(r,docs)
                r["messages"]=r["messages"][-100:]
                tutor.project(r,docs,now)
            s["docs"]={i:dict(name=d["name"],count=d["count"],done=sum(t["done"] for t in d["tasks"]),total=len(d["tasks"]),paused=d["paused"],version=d["version"]) for i,d in docs.items()}
            s["selected"]=k;s["today"]=clock(now)[:10]
            return s
