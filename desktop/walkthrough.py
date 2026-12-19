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
        self.wait("!!$('exam')&&!busy&&c.ids.length===2")
        self.js("$('modal').close();showPanel('docs')")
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
        if mode!="import":begin(api)
        api.launch(runner)
    if not record["ok"]:raise SystemExit(1)
