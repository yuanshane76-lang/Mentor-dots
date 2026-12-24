"""Exercise a single-click upload, asynchronous preparation and schedule preview."""
import base64
from collections import Counter
from datetime import datetime, timedelta
from functools import partial
import json
from pathlib import Path
import sys
import tempfile
from threading import Event
import traceback
from unittest.mock import patch

import app
from builder_fixture import LESSONS, respond
from model_settings import ModelSettings
from sample_course import deck
from walkthrough import Tour


def exercise(api, output, report, started, resume):
    tour = Tour(api, output, False)
    js, wait = tour.js, tour.wait
    wait("typeof S !== 'undefined' && !!S && !!S.model && !!document.querySelector('.welcome')")
    assert js("$('top').querySelector('.name strong').textContent") == "Mentor"
    entries = []
    for n, (_title, pages) in enumerate(LESSONS, 1):
        data = base64.b64encode(deck(pages)).decode("ascii")
        name = json.dumps(f"概率论 第{n}讲.pptx")
        entries.append("new File([Uint8Array.from(atob('" + data + "'),x=>x.charCodeAt(0))]," + name + ")")
    js("enroll(false,[" + ",".join(entries) + "])")
    wait("$('modal').open && !!$('quickExam') && !!$('quickSubmit') && !$('quickSubmit').disabled")
    assert js("!$('quickLocal') && $('quickNotice').textContent.includes('按量计费') && !$('quickExam').required")
    exam = (api._school.simulated_time + timedelta(days=10)).strftime("%Y-%m-%dT09:00")
    js("$('quickExam').value=" + json.dumps(exam) + ";$('quickExam').dispatchEvent(new Event('change'))")
    assert js("$('modal').scrollWidth<=$('modal').clientWidth+1")
    tour.shot("import")
    assert not report["calls"]

    # Record unexpected interruptions even if a navigation closes them immediately.
    js("""window.qaInterruptions=[];
        window.confirm=window.prompt=window.alert=msg=>{qaInterruptions.push(String(msg));return false};
        const show=HTMLDialogElement.prototype.showModal;
        HTMLDialogElement.prototype.showModal=function(){
            qaInterruptions.push($('title').textContent); return show.call(this)
        };
        $('quickSubmit').click()""")
    try:
        wait("!busy && !pending && !$('modal').open && k!=='home' && c.ids.length===2"
             " && c.preparation?.phase==='running' && !!$('preparationCard')?.offsetHeight")
        if not started.wait(10):
            raise AssertionError("No preparation request after upload")
        course = js("k")
        assert js("c.exam") == exam
        assert js("$('top').querySelector('.name strong').textContent === c.name + ' Dot'")
        assert "Dot 正在制定学习计划" in js("$('preparationCard').textContent")
        assert js("!!c.name && !!$('preparationCard').textContent.trim()")
        assert not js("qaInterruptions")
        tour.shot("preparing")
        js("void selectRoom('home')")
        wait("k==='home' && !pending")
        js("void selectRoom(" + json.dumps(course) + ")")
        wait("!pending && k===" + json.dumps(course) + " && c.preparation?.phase==='running'"
             " && !!$('preparationCard')?.offsetHeight && !$('modal').open")
        assert report["calls"] == ["extract"]
    finally:
        resume.set()

    wait("!busy && !pending && !$('modal').open && c.preparation?.phase==='ready'"
         " && c.outline?.mode==='wiki' && !!S.proposal && !!$('quickSchedule')?.offsetHeight")
    assert js("k") == course
    assert "把第一项学习任务" in js("$('preparationCard').innerText")
    assert js("S.plan.length===0 && S.proposal.plan.some(t=>t.k===k && t.topicTitle && t.goal)")
    assert not js("qaInterruptions")
    tour.shot("ready")
    js("$('quickSchedule').click()")
    wait("$('modal').open && !!document.querySelector('.plan-diff')")
    assert js("S.plan.length===0 && S.version===0")
    assert len(js("qaInterruptions")) == 1
    tour.shot("schedule")
    js("$('modal').close()")
    wait("!$('modal').open")
    js("void courseMap()")
    wait("!!$('topicList') && $('title').textContent === '课程本体'")
    js("showNetwork()")
    wait("!!$('nodeProof')?.querySelector('button[onclick^=viewConceptEvidence]')")
    node = js("syllabusView.netNode.id")
    js("$('nodeProof').querySelector('button[onclick^=viewConceptEvidence]').click()")
    wait("!!$('folioPoints')?.querySelector('details[open] .pointBody')")
    assert js("folioData.courses[folioIndex].points[+$('folioPoints').querySelector('details[open]').dataset.index].graphId") == node
    assert js("$('folioPoints').textContent.includes('暂无作答证据')")
    assert js("$('folioPoints').textContent.includes('课件出处')")
    expected = dict(extract=2, extract_review=2, combine=1, combine_review=1)
    if Counter(report["calls"]) != expected:
        raise AssertionError("Unexpected model stages or duplicate preparation on room switch")
    report.update(steps=tour.steps, exam=exam, topics=js("c.outline.topics"),
                  tasks=js("S.proposal.plan.length"), automaticDialogs=0)
    # Older releases left enrolled classes at the learning-node step. Reuse the
    # original library entries without a second upload or implicit transmission.
    js("$('modal').close()")
    wait("!$('modal').open")
    api._library.chunk(base64.b64encode(deck([("条件概率","原页目标")])) , True)
    doc=api._library.ingest("既有课程.pptx",dict(goal="points",minutes=30,start=api._school.simulated_time.date().isoformat()))
    old=api._school.call("enroll",dict(name="既有课程",ids=[doc["id"]]))["selected"]
    api._school.call("course",dict(k=old,exam="",due="",scope=""))
    js("void selectRoom("+json.dumps(old)+")")
    wait("k==="+json.dumps(old)+" && !pending && !c.preparation")
    js("void courseMap()")
    wait("!!document.querySelector('button[onclick=\"prepareExisting()\"]')")
    assert len(report["calls"]) == 6
    js("document.querySelector('button[onclick=\"prepareExisting()\"]').click()")
    wait("!pending && !$('modal').open && c.preparation?.phase==='ready' && !!$('quickSchedule')")
    assert len(report["calls"]) == 8
    report["existingClass"]=True
    report["newClassCalls"]=6


