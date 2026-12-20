"""Exercise the embedded reader and library in the Windows desktop shell."""
import base64
from datetime import datetime
from functools import partial
import json
from pathlib import Path
import sys
import tempfile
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
        api=Preview(Path(home))
        api._school.simulated_time=datetime(2028,1,4,12)
        api.launch(lambda desktop: exercise(desktop,output))
        assert getattr(api,"passed",False),getattr(api,"failure","startup failed")
        infer.assert_not_called()
    print("Split view, source attachment, PDF zoom, library, lab, and compact return passed")


if __name__=="__main__":
    main()
