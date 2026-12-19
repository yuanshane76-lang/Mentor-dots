"""Self-check the installed desktop UI using isolated generated lessons only."""
import io
import json
import time
import tempfile
import base64
import traceback
from pathlib import Path
from sample_course import deck, ECON, OR, begin


def tiny_pdf():
    """Generate a one-page PDF from text without extra runtime dependencies."""
    stream=b"BT /F1 18 Tf 45 670 Td (Sample variance and the mean) Tj ET"
    bodies=[b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 800] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
            b"<< /Length %d >>\nstream\n"%len(stream)+stream+b"\nendstream"]
    raw=io.BytesIO(b'')
    raw.write(b"%PDF-1.4\n")
    offsets=[]
    for i,body in enumerate(bodies,1):
        offsets.append(raw.tell())
        raw.write(b"%d 0 obj\n"%i+body+b"\nendobj\n")
    xref=raw.tell()
    raw.write(b"xref\n0 6\n0000000000 65535 f \n")
    for n in offsets:raw.write(b"%010d 00000 n \n"%n)
    raw.write(b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n"%xref)
    return raw.getvalue()


class Tour:
    def __init__(self, api, out, slow):
        from System import Action
        self.Action=Action
        self.api=api
        self.win=api._windows["main"]
        self.directory=out
        self.steps=[]
        self.slow=slow
        self.start=time.monotonic()
        self.frames=[]
        if slow:(out/"capture").mkdir()
        self.previous=None

    def capture(self,duration=.2):
        if not self.slow:return
        until=time.monotonic()+duration
        while True:
            at=time.monotonic()
            data=self.frame(self.win)
            if data!=self.previous:
                self.previous=data
                self.frame_name=f"{len(self.frames):05}.png"
                (self.directory/"capture"/self.frame_name).write_bytes(data)
            self.frames.append([round(time.monotonic()-self.start,3),self.frame_name])
            if time.monotonic()>=until:return
            time.sleep(max(0,min(.11-(time.monotonic()-at),until-time.monotonic())))


    def show(self, win):
        win.events.loaded.wait(16)
        win.native.Invoke(self.Action(lambda:setattr(win.native,"Opacity",.01)))
        win.show()

    def js(self,expr):
        return self.win.evaluate_js(expr)

    def wait(self,expr):
        for _ in range(120):
            if self.js(expr):return
            time.sleep(.1)
        raise AssertionError((expr,self.js("document.body.innerText.slice(-420)")))

    def frame(self,w):
        from System.IO import MemoryStream
        from Microsoft.Web.WebView2.Core import CoreWebView2CapturePreviewImageFormat as Image
        data=MemoryStream()
        tasks=[]
        w.native.Invoke(self.Action(lambda:tasks.append(w.native.webview.CoreWebView2.CapturePreviewAsync(Image.Png,data))))
        if not tasks[0].Wait(12000):raise TimeoutError("Window capture")
        return bytes(data.ToArray())

    def shot(self,label):
        if self.slow:self.capture(.4)
        else:time.sleep(.35)
        w=self.win
        (self.directory/(label+".png")).write_bytes(self.frame(w))
        self.steps.append([label,round(time.monotonic()-self.start,2)])
        if self.slow:self.capture(2.15)

    def run(self,expr):
        self.js("void "+expr)
        self.capture(.22)
        self.wait("!busy&&!pending&&document.getElementById('toast').textContent===''")

    def send(self,text):
        for n in range(1 if self.slow else len(text),len(text)+1):
            self.js("$('msg').focus();$('msg').value="+json.dumps(text[:n])+";$('msg').dispatchEvent(new Event('input'))")
            self.capture(.035)
        self.capture(.65)
        self.run("send()")

    def import_files(self):
        self.show(self.win)
        self.wait("!!window.pywebview&&!!S&&!!document.querySelector('.welcome')")
        self.shot("00-welcome")
        entries=[]
        for name,content in [("运筹学.pptx",deck(OR)),("sample.pdf",tiny_pdf())]:
            entries.append("new File([Uint8Array.from(atob('"+base64.b64encode(content).decode()+"'),x=>x.charCodeAt(0))],"+json.dumps(name)+")")
        self.js("enroll(false,["+",".join(entries)+"]);$('subject').value='实机导入';void upload(false)")
        self.wait("!busy&&!pending&&!$('modal').open&&c.ids.length===2&&c.preparation?.phase==='local'")
        assert self.js("!c.exam && !!S.proposal && !S.plan.length")
        self.js("showPanel('docs')")
        self.wait("$('drawer').textContent.includes('sample.pdf')")
        self.shot("01-files")
        self.js("dismiss()")
        key=self.js("k")
        pages=self.api._school.pages(self.js('c.ids[1]'))
        assert "Sample variance" in str(pages)
        self.run("run('visit',{doc:c.ids[1],page:1})")
        self.win=self.api._windows["study"]
        self.show(self.win)
        self.wait("!!document.querySelector('#coachQ')")
        self.wait("!!document.querySelector('#work img')||document.body.innerText.includes('Sample variance')")
        self.shot("02-reading")
        self.win=self.api._windows["main"]
        self.send("继续")
        self.shot("03-lesson")
        assert self.js("c.position.page===1&&c.position.i===0")
        self.send("看不懂")
        assert self.js("c.position.i===0")
        self.send("我想练一下")
        assert self.js("!!c.quiz")
        self.send("直接给我完整答案")
        assert self.js("!c.quiz && c.skills.every(x=>x.level<3)")
        self.shot("04-revealed")
        self.run("run('draft',{today:45})")
        self.run("selectRoom('"+key+"')")
        self.send("这道题我今天做了30分钟，还是不懂")
        assert self.js("k!=='home'&&S.proposal.today===45")
        self.shot("05-help")

    def courses(self):
        self.show(self.win)
        self.wait("!!window.pywebview&&!!S&&!!document.querySelector('.welcome')")
        self.js("window.qaFiles=[]")
        def push(name,data):
            self.js("qaFiles.push(new File([Uint8Array.from(atob('"+base64.b64encode(data).decode()+"'),x=>x.charCodeAt(0))],"+json.dumps(name)+"))")
        for n in (10,3,9,14,8,7,1,12,11,6,2,15,4,5,13):
            title=["第1章 条件概率","Conditional Probability","条件概率（Conditional Probability）"][n%3]
            slides=[(title,"先修知识：样本空间"),("Sample space","样本取值的全集。"),
                    ("风险分析 "+str(n),"给定观测条件，核对统计口径。")]
            raw=deck(slides)
            push(f"第{n}讲.pptx",raw)
        push("第16讲.pdf",tiny_pdf())
        push("重复副本.pptx",raw)
        push("坏文件.pdf",b"broken")
        self.js("enroll(false,qaFiles);$('subject').value='金融统计';void upload(false)")
        self.wait("!busy&&!pending&&!$('modal').open&&c.ids.length===16&&c.preparation?.phase==='local'")
        assert self.js("c.preparation.notes.length===2 && c.preparation.notes.some(n=>n.includes('坏文件.pdf'))"
                       " && c.preparation.notes.some(n=>n.includes('重复副本.pptx'))")
        assert self.js("c.ids.map(i=>S.docs[i].name).slice(0,15).every((name,n)=>name==='第'+(n+1)+'讲.pptx')")
        self.shot("30-summary")
        self.js("course();$('combine').checked=true;document.querySelector('#form .p').click()")
        self.wait("!pending&&!!c.combine")
        self.js("void courseMap()")
        self.wait("!!$('topicSearch')&&!!$('topicDetail').textContent")
        self.js("$('topicSearch').value='Conditional PROBABILITY';filterTopics()")
        assert self.js("syllabusView.selected.shared===15&&syllabusView.graph.edges.length>0")
        self.shot("31-knowledge")
        self.js("$('topicSearch').value='风险分析 15';filterTopics()")
        self.wait("!!document.querySelector('#topicDetail .mapSource .pill')")
        self.js("document.querySelector('#topicDetail .mapSource button:last-child').click()")
        self.wait("!pending&&c.position?.page===3&&c.position.doc===c.ids[14]")
        self.shot("32-point")
        subject=self.js("k")
        self.js("enroll(false,[new File([Uint8Array.from(atob('"+base64.b64encode(deck(OR)).decode()+"'),x=>x.charCodeAt(0))],'运筹学.pptx')]);void upload(false)")
        self.wait("!busy&&!pending&&!$('modal').open&&c.name==='运筹学'&&c.preparation?.phase==='local'")
        self.run("selectRoom("+json.dumps(subject)+")")
        self.send("今天能学半小时还是一小时还不确定")
        self.wait("S.dialogue?.intent.kind==='clarify'")
        self.run("selectRoom(Object.keys(S.rooms).find(id=>S.rooms[id].name==='运筹学'))")
        self.send("请解释黄金分割法")
        self.run("selectRoom("+json.dumps(subject)+")")
        self.send("四十分钟")
        self.wait("k==='home'&&S.proposal?.today===40&&S.proposal.team.reports.length===2")
        assert self.js("S.proposal.plan[0].page===2&&S.proposal.team.reports[0].combined>=14")
        self.js("review()")
        self.shot("33-collaboration")
        self.run("run('approve',{id:S.proposal.id})")
        self.wait("S.coordination?.receipts.length===2")
        self.js("showPanel('plan');document.querySelector('#drawer .exchange').open=true")
        self.shot("34-receipts")

    def demo(self):
        self.show(self.win)
        self.wait("!!window.pywebview && !!S && c.quiz?.topic==='conditional'&&!pending")
        self.shot("10-first")
        self.js("$('blank').focus();$('blank').value='1/2';$('blank').dispatchEvent(new Event('input'))")
        self.capture(.8)
        self.js("submitBlank()")
        self.wait("!pending&&c.quiz?.stage===1")
        self.shot("11-error")
        self.send("我用的是 17 / 32")
        assert self.js("c.quiz.clarifying")
        self.shot("12-reconcile")
        self.send("分母选错了")
        self.shot("13-scaffold")
        for answer in ("17","3","3/17"):
            self.send(answer)
        assert self.js("!c.quiz&&c.skills[0].level===2")
        self.shot("14-assisted")
        self.js("showPanel('records')")
        self.shot("15-record")
        self.js("dismiss()")
        self.run("run('nextDay')")
        self.wait("!!document.querySelector('.resumeBox')")
        self.shot("16-next-day")
        self.run("run('draft',{today:45})")
        self.run("selectRoom(S.sample)")
        self.send("这道题我今天做了30分钟，还是不懂")
        assert self.js("k===S.sample&&S.proposal.today===45")
        self.shot("16b-help")
        self.send("今晚只有半小时，帮我重新排一下")
        self.wait("k==='home'&&S.proposal.today===30&&S.proposal.previous?.today===45")
        assert self.js("S.plan.length===0&&S.proposal.plan[0].review")
        self.shot("17-plan")
        self.js("review()")
        self.shot("18-compare")
        self.js("document.querySelector('.compare-actions .p').click()")
        self.wait("S.version===1&&!pending&&S.plan[0].review&&!S.proposal")
        self.shot("19-confirm")
        mini=self.api._windows["mini"]
        self.show(mini)
        self.api._open("mini","home")
        self.win=mini
        self.wait("!!document.querySelector('.resumeBox .p')&&k==='home'&&!pending")
        self.shot("20-mini")
        self.js("document.querySelector('.resumeBox .p').click()")
        self.wait("!!c.quiz?.needsReason&&!pending&&c.quiz.q.includes('100 笔')")
        self.shot("21-transfer")
        self.send("4/20")
        assert self.js("c.quiz.awaitingReason&&c.skills[0].level===2")
        self.shot("22-reason")
        self.send("因为只看触发提示的20笔")
        assert self.js("!c.quiz&&c.skills[0].level===3")
        self.shot("23-independent")
        self.win=self.api._windows["main"]
        self.run("selectRoom(S.sample)")
        self.run("run('reflect')")
        self.js("showPanel('records')")
        self.shot("24-reflect")
        assert self.js("Object.values(S.rooms).filter(r=>r.name==='运筹学')[0].proof.length===0")

def exercise(cls,mode):
    import sys
    from datetime import datetime
    out=Path(tempfile.mkdtemp(prefix="Mentor-dots-"+mode+"-"))
    record=dict(mode=mode,frozen=bool(getattr(sys,"frozen",False)),created=datetime.now().isoformat(),ok=False)
    print(out,flush=True)
    def runner(app):
        t=Tour(app,out,mode=="record")
        try:
            if mode=="import":t.import_files()
            elif mode=="courses":t.courses()
            else:t.demo()
            record["ok"]=True
        except Exception:
            record["error"]=traceback.format_exc()
            print(record["error"])
        finally:
            record["steps"]=t.steps
            if t.frames:
                (out/"capture.json").write_text(json.dumps(t.frames),encoding="utf8")
            (out/"report.json").write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding="utf8")
            app._exit()
    with tempfile.TemporaryDirectory() as folder:
        api=cls(Path(folder),False)
        if mode not in ("import","courses"):begin(api)
        api.launch(runner)
    if not record["ok"]:raise SystemExit(1)
