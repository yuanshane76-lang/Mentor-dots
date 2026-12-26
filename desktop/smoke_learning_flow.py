"""A real, hidden WebView2 journey. No teacher keys, messages or real documents."""
import base64
from datetime import datetime, timedelta
from functools import partial
import json
from pathlib import Path
import re
import sys
import tempfile
import traceback
from unittest.mock import patch

import app
from desktop import Desktop
from model_settings import ModelSettings
from sample_course import deck
from test_learning_flow import OR_LECTURES, STATS
from walkthrough import Tour


def exercise(api, directory, report):
    t = Tour(api, directory, False)
    js, wait = t.js, t.wait
    main, mini = api._windows["main"], api._windows["mini"]
    assert mini.events.loaded.wait(20)
    from win32com.shell import shell
    from System.Drawing import Icon
    assert shell.GetCurrentProcessExplicitAppUserModelID() == app.APP_ID
    # This journey skips Desktop._setup: both windows must already have the brand icon.
    expected = Icon(app.APP_ICON).ToBitmap()
    for window in (main, mini):
        actual = window.native.Icon.ToBitmap()
        assert actual.Size == expected.Size
        assert all(actual.GetPixel(x, y) == expected.GetPixel(x, y)
                   for x in range(expected.Width) for y in range(expected.Height))
    mini.resize(380,480)
    steady = "!busy&&!pending&&!$('modal').open"
    for window in (mini, main):
        t.win = window
        wait("!!S && !S.model && !!document.querySelector('.welcome')")
        assert js("[...document.querySelectorAll('.welcome button')].map(b=>b.textContent.trim())") == ["导入学习材料", "试填示例"]
        assert js("$('welcomeTitle').textContent === '从一份材料开始学' && !$('messages').querySelector('.stamp')")
        assert not js("document.querySelector('.welcome').textContent.includes('示例课')")
        assert js("$('bar').offsetHeight===0 && document.querySelector('.modelLink').title.includes('未连接')")
    js("""window.interrupted=[];
          window.alert=window.confirm=window.prompt=text=>{interrupted.push(text);return false};
          const openDialog=HTMLDialogElement.prototype.showModal;
          HTMLDialogElement.prototype.showModal=function(){interrupted.push($('title').textContent);return openDialog.call(this)}""")

    def button(label, scope="#messages"):
        query = "[...document.querySelectorAll("+json.dumps(scope+" button")+")].filter(x=>x.textContent.trim()==="+json.dumps(label)+").at(-1)"
        wait("!!"+query+"?.offsetHeight")
        js(query+".click()")
        wait(steady)

    def enroll(lectures):
        files = []
        for title, pages in lectures:
            data = base64.b64encode(deck(pages)).decode("ascii")
            files.append("new File([Uint8Array.from(atob('"+data+"'),x=>x.charCodeAt(0))],"+json.dumps(title+".pptx")+")")
        js("enroll(false,["+",".join(files)+"])")
        wait("!!$('quickSubmit') && !$('quickSubmit').disabled")
        assert js("!$('quickExam').value && !$('quickLocal')")
        js("interrupted.length=0;$('quickSubmit').click()")
        wait(steady+" && k!=='home' && !!c.opening && !!$('preparationCard')")
        assert not js("interrupted")
        assert js("S.version===0 && !S.plan.length")
        return js("k")

    def select(key):
        js("void selectRoom("+json.dumps(key)+")")
        wait(steady+" && k==="+json.dumps(key))

    def input_value(value):
        wait("!!$('blank')")
        js("$('blank').value="+json.dumps(value)+";$('blank').dispatchEvent(new Event('input'))")

    def submit(value):
        input_value(value)
        js("document.querySelector('.answerLine button').click()")
        wait(steady)

    def capture(label):
        size = js("[innerWidth,innerHeight,$('stream').scrollWidth-$('stream').clientWidth]")
        report["layouts"][label]=size
        # Record the rendered result even on hidden WebViews where Chromium
        # may suspend frame capture when the window has been idle.
        report["rendered"][label] = js("$('messages').innerText.slice(-550)")
        if label in report["screenshots"]:
            t.shot(label)
        assert size[-1]<=1, (label,size)

    ops=enroll(OR_LECTURES)
    assert js("c.ids.length===2 && c.opening.page===3")

    for window in (main, mini):
        t.win = window
        wait("!!S?.proposal?.plan?.length")
        js("""{
            const proposal = S.proposal
            const longTask = {...proposal.plan[0], goal:'用自己的话概括原文，再说明适用条件。'.repeat(26)}
            S.proposal = {...proposal, plan:Array(12).fill(longTask)}
            compareProposal()
            S.proposal = proposal
        }""")
        wait("""document.querySelector('.compare-scroll').scrollHeight >
                document.querySelector('.compare-scroll').clientHeight""")
        before = js("""['#cancel','.compare-actions','dialog'].map(s =>
                        document.querySelector(s).getBoundingClientRect().toJSON())""")
        js("document.querySelector('.compare-scroll').scrollTop=100000")
        assert js("document.querySelector('.compare-scroll').scrollTop") > 0
        after = js("""['#cancel','.compare-actions','dialog'].map(s =>
                       document.querySelector(s).getBoundingClientRect().toJSON())""")
        assert before == after, (before, after)
        close, actions, modal = after
        assert 0 <= modal["top"] <= close["top"] < actions["top"] < actions["bottom"] <= modal["bottom"]
        assert js("""{
            const button = $('cancel')
            const r = button.getBoundingClientRect()
            button.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))
        }""")
        js("$('cancel').click()")
        wait(steady)
    t.win = main
    js("interrupted.length=0")
    question=js("c.opening.question")
    capture("01-opening")
    button("开始学习")
    first=js("c.messages.at(-1).text")
    assert question in first and "可行解" in first and "第 3 页" in first
    report["first"]=first
    assert not js("interrupted")
    capture("02-first")
    hints=[]
    for _ in range(2):
        button("没看懂")
        hints.append(js("c.messages.at(-1).text"))
        assert js("c.position.page===3 && !c.proof.length")
    assert hints[0]!=hints[1] and all("可行解" in hint for hint in hints)
    report["help"]=hints
    button("继续")
    assert "目标函数" in js("c.position.line")
    button("继续")
    assert js("!!c.messages.at(-1).lessonEnd && c.position.doc===c.ids[0]")
    button("试一道题")
    assert js("c.quiz.topic==='recall' && !document.querySelector('.tutorQ .minor b').textContent.includes('目标函数')")
    button("看详解")
    assert js("c.skills.every(s=>s.level<3) && !c.reviews.length")
    select("home")
    stats=enroll(STATS)
    button("开始学习")
    button("试一道题")
    wait("!!c.quiz && !!$('blank')")
    assert js("c.quiz.topic==='conditional' && !c.quiz.helped")
    submit("3/32")
    wait("c.quiz?.stage===1")
    assert "总数" in js("c.quiz.hint")
    report["feedback"]=js("c.quiz.hint")
    input_value("3/1")
    qid=js("c.quiz.id")
    select(ops)
    assert js("!c.quiz && !$('blank')")
    t.win=mini
    wait("!!S && !S.model")
    select(stats)
    assert js("c.quiz.id")==qid and js("$('blank').value")== "3/1"
    assert js("""(()=>{const box=$('stream').getBoundingClientRect();
           const text=document.querySelector('.tutorQ h3').getBoundingClientRect();
           return text.top>=box.top-1 && text.bottom<=box.bottom+1 && $('blank').getBoundingClientRect().bottom<=box.bottom+1})()""")
    capture("03-mini-retry")
    button("暂放")
    wait("!c.quiz && !!document.querySelector('.backToClass')")
    capture("04-mini-return")
    button("接着作答",".backToClass")
    assert js("c.quiz.id")==qid and js("$('blank').value==='3/1' && c.quiz.stage===1")
    submit("3/17")
    wait("!c.quiz && c.skills[0].level===2")
    report["levels"]=[2]
    capture("05-assisted")
    t.win=main
    select(stats)
    seen=set()
    for level in (3,4,5):
        if level==5:
            api._school.simulated_time+=timedelta(hours=25)
            select("home")
            select(stats)
            wait("!!c.reviews.length")
            capture("06-next-day")
            button("独立复测",".backToClass")
        else:
            button("再来一题")
        wait("!!c.quiz && !!$('blank')")
        problem=js("c.quiz.q")
        assert problem not in seen
        seen.add(problem)
        total, base, count=map(int,re.findall(r"(\d+) 笔",problem))
        assert total>base>count
        submit(f"{count}/{base}")
        wait("c.quiz?.awaitingReason")
        if level==3:
            button("改答案",".whyBlock")
            assert js("!c.quiz.awaitingReason && c.skills[0].level===2")
            submit(f"{count}/{base}")
            wait("c.quiz?.awaitingReason")
        assert js("c.skills[0].level")==level-1
        t.send(f"只看触发提示的{base}笔")
        wait("!c.quiz")
        assert js("c.skills[0].level")==level
        report["levels"].append(level)
    assert js("!S.plan.length && S.version===0 && !c.reviews.length")
    report["finalFeedback"]=js("c.messages.at(-1).text")
    assert js("c.proof.at(-1).status==='独立通过' && c.skills[0].level===5")
    capture("07-result")
    report["steps"]=t.steps