def main():
    from desktop import Desktop

    class Preview(Desktop):
        def run(self, ready=None):
            # Use only the hidden test window. No global hotkey, tray or reminders.
            try:
                if not self._windows["main"].events.loaded.wait(20):
                    raise TimeoutError("WebView2 did not load")
                ready(self)
                self.passed = True
            except Exception:
                self.failure = traceback.format_exc()
            finally:
                resume.set()
                self._exit()

    output = Path(sys.argv[1]) if len(sys.argv)>1 else Path(tempfile.mkdtemp(prefix="Mentor-quick-"))
    output.mkdir(parents=True, exist_ok=True)
    report = dict(ok=False, simulated=True, calls=[], networkAttempts=0)
    started, resume = Event(), Event()

    def simulate(connection, payload):
        assert connection.provider == "deepseek" and connection.model == payload["model"]
        stage = json.loads(payload["messages"][-1]["content"])["stage"]
        report["calls"].append(stage)
        if not started.is_set():
            started.set()
            if not resume.wait(60):
                raise TimeoutError("UI did not return from room switch")
        return respond(payload)

    def deny_network(*args, **kwargs):
        report["networkAttempts"] += 1
        raise AssertionError("Network blocked in simulated check")

    try:
        isolated = partial(ModelSettings, environ={"DEEPSEEK_API_KEY": "fixture-quick-import"})
        with (tempfile.TemporaryDirectory() as home,
              patch.object(app, "ModelSettings", isolated),
              patch.object(app, "infer", side_effect=simulate),
              patch("materials.cloud_parse", side_effect=deny_network),
              patch("socket.create_connection", side_effect=deny_network)):
            api = Preview(Path(home))

            def mock_planner(route, context, mcp):
                mcp({"jsonrpc":"2.0","id":0,"method":"initialize","params":{}})
                actions = ["review_materials","build_knowledge_graph","build_learning_profile","draft_learning_plan"]
                for index,name in enumerate(actions,1):
                    response = mcp({"jsonrpc":"2.0","id":index,"method":"tools/call","params":{"name":name}})
                    assert not response["result"].get("isError"),response
                return {"reply":"我已经把第一项学习任务整理好了。"}

            api._teacher.planner = mock_planner
            api._school.simulated_time = datetime.now().replace(hour=12, minute=0, second=0, microsecond=0)
            api.launch(lambda desktop: exercise(desktop, output, report, started, resume))
            if not getattr(api,"passed",False):
                raise RuntimeError(getattr(api, "failure", "UI check failed"))
            assert not report["networkAttempts"]
            report["ok"] = True
    except Exception:
        report["error"] = traceback.format_exc()
        raise
    finally:
        resume.set()
        (output/"report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")


if __name__=="__main__":
    main()
