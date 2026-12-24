"""Exercise the embedded reader and library in the Windows desktop shell."""
import base64
from datetime import datetime
from functools import partial
import json
from pathlib import Path
from threading import Event
import sys
import tempfile
import time
import traceback
from unittest.mock import patch

import app
from desktop import Desktop
from model_settings import ModelSettings
from sample_course import deck
from walkthrough import Tour, tiny_pdf


def exercise(api, output):
    tour = Tour(api, output, False)
    main = api._windows["main"]
    mini = api._windows["mini"]
    assert set(api._windows) == {"main", "mini"}
    def add(name, raw):
        api._library.chunk(base64.b64encode(raw), True)
        return api._library.ingest(name,dict(goal="points", start="2028-01-04", minutes=30))["id"]
    slides = add("运筹学.pptx",deck([("单峰函数","单峰函数只有一个谷底。"),("黄金分割法","先比较两个试探点的函数值。")]))
    pdf = add("参数说明.pdf",tiny_pdf())
    room = api._school.call("enroll",dict(name="运筹学",ids=[slides,pdf]))["selected"]
    quoted = json.dumps(room)
    js, wait = tour.js, tour.wait
    wait("!!S")
    js(f"void selectRoom({quoted})")
    wait(f"k==={quoted}&&!pending")
    js("$('msg').value='保留这条草稿';markDraft();void readerFile()")
    wait("paneView==='reader'&&!!document.querySelector('.sourceText')")
    assert js("$('chat').offsetWidth>260 && $('learningPane').offsetWidth>370"), js("[innerWidth,$('chat').offsetWidth,$('learningPane').offsetWidth]")
    from System import Action
    tour.show(main)
    def mouse(win,event,x,y,button="none",buttons=0):
        result=[]
        payload=json.dumps(dict(type=event,x=x,y=y,button=button,buttons=buttons,clickCount=1))
        win.native.Invoke(Action(lambda:result.append(
            win.native.webview.CoreWebView2.CallDevToolsProtocolMethodAsync("Input.dispatchMouseEvent",payload))))
        assert result[0].Wait(5000)

    initial=js("[$('left').offsetWidth,$('learningPane').offsetWidth]")
    for handle,direction in (("teacherDivider",1),("readerDivider",-1)):
        x,y=js("(()=>{const r=$('"+handle+"').getBoundingClientRect();return [r.x+r.width/2,r.y+140]})()")
        mouse(main,"mousePressed",x,y,"left",1)
        mouse(main,"mouseMoved",x+direction*24,y,"left",1)
        mouse(main,"mouseReleased",x+direction*24,y,"left")
    resized=js("[$('left').offsetWidth,$('learningPane').offsetWidth]")
    assert resized==[initial[0]+24,initial[1]+24],(initial,resized)
    wait("!document.body.classList.contains('resizingPanes')")
    from school import School
    for _ in range(30):
        saved=School(api._library).call().get("splitWidths",{})
        if saved.get("reader")==resized[1]:break
        time.sleep(.05)
    assert saved==dict(teachers=resized[0],reader=resized[1])
    js("$('readerDivider').dispatchEvent(new KeyboardEvent('keydown',{key:'End',bubbles:true}))")
    assert js("$('chat').offsetWidth===320&&$('app').scrollWidth===$('app').clientWidth")
    js("$('readerDivider').dispatchEvent(new MouseEvent('dblclick',{bubbles:true}))")
    assert js("$('chat').offsetWidth>320 && $('left').offsetWidth")==resized[0]
    start = js("c.next.page")
    js("$('readerNext').click()")
    wait("$('readerPage').textContent.includes('黄金分割法')")
    assert js("c.next.page")==start
    assert js("$('msg').value")== "保留这条草稿"
    js("toggleReaderSize()")
    assert js("$('chat').offsetWidth===0 && $('readerPage').textContent.includes('黄金分割法')")
    js("toggleReaderSize();attachReaderPage()")
    assert "第 2 页" in js("$('sourceContext').textContent")
    assert js("$('msg').value")=="保留这条草稿"
    js("$('msg').value='看不懂';markDraft();void send()")
    wait("!busy&&!pending&&c.messages.at(-2)?.text.includes('第 2 页')")
    assert js("c.next.page===2&&$('sourceContext').hidden")
    js("$('readerFile').value="+json.dumps(pdf)+";$('readerFile').dispatchEvent(new Event('change'))")
    wait("!!$('readerPage').querySelector('img')")
    js("$('readerZoom').click()")
    assert js("!!$('readerPage').querySelector('.enlarged')")
    js("void showWorkspace('library')")
    wait("paneView==='library'&&!!$('libraryFrame').contentDocument?.querySelector('.planhero')")
    assert js("$('libraryFrame').contentDocument.body.classList.contains('embedded')")
    js("Array.from($('libraryFrame').contentDocument.querySelectorAll('.planhero button')).at(-1).click()")
    wait("paneView==='reader'&&Array.from($('readerTools').querySelectorAll('button')).some(b=>b.textContent==='完成本项')")
    wait("!!$('readerPage').querySelector('img')")
    original_version=api._library.get(pdf)["version"]
    js("Array.from($('readerTools').querySelectorAll('button')).find(b=>b.textContent==='完成本项').click()")
    wait("Array.from($('readerTools').querySelectorAll('button')).some(b=>b.textContent==='已完成')")
    updated=api._library.get(pdf)
    assert updated["version"]!=original_version and updated["tasks"][0]["done"]
    assert js("c.next.page===2&&!c.proof.length")
    js("closeLearningPane();void run('quiz')")
    wait("!pending&&!!c.quiz")
    quiz=js("c.quiz.id")
    js("void readerFile()")
    wait("paneView==='reader'&&!!$('readerPage').querySelector('img')")
    js("attachReaderPage()")
    assert js("$('learningPane').hidden&&$('sourceContext').hidden") and js("c.quiz.id")==quiz
    js("void run('defer',{id:c.quiz.id})")
    wait("!pending&&!c.quiz")
    js("void run('lab')")
    wait("paneView==='lab'&&!!$('libraryFrame').contentDocument?.querySelector('#chart svg')")
    js("closeLearningPane()")
    assert js("!!$('chat').offsetWidth&&c.next.page===2")
    tour.win=mini
    wait("!!S")
    js(f"void selectRoom({quoted})")
    wait(f"k==={quoted}&&!pending")
    js("void readerFile()")
    wait("paneView==='reader'&&!!document.querySelector('.sourceText')")
    assert js("$('chat').offsetWidth===0&&$('learningPane').scrollWidth<=$('learningPane').clientWidth+1")
    assert js("!$('teacherDivider').offsetWidth && !$('readerDivider').offsetWidth")
    js("document.querySelector('.paneBack').click()")
    assert js("!!$('chat').offsetWidth&&$('learningPane').hidden")
    tour.win=main
    proposal=api._school.call("draft",{"k":"home"})["proposal"]
    api._school.call("approve",{"k":"home","id":proposal["id"]})
    js("void refresh()")
    wait("S.version===1&&!pending")
    js("agenda();Array.from($('form').querySelectorAll('button')).find(b=>b.textContent==='开始学习').click()")
    wait("paneView==='reader' && !pending && !!$('readerPage').querySelector('.sourceText')")
    assert js("!!$('readerTools').querySelector('.pill')&&!$('modal').open")
    js("closeLearningPane()")
    if "--capture" in sys.argv:
        tour.win=main
        tour.show(main)
        js("void readSource({doc:"+json.dumps(pdf)+",page:1})")
        wait("!!$('readerPage').querySelector('img')")
        tour.shot("split-reader")

    js("closeLearningPane()")
    api.require_ai=api._school.ai_only=True
    status=api.model_status()
    saved=api.desk("modelChange",dict(revision=status["revision"],changes=dict(
        provider="deepseek",apiKey="fixture-teaching",model="deepseek-flash",enabled=True)))
    assert saved["status"]["model"]=="deepseek-flash"
    js("void refresh()")
    wait("S.model==='deepseek-flash'&&!pending")
    js("void modelSettings()")
    wait("!!$('saveModel')")
    assert js("S.teachers && !$('form').querySelector('input[type=checkbox]')")
    js("$('modal').close()")
    packet=dict(reply=r"先看只做一步的例子。**第一步** \(x_1=0\) <script>bad()</script>",
                actions={"show_steps":dict(title="试探点",steps=["先选左端","再比较右端"])},
                tools=["show_steps"],usage=dict(input=100,output=20,calls=1))
    finish_reply = Event()

    def stream_reply(connection, context, *, current, progress, delta, **_options):
        delta("先看只做一步", True)
        if not finish_reply.wait(12):
            raise AssertionError("App did not display the partial reply")
        delta("的例子。", False)
        return packet

    with patch.object(api._bots.worker,"ask",side_effect=stream_reply) as explanation:
        assert js("""{
            $('msg').value = '没看懂，请换个例子';
            markDraft();
            void send();
            document.querySelector('#messages > .mine[data-sending]')?.textContent === '没看懂，请换个例子'
        }""")
        try:
            wait("pending==='chat' && document.querySelector('.liveReply')?.textContent==='先看只做一步'")
        finally:
            finish_reply.set()
        wait("!pending && c.messages.at(-1)?.botReply && !$('modal').open")
        assert js("!document.querySelector('.liveTurn') && c.messages.filter(m=>m.mine&&m.text==='没看懂，请换个例子').length===1")
        assert explanation.call_count==1 and "先看只做一步的例子" in js("c.messages.at(-1).text")
        assert js("!!document.querySelector('.bodyText math') && !!document.querySelector('.bodyText strong') && !document.querySelector('.bodyText script')")
        assert js("document.querySelector('.stepFrame:not([hidden])').textContent")=="先选左端"
        js("document.querySelector('.stepDemo button:last-child').click()")
        assert js("document.querySelector('.stepFrame:not([hidden])').textContent")=="再比较右端"
        js("void openPortrait(k)")
        wait("!!document.querySelector('.studyNote')")
        js("document.querySelector('.studyNote').open=true;$('note-0').value='需要换一个例子';void reviseNote(0,false)")
        wait("document.querySelector('.studyNote summary')?.textContent.includes('本人修订')")
        js("void reviseNote(0,true)")
        wait("!!$('folioPage')&&!document.querySelector('.studyNote')")
        js("$('modal').close()")

    with patch.object(api._bots.worker,"ask",side_effect=ValueError("测试调用中断")):
        js("$('msg').value='刚输入的提问';markDraft();void send()")
        wait("!busy && !pending && $('toast').textContent.includes('测试调用中断')")
        assert js("$('msg').value==='刚输入的提问' && !document.querySelector('.liveTurn')")
        assert js("!c.messages.some(m=>m.mine&&m.text==='刚输入的提问')")

    js("void showWorkspace('library')")
    wait("""paneView==='library' && $('libraryFrame').contentDocument
          ?.querySelector('.planbuttons button')?.textContent==='打开课程课件'""")
    assert js("!$('libraryFrame').contentDocument.querySelector('.planhero')")


def main():
    class Preview(Desktop):
        def run(self, ready=None):
            try:
                assert self._windows["main"].events.loaded.wait(20)
                ready(self)
                self.passed=True
            except Exception:
                self.failure=traceback.format_exc()
            finally:
                self._exit()
    output=Path(sys.argv[1]) if len(sys.argv)>1 else Path(tempfile.mkdtemp(prefix="Mentor-reading-"))
    output.mkdir(parents=True,exist_ok=True)
    with (tempfile.TemporaryDirectory() as home,
          patch.object(app,"ModelSettings",partial(ModelSettings,environ={})),
          patch("app.infer",side_effect=AssertionError("unexpected model request")) as infer):
        api=Preview(Path(home),local_testing=True)
        api._school.simulated_time=datetime(2028,1,4,12)
        api.launch(lambda desktop: exercise(desktop,output))
        assert getattr(api,"passed",False),getattr(api,"failure","startup failed")
        infer.assert_not_called()
    print("Divider dragging, reading, compact return, and direct teaching without a lesson dialog passed")


if __name__=="__main__":
    main()