def main():
    class Isolated(Desktop):
        def run(self,ready=None):
            try:
                assert self._windows["main"].events.loaded.wait(20)
                ready(self)
                self.passed=True
            except Exception:
                self.failure=traceback.format_exc()
            finally:
                self._exit()

    output=Path(sys.argv[1]) if len(sys.argv)>1 else Path(tempfile.mkdtemp(prefix="mentor-flow-"))
    output.mkdir(parents=True,exist_ok=True)
    report=dict(ok=False, simulatedClock=True, layouts={}, rendered={},
                screenshots=sys.argv[2:] or ["02-first","03-mini-retry"])
    try:
        with (tempfile.TemporaryDirectory() as home,
              patch.object(app,"ModelSettings",partial(ModelSettings,environ={})),
              patch.object(app,"infer",side_effect=AssertionError("no model")) as infer,
              patch("socket.create_connection",side_effect=AssertionError("no network")) as net):
            api=Isolated(Path(home),local_testing=True)
            api._school.simulated_time=datetime(2028,1,4,12)
            api.launch(lambda desktop: exercise(desktop,output,report))
            if not getattr(api,"passed",False):raise RuntimeError(getattr(api,"failure","WebView2 failed"))
            infer.assert_not_called()
            net.assert_not_called()
            report.update(ok=True,modelCalls=0)
    except Exception:
        report["error"]=traceback.format_exc()
        raise
    finally:
        (output/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")


if __name__=="__main__":
    main()
