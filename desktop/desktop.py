"""Mentor-dots Windows shell. The regular and compact views share one local school."""
import ctypes
import secrets
import app,teaching,hashlib
import sys
import json
import os
import threading
import time
import traceback
from pathlib import Path
import webview
from app import Studio,HOME,ROOT,page
from school import School
from follow import Watch,choices
import win32gui
import win32con

def spawn(fn,*args):
    threading.Thread(target=fn,args=args,daemon=True).start()

class Desktop(Studio):
    def __init__(self,home=HOME,enable=True):
        super().__init__(home,enable)
        from step_advice import Coaching
        self._coach=Coaching()
        self._school=School(self._library)
        from course_builder import CourseBuilder
        self._builder=CourseBuilder(self._school,self.model_status,self._sender,self._vision_route)
        from syllabus import Review
        self._review=Review(self._school,lambda:self._model)
        self._watch=Watch()
        self._home=home
        self._lab=None
        self._lab_lock=threading.RLock()
        self._last="home"
        self._sample=None
        self._sample_started=0
        self._quitting=False
        self._shortcut="注册中"
        self._tray=None
        self._notified="home"
        self._delivery={}
        self._grants={}
        self._grants_lock=threading.Lock()
        from preparation import Teacher
        self._teacher=Teacher(self._school,self.model_status,self._sender,lambda:self._quitting)
        restored=self._school.call()
        self._teacher.recover(restored)
        self._cfg=restored["settings"]
        self._focused=False
        self._bar=None

    def action(self,op="load",arg="",qid="",revision=None):
        with self._lab_lock:
            if not self._lab:return super().action(op,arg,qid,revision)
            k,ref,lab=self._lab
            row=lab.action(op,arg,qid)
            if op in ("choose","show") and row["done"]:
                self._school.call("labResult",dict(k=k,ref=ref,row=row))
            return dict(row,localOnly=True)

    def workspace_page(self):
        return page().replace('<body class="hideTeam">','<body class="hideTeam embedded">',1).replace(
            "</body>", "<script>window.pywebview=parent.pywebview</script></body>",1)

    def _open(self,mode,k=None,target=None):
        window=self._windows[mode]
        window.events.loaded.wait(12)
        window.show()
        window.restore()
        if target=="modelSettings":
            window.evaluate_js("void modelSettings()")
        else:window.evaluate_js("void selectRoom("+json.dumps(k or self._last)+")")

    def _view(self):
        session=self._watch.session
        if not session:return None
        return dict(k=session["k"],title=session["row"][2],doc=session["doc"],status=self._watch.status,paused=self._watch.paused)

    def _explain_lesson(self, page_state, route):
        import tutor_agent
        from school import apply_pages

        turn=page_state.pop("lessonTurn")
        k=page_state["selected"]
        room=page_state["rooms"][k]
        details=dict(k=k,turn=turn,modelRevision=route["revision"],providerLabel=route["providerLabel"])
        try:
            with self._lock:
                if self._version!=route["revision"] or not self._connection:
                    raise ValueError("模型设置已变化。")
                connection=self._connection
            doc=self._library.get(turn["doc"])
            if not doc or doc["version"]!=turn["version"]:
                return self._school.call("get",{"k":k})
            graph={}
            if room.get("outline",{}).get("mode")=="wiki":
                graph=self._school.call("courseMap",{"k":k})["graph"]
            pages=apply_pages(self._school.pages(doc["id"]),doc["id"],graph)
            details["reply"]=tutor_agent.teach(connection,tutor_agent.context(room,doc,pages,turn))
            with self._lock:
                if self._version!=route["revision"]:
                    raise ValueError("模型设置已变化。")
        except ValueError as exc:
            details.pop("reply",None)
            details["error"]=str(exc)
        except (IndexError,TypeError,KeyError):
            details["error"]="课件内容已变化，请重新打开原页。"
        return self._school.call("finishPiLesson",details)

    def desk(self,op,a):
        try:
            k=a.get("k","home")
            if op in ("answerScratch","saveSplitWidths"):return self._school.call(op,a)
            if op in ("_prepare","finishPiLesson"):
                raise ValueError("内部操作")
            if op in ("startPrepared","teachPoint","lesson","chat","lessonModel"):
                lesson_route=self.model_status()
                if op=="lessonModel":
                    if a.get("enabled") and (self._sample or not lesson_route["model"]
                                              or a.get("revision")!=lesson_route["revision"]):
                        raise ValueError("模型设置已变化，请重新开启 AI 讲解。")
                    a=dict(a,modelRevision=lesson_route["revision"] if a.get("enabled") else "")
                else:
                    a=dict(a,modelRevision=lesson_route["revision"] if lesson_route["model"] and not self._sample else "")
            quick=(op=="enroll" and a.get("quick") is True) or op in ("retryPreparation","prepareExisting")
            if quick:
                route=self.model_status()
                online=(not self._sample and bool(route["model"]) and
                        route["revision"]==a.get("modelRevision"))
                if op=="retryPreparation" and not online:
                    raise ValueError("模型设置已变化，请检查当前服务。")
                request=a.get("cloud") is True or op=="retryPreparation"
                a=dict(a,cloud=request and online,localReason=(
                    "模型配置已变更，本次仅在本机处理。" if request and not online else ""))
            if op=="openModels":
                spawn(self._open,"main",None,"modelSettings")
                return {}
            if op=="modelOptions":
                return self._model_options()
            if op in ("modelChange","probeModel"):
                if self._sample:
                    raise ValueError("示例窗口仅供离线体验。")
                if op=="modelChange":
                    return self._model_options(a.get("changes"),a.get("revision"))
                status=self.model_status()
                if not status["model"]:
                    raise ValueError("请先保存并启用服务。")
                self._sender(a.get("revision"))(dict(model=status["model"],stream=False,
                    max_tokens=16,thinking={"type":"disabled"},
                    messages=[dict(role="user",content="请只回复 OK")]))
                return dict(ok=True)
            if op in self._builder.operations:
                if self._sample:
                    raise ValueError("示例课仅供离线体验。")
                return self._builder.call(op,k,a)
            if op=="portrait":
                return self._school.call("portrait")
            if op in ("mapPreview","mapReview","stepPreview","stepCoach","preview","ai"):
                route=self.model_status()
                model=route["model"]
                version=route["revision"]
                send=self._sender(version)
            if op in ("clear","archive","resetMap") or op=="enroll" and k!="home":
                self._review.revoke(k)
                self._builder.revoke(k)
            if op in ("courseMap","resetMap"):
                return self._school.call(op,a)
            if op=="mapStop":
                return self._review.stop(k,a.get("consent"))
            if op in ("mapPreview","mapReview"):
                if self._sample:raise ValueError("示例窗口仅供离线体验。")
                if op=="mapPreview":
                    result=self._review.preview(k,model,a.get("limit",1),version)
                    return dict(result,providerLabel=route["providerLabel"])
                return self._review.run(k,a.get("consent"),a.get("index"),model,send,version)
            if op=="sample":
                if self._sample or time.monotonic()-self._sample_started<5:
                    raise ValueError("示例课正在运行或启动中。")
                import sample_course
                sample_course.launch_sample()
                self._sample_started=time.monotonic()
                op="get"
            if op=="nextDay":
                if not self._sample:raise ValueError("只有示例课可模拟时间。")
                from datetime import timedelta
                self._school.simulated_time+=timedelta(days=1)
                a={"k":"home"}
                op="get"
            if self._sample and op in ("startup","followStart","windows"):
                raise ValueError("请在自己的课程窗口使用这项功能。")
            if op=="windows":
                # Each dialog owns a short-lived snapshot. Another window cannot
                # reorder this dialog's choices or reuse an earlier selection.
                state=self._school.call()
                docs={i for i in state["rooms"][k]["ids"] if i in state["docs"]}
                options=tuple(choices())
                token=secrets.token_urlsafe(18)
                with self._grants_lock:
                    now=time.monotonic()
                    self._grants={key:v for key,v in self._grants.items() if v[0]>now}
                    if len(self._grants)>=12:self._grants.pop(next(iter(self._grants)))
                    self._grants[token]=(now+120,k,docs,options)
                return dict(items=[x[2] for x in options],grant=token)
            if op=="followStart":
                doc,index=a["doc"],a.get("index")
                with self._grants_lock:
                    grant=self._grants.pop(a.get("grant"),None)
                state=self._school.call()
                if (not grant or grant[0]<=time.monotonic() or k!=grant[1] or doc not in grant[2]
                        or type(index)!=int or not 0<=index<len(grant[3])
                        or doc not in state["docs"] or doc not in state["rooms"][k]["ids"]
                        or state["rooms"][k]["archive"]):
                    raise ValueError("窗口选择已过期或材料已变化，请重新查找并授权。")
                self._watch.start(grant[3][index],k,doc,self._school.pages(doc))
                self._update_bar()
                op="get"
            if op in ("stop","hold"):
                if op=="stop":
                    with self._grants_lock:self._grants.clear()
                    self._watch.stop()
                else:self._watch.paused=not self._watch.paused
                self._update_bar()
                op="get"
            if op=="visit":
                material=self._library.get(a.get("doc"))
                reading_task=next((t for t in (material or {}).get("tasks",[])
                                   if t["page"]==a.get("page") and not t["done"]
                                   and ("uid" not in a or t["uid"]==a["uid"])),None)
            if op=="open":
                if a["mode"] in ("main","mini"):spawn(self._open,a["mode"],k)
                elif a["mode"]!="study":raise ValueError("找不到此页面。")
                op="get"
            if op=="pageChat":
                state=self._school.call()
                owner=next((i for i,r in state["rooms"].items() if a["doc"] in r["ids"] and not r["archive"]),None)
                if not owner:return {"assigned":False}
                self._school.call("select",dict(k=owner,doc=a["doc"],page=a["page"]))
                self._school.call("chat",dict(k=owner,text=a["question"]))
                if hasattr(self,"_windows"):spawn(self._open,"main",owner)
                return {"assigned":True}
            if op=="lab":
                r=self._school.call("get",a)["rooms"][k]
                ref=r["next"]
                if not ref or k=="home":raise ValueError("请先选定相关课程和页面。")
                lines=self._school.pages(ref["doc"])[ref["page"]-1]
                if teaching.bank.detect(" ".join(lines))!="branch":raise ValueError("请选择黄金分割或单峰函数所在页。")
                with self._lab_lock:
                    self._lab=(k,ref,Studio(self._home/"labs"/k,False))
                op="get"
            if op in ("stepPreview","stepCoach"):
                def current():return self._school.call("get",dict(k=k))["rooms"][k]
                if op=="stepPreview":
                    return dict(self._coach.preview(k,current(),model,version), **route)
                return self._coach.suggest(k,current,model,a.get("consent"),send,version)
            if op in ("ai","preview"):
                s=self._school.call("get",a)
                room=s["rooms"][k]
                ref=room["next"]
                if not ref or ref["doc"]!=a["doc"] or ref["page"]!=a["page"]:raise ValueError("当前页已变化，请重新确认")
                doc=self._library.get(ref["doc"])
                from school import apply_pages
                wiki={}
                if room.get("outline",{}).get("mode")=="wiki":
                    wiki=self._school.call("courseMap",dict(k=k))["graph"]
                lines=apply_pages(self._school.pages(ref["doc"]),ref["doc"],wiki)[ref["page"]-1]
                if not lines:raise ValueError("当前页缺少可核对的正文。")
                ctx=teaching.model_context(room,doc,ref,lines,a["question"])
                def on_page(r):
                    return r["doc"]==ref["doc"] and r["page"]==ref["page"]
                if wiki:
                    ctx["本页学习目标"]=[dict(知识点=n["label"],目标=n["goal"]) for n in wiki["nodes"]
                                      if any(on_page(r) for r in n["refs"])][:8]
                    if any(on_page(r) for r in wiki.get("corrections",[])):
                        ctx["正文说明"]="含用户确认的转写，符号仍需对照原件。"

                body=json.dumps(ctx,ensure_ascii=False)
                stamp=hashlib.sha256((k+body+model+version).encode()).hexdigest()
                if op=="preview":return dict(consent=stamp,context=ctx,**route)
                if a.get("consent")!=stamp:raise ValueError("学习上下文已更新，请重新预览后确认。")
                if not model:raise ValueError("请先在模型设置中启用服务。")
                a["providerLabel"]=route["providerLabel"]
                a["reply"]=send(dict(model=model,stream=False,temperature=.25,max_tokens=1400,
                    thinking={"type":"disabled"},messages=[dict(role="system",content=teaching.PROMPT),
                    dict(role="user",content=body)]))
                op="answerAI"
            elif op in ("answerAI","follow","tick","labResult"):raise ValueError("内部操作")
            if op=="seen":self._last=k
            if op in ("clear","archive") and self._watch.session and self._watch.session["k"]==k:
                self._watch.stop()
                self._update_bar()
            if op=="startup":
                import winreg
                with winreg.CreateKey(winreg.HKEY_CURRENT_USER,r"Software\Microsoft\Windows\CurrentVersion\Run") as registry:
                    if a["value"]:
                        winreg.SetValueEx(registry,"MentorTeachers",0,winreg.REG_SZ,'"'+sys.executable+'" --tray')
                    else:
                        try:winreg.DeleteValue(registry,"MentorTeachers")
                        except FileNotFoundError:pass
                op="get"
            if op=="quit":
                spawn(self._exit)
                return {}
            if op in ("clear","archive"):
                with self._lab_lock:
                    state=self._school.call(op,a)
                    if self._lab and self._lab[0]==k:
                        self._lab=None
                with self._grants_lock:self._grants.clear()
            else:state=self._school.call(op,a)
            if "lessonTurn" in state:
                state=self._explain_lesson(state,lesson_route)
            if quick and a["cloud"]:
                owner=state["selected"]
                spawn(self._teacher.run,owner,state["rooms"][owner],route)
            if op!="get":self._last=state["selected"]
            self._cfg=state["settings"]
            state["sample"]=self._sample
            if getattr(sys,"frozen",False) and not self._sample:
                import winreg
                try:
                    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r"Software\Microsoft\Windows\CurrentVersion\Run") as reg:
                        state["startup"]=winreg.QueryValueEx(reg,"MentorTeachers")[0]=='"'+sys.executable+'" --tray'
                except OSError:state["startup"]=False
            if op=="visit" and reading_task and not material["paused"]:
                state["readingTask"]={"uid":reading_task["uid"],"page":reading_task["page"]}
            status=self.model_status()
            state.update(watch=self._view(),shortcut=self._shortcut,background=bool(self._tray),
                         model=status["model"],providerLabel=status["providerLabel"],modelRevision=status["revision"])
            return state
        except ValueError as exc:return {"error":str(exc) if type(exc)==ValueError else "请检查输入格式。"}
        except Exception:
            traceback.print_exc()
            return {"error":"操作未完成，请检查材料、窗口或时间设置。"}

    def library(self,op,args):
        if self._sample and (op=="coach" or op=="import" and args.get("cloud")):
            return {"error":"示例窗口仅供离线体验。"}
        result=super().library(op,args)
        if op=="delete" and "error" not in result:
            self._builder.forget(args.get("id"))
            self._school.call()
        return result

    def _exit(self):
        self._quitting=True
        self._watch.stop()
        if self._tray:self._tray.Dispose()
        for w in reversed(list(self._windows.values())):
            try:w.destroy()
            except Exception:pass

    def _closing(self,window):
        if self._quitting:return True
        if window==self._windows["main"] and (self._sample or not self._tray):
            spawn(self._exit)
            return False
        window.native.Hide()
        return False

    def _hotkeys(self):
        import ctypes.wintypes as wt
        user=ctypes.windll.user32
        self._key_thread=ctypes.windll.kernel32.GetCurrentThreadId()
        msg=wt.MSG()
        key=None
        while not self._quitting:
            if key!=self._cfg["hotkey"]:
                if key:user.UnregisterHotKey(None,17)
                key=self._cfg["hotkey"]
                if user.RegisterHotKey(None,17,0x4003,ord(key)):self._shortcut="Ctrl + Alt + "+key
                elif user.RegisterHotKey(None,17,0x4007,ord(key)):self._shortcut="Ctrl + Alt + Shift + "+key
                else:self._shortcut="快捷键冲突，请更换"
            while user.PeekMessageW(ctypes.byref(msg),None,0,0,1):
                if msg.message==0x312:spawn(self._open,"mini")
            time.sleep(.1)
        user.UnregisterHotKey(None,17)

    def _update_bar(self):
        if self._bar is None:return
        from System import Action
        def redraw():
            view=self._view()
            if not view:
                self._bar.Hide()
                return
            self._status.Text="Mentor-dots  ·  "+("已暂停" if view["paused"] else view["status"])+"  ·  "+view["title"]
            self._toggle.Text="恢复" if view["paused"] else "暂停"
            if not self._bar.Visible:self._bar.Show()
        self._windows["main"].native.BeginInvoke(Action(redraw))

    def _setup(self):
        from System.Windows import Forms as F
        from System.Drawing import Icon,Size,Point,Color
        from Microsoft.Win32 import SystemEvents,SessionSwitchReason
        def lock(sender,event):
            if event.Reason==SessionSwitchReason.SessionLock:self._watch.stop();self._update_bar()
        SystemEvents.SessionSwitch+=lock
        tray=F.NotifyIcon()
        tray.Icon=Icon(str(ROOT/"Mentor-dots.ico"))
        for window in self._windows.values():
            if window.native:
                window.native.Icon=tray.Icon
        tray.Text="Mentor-dots · 我的老师与课程"
        menu=F.ContextMenuStrip()
        def add(label,fn):
            item=menu.Items.Add(label)
            item.Click+=lambda *_:spawn(fn)
        add("打开 Mentor-dots",lambda:self._open("main"))
        add("老师私聊",lambda:self._open("mini"))
        add("暂停 / 恢复跟课",lambda:self.desk("hold",{}))
        add("停止跟课",lambda:self.desk("stop",{}))
        add("切换今日免打扰",lambda:self.desk("quiet",{}))
        add("完全退出",self._exit)
        tray.ContextMenuStrip=menu
        tray.DoubleClick+=lambda *_:spawn(self._open,"main")
        tray.BalloonTipShown+=lambda *_:self._delivery.update(shown=True)
        tray.BalloonTipClicked+=self._on_balloon
        tray.Visible=True
        self._tray=tray
        bar=F.Form()
        bar.FormBorderStyle=getattr(F.FormBorderStyle,"None")
        bar.StartPosition=F.FormStartPosition.Manual
        bar.Size=Size(430,38);bar.Location=Point(20,24)
        bar.TopMost=True;bar.ShowInTaskbar=False
        bar.BackColor=Color.FromArgb(25,26,28)
        status=F.Label();status.ForeColor=Color.White;status.Location=Point(10,10);status.Size=Size(285,23);status.AutoEllipsis=True
        status.Click+=lambda *_:spawn(self._open,"mini",self._watch.session["k"] if self._watch.session else "home")
        bar.Controls.Add(status)
        for i,(txt,op) in enumerate([("暂停","hold"),("停止","stop")]):
            b=F.Button();b.Text=txt;b.Size=Size(60,30);b.Location=Point(300+i*64,4);b.BackColor=Color.White
            b.Click+=lambda sender,event,act=op:self.desk(act,{})
            if not i:self._toggle=b
            bar.Controls.Add(b)
        self._status=status;self._bar=bar

    def _on_balloon(self,sender,event,simulated=False):
        if not simulated:self._delivery["clicked"]=True
        spawn(self._open,"mini",self._notified)

    def _alert(self,notice):
        if notice and self._tray:
            from System.Windows.Forms import ToolTipIcon
            self._notified,name,txt=notice
            self._delivery=dict(requested=True,shown=False,clicked=False)
            self._tray.ShowBalloonTip(6000,"Mentor-dots · "+name,txt,ToolTipIcon.Info)

    def _watch_loop(self):
        while not self._quitting:
            if self._watch.session:
                try:
                    session=self._watch.session
                    hit=self._watch.step()
                    if hit and session is self._watch.session and not self._watch.paused:
                        self._alert(self._school.call("follow",dict(**hit,focused=self._focused)))
                except Exception:
                    self._watch.status="读取失败 · 已暂停"
                    self._watch.paused=True
                    traceback.print_exc()
                self._update_bar()
            time.sleep(2)

    def run(self,ready=None):
        from System import Action
        win=self._windows["main"]
        win.events.loaded.wait(15)
        win.native.Invoke(Action(self._setup))
        if not self._sample:spawn(self._hotkeys)
        else:self._shortcut="示例窗口，请用右上角按钮打开小窗"
        spawn(self._watch_loop)
        if ready:spawn(ready,self)
        while not self._quitting:
            try:
                self._focused=any(w.native.ContainsFocus for w in self._windows.values() if w.native)
                self._alert(self._school.call("tick",{"focused":self._focused}))
                if self._tray:
                    state=self._school.call()
                    count=sum(c["unread"] for c in state["rooms"].values())
                    self._tray.Text=("示例 · " if self._sample else "")+f"Mentor-dots · {count} 条未读"+(" · 今日免打扰" if state["silent"]==state["today"] else "")
                    if self._watch.session:
                        s=self._watch.session
                        if s["doc"] not in state["docs"] or state["rooms"][s["k"]]["archive"]:
                            self._watch.stop();self._update_bar()
            except Exception:traceback.print_exc()
            time.sleep(6)

    def launch(self,ready=None):
        template=app.ui_template("campus.html")
        self._windows={}
        for key,title,w,h in [("main","Mentor-dots · 我的老师与课程",1280,840),("mini","Mentor-dots · 老师私聊",480,670)]:
            window=webview.create_window(title+(" · 示例" if self._sample else ""),html=template.replace("VIEW_MODE",key),
                js_api=self,width=w,height=h,min_size=(380,480) if key=="mini" else (800,610),
                hidden=key!="main" or bool(ready) or "--tray" in sys.argv,text_select=True,background_color="#FFFFFF")
            self._windows[key]=window
            window.events.closing+=self._closing
        webview.start(lambda:self.run(ready),gui="edgechromium")

