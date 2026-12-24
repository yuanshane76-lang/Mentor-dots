"""Hidden WebView2 builder exercise with generated slides and no cloud access."""
from collections import Counter
from functools import partial
import json
from pathlib import Path
import sys
import tempfile
import traceback
from unittest.mock import patch

import app
from builder_fixture import respond, seed
from model_settings import ModelSettings
from walkthrough import Tour


def exercise(api, output, course, report):
    tour = Tour(api, output, False)
    js, wait = tour.js, tour.wait
    target = json.dumps(course)
    wait("typeof S !== 'undefined' && !!S && !!S.model && !!S.rooms[" + target + "]")
    js("void selectRoom(" + target + ")")
    wait("!pending && k===" + target + " && c.ids.length===2")
    js("void courseMap()")
    wait("!!$('topicDetail') && typeof openBuilder==='function'")
    js("void openBuilder()")
    wait("!!$('beginAuthor') && !$('beginAuthor').disabled")
    if report["calls"]:
        raise AssertionError("Model requested before consent")
    tour.shot("builder")
    js("void prepPage(0)")
    wait("!!$('transcript')")
    js("prepHome()")
    wait("!!$('beginAuthor') && !prep.busy")

    js("$('beginAuthor').click()")
    wait("!!$('applyWiki') && !$('applyWiki').disabled")
    tour.shot("draft")
    expected = dict(extract=2, extract_review=2, combine=1, combine_review=1)
    if Counter(report["calls"]) != expected:
        raise AssertionError("Unexpected authoring or review requests")

    js("document.querySelectorAll('#courseEdges input').forEach(el=>el.click())")
    js("$('applyWiki').click()")
    wait("!$('applyWiki') && !!$('topicDetail') && !!$('topicDetail').innerText.trim()")
    tour.shot("wiki")
    js("showNetwork(1)")
    wait("!!$('nodePath') && document.querySelectorAll('.netLink').length===2")
    assert js("document.querySelector('.nodeBrowser').getBoundingClientRect().right<=document.querySelector('.netCenter').getBoundingClientRect().left+1")
    assert js("$('modal').scrollWidth<=$('modal').clientWidth+1")
    tour.shot("network")
    js("planWiki()")
    wait("!!$('start')")
    js("document.querySelector('#form button.p').click()")
    wait("!!S.proposal && !pending && !!document.querySelector('.plan-diff')")
    assert js("S.plan.length===0 && S.proposal.plan.some(t=>!!t.topicTitle && !!t.goal)")
    tour.shot("schedule")
    graph = api._school.call("courseMap", dict(k=course))["graph"]
    labels = [n["label"] for n in graph["nodes"]]
    if sorted(labels) != sorted(["样本空间", "联合概率", "条件概率", "贝叶斯定理"]):
        raise AssertionError("The accepted topics were not published to the course")
    if Counter(report["calls"]) != expected:
        raise AssertionError("Publishing must not send the course again")
    report.update(topics=labels, steps=tour.steps, references=sum(len(n["refs"]) for n in graph["nodes"]))


def main():
    # In the executable, the desktop entry point already owns Desktop.
    Desktop = getattr(sys.modules["__main__"], "Desktop", None)
    if Desktop is None:
        from desktop import Desktop

    class Preview(Desktop):
        def run(self, ready=None):
            # Replace tray, hotkeys, and window monitoring with the test driver.
            try:
                if not self._windows["main"].events.loaded.wait(20):
                    raise TimeoutError("Main webview did not load")
                ready(self)
                self.passed = True
            except Exception:
                self.failure = traceback.format_exc()
            finally:
                self._exit()

    argv = sys.argv[1:]
    if "--check-builder" in argv:
        argv = argv[argv.index("--check-builder") + 1:]
    output = Path(argv[0]) if argv else Path(tempfile.mkdtemp(prefix="Mentor-builder-"))
    output.mkdir(parents=True, exist_ok=True)
    report = dict(ok=False, packaged=bool(getattr(sys, "frozen", False)), calls=[], networkAttempts=0)

    def simulate(connection, payload):
        if connection.provider != "deepseek" or connection.model != payload["model"]:
            raise AssertionError("Unexpected test model route")
        stage = json.loads(payload["messages"][-1]["content"])["stage"]
        report["calls"].append(stage)
        return respond(payload)

    def no_network(*args, **kwargs):
        report["networkAttempts"] += 1
        raise AssertionError("Network not allowed in the builder exercise")

    try:
        isolated = partial(ModelSettings, environ={"DEEPSEEK_API_KEY": "fixture-offline-builder"})
        with (tempfile.TemporaryDirectory() as home,
              patch.object(app, "ModelSettings", isolated),
              patch.object(app, "infer", side_effect=simulate),
              patch("materials.cloud_parse", side_effect=no_network),
              patch("socket.create_connection", side_effect=no_network)):
            # This fixture starts with older materials that only have a local index.
            # The production import path is exercised by smoke_quick_import.py.
            api = Preview(Path(home), local_testing=True)
            course = seed(api)
            api.launch(lambda desktop: exercise(desktop, output, course, report))
            if not getattr(api, "passed", False):
                raise RuntimeError(getattr(api, "failure", "UI check failed"))
            if report["networkAttempts"]:
                raise AssertionError("Unexpected network attempt")
            report["ok"] = True
    except Exception:
        report["error"] = traceback.format_exc()
        if not report["packaged"]:
            raise
    finally:
        (output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