def verify(api):
    import asyncio,tempfile
    from follow import recognize,locate,grab
    from System import Action
    from System.Windows import Forms
    from System.Drawing import Size,Point,Font,Color
    result=[bool(getattr(sys,"frozen",False))]
    win=api._windows["main"]
    try:
        def sample():
            form=Forms.Form()
            form.Size=Size(830,270)
            form.StartPosition=Forms.FormStartPosition.Manual
            form.Location=Point(-5000,0)
            label=Forms.Label()
            label.Font=Font("Microsoft YaHei",24)
            label.Text="黄金分割法与区间缩小的条件"
            label.AutoSize=True;label.Location=Point(25,50)
            form.Controls.Add(label)
            form.Show()
            form.Refresh()
            try:result.append(grab(form.Handle.ToInt64()))
            finally:form.Close()
        win.native.Invoke(Action(sample))
        txt=asyncio.run(recognize(result.pop()))
        result.append(locate(txt,[["黄金分割法与区间缩小的条件"]])==1)
        result.append(win.evaluate_js("!!document.querySelector('.hero') && !!document.querySelector('#roster .face')"))
        result.append(api._windows["mini"].evaluate_js("!!document.querySelector('#top .face')"))
        result.append(win.evaluate_js("!!document.querySelector('#learningPane iframe[title]')"))
        result.append(bool(api._tray))
        result.append(api._shortcut)
        if "冲突" in api._shortcut:
            # Verification runs in an isolated school. Never rebind the real profile.
            api.desk("settings",dict(api._cfg,hotkey="J"))
            time.sleep(.5)
            result.append(api._shortcut)
    except Exception:result.append(traceback.format_exc())
    finally:
        (Path(tempfile.gettempdir())/"Mentor-dots-check.json").write_text(json.dumps(result),encoding="utf8")
        api._exit()

if __name__=="__main__" and len(sys.argv)>1 and sys.argv[1] in ("--check-import","--check-demo","--check-record","--check-courses"):
    from walkthrough import exercise
    exercise(Desktop,sys.argv[1].split("-")[-1])
elif __name__=="__main__" and "--check-builder" in sys.argv:
    from smoke_builder import main
    main()
elif __name__=="__main__" and "--check-workspace" in sys.argv:
    from smoke_workspace import check_workspace
    check_workspace(Desktop)
elif __name__=="__main__" and "--check-device" in sys.argv:
    from verify_device import check_devices
    check_devices(Desktop)
elif __name__=="__main__" and "--verify" in sys.argv:
    import tempfile
    with tempfile.TemporaryDirectory() as temp:Desktop(Path(temp),False).launch(verify)
elif __name__=="__main__" and "--sample" in sys.argv:
    import tempfile, sample_course
    with tempfile.TemporaryDirectory() as temp:
        demo=Desktop(Path(temp),False)
        sample_course.begin(demo)
        demo.launch()
elif __name__=="__main__":
    import win32event,win32api
    # Keep the legacy lock while all versions share the same student database.
    handle=win32event.CreateMutex(None,False,"Local\\MentorTutorDesktopV2")
    if win32api.GetLastError()==183:
        h=win32gui.FindWindow(None,"Mentor-dots · 我的老师与课程")
        if h:
            win32gui.ShowWindow(h,win32con.SW_RESTORE)
            win32gui.SetForegroundWindow(h)
        elif any(win32gui.FindWindow(None,title) for title in ("Mentor · 学习导师","Mentor · 我的老师与课程")):
            ctypes.windll.user32.MessageBoxW(None,"旧版 Mentor 正在使用同一份学习档案。请先从旧版托盘菜单选择「完全退出」，再打开 Mentor-dots。","Mentor-dots",0x40)
    else:Desktop().launch()
