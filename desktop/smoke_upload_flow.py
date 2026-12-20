"""Isolated WebView2 exercise for compact local upload, cancellation and retry."""
import base64
from datetime import datetime
from functools import partial
import json
from pathlib import Path
import sys
import tempfile
from threading import Event
import traceback
from unittest.mock import patch

import app
from model_settings import ModelSettings
from sample_course import deck
from walkthrough import Tour


def file_js(name, data):
    b64 = base64.b64encode(data).decode("ascii")
    return "new File([Uint8Array.from(atob('" + b64 + "'),x=>x.charCodeAt(0))]," + json.dumps(name) + ")"


def exercise(api, output, report, started, resume):
    tour = Tour(api, output, False)
    tour.win = api._windows["mini"]
    assert tour.win.events.loaded.wait(15)
    tour.win.resize(380, 480)
    js, wait = tour.js, tour.wait
    wait("typeof S !== 'undefined' && !!S && !S.model && k==='home'")
    report["miniSize"] = js("[innerWidth,innerHeight]")
    js("window.bad=" + file_js("2-" + "invalid_file_" * 11 + ".pptx", b"broken"))
    js("window.good=" + file_js("1-" + "OperationsResearch" * 7 + ".pptx",
        deck([("运筹学", "Linear programming"), ("线性规划", "满足全部约束的点称为可行解。")])))
    js("window.corrected=" + file_js("2-习题.pptx", deck([("线性规划", "判断下面两组解是否都满足约束。")])))

    # Select a malformed file, then reorder the retained selection using real controls.
    js("enroll(false,[bad])")
    wait("$('modal').open && !!$('quickSubmit')")
    assert js("!$('quickLocal') && ! $('quickModel').hidden && $('quickSubmit').disabled && !$('quickExam').required")
    assert js("document.activeElement === $('file')")
    report["noKey"] = js("$('quickNotice').textContent")
    # Simulate the settings changing in the other window while the picker
    # is open. The obsolete consent should not read or send any file.
    js("$('quickImport').setRoute({model:'example-only',providerLabel:'模拟',modelRevision:'stale'})")
    assert js("!$('quickLocal') && $('quickNotice').textContent.includes('按量计费')")
    js("$('quickSubmit').click()")
    wait("!busy && $('err').textContent.includes('模型设置已变化')")
    assert js("!$('quickLocal') && !$('quickModel').hidden && $('quickSubmit').disabled")
    assert not report["attempts"]
    # Exercise the parser controls in a fixture without making a model request.
    api.require_ai=api._school.ai_only=False
    js("S.requiresAI=false; $('quickImport').setRoute(S); $('quickSubmit').click()")
    wait("!busy && !pending && $('modal').open && !!$('err').textContent")
    report["errorOverflow"] = js("$('modal').scrollWidth-$('modal').clientWidth")
    assert report["errorOverflow"] <= 1
    assert js("$('err').getBoundingClientRect().bottom <= $('modal').getBoundingClientRect().bottom")
    assert js("document.activeElement === $('file') && document.querySelector('.quickIssue').textContent.includes('扩展名')")
    js("addFiles([good]);document.querySelector('.batchRow button').click()")
    assert js("batch[0]===good && document.activeElement.dataset.step==='-1'")

    # Hold the local parser in-flight. Repeated submits must be ignored. Stop must
    # suppress enrollment, keep prior local work and skip the rest of the queue.
    js("$('quickSubmit').click(); void upload(false)")
    assert started.wait(8)
    assert js("busy && $('quickSubmit').disabled && $('stopUpload').offsetHeight>0")
    assert js("$('modal').scrollWidth<=$('modal').clientWidth+1")
    report["reading"] = js("$('uploadStatus').innerText")
    assert "1 / 2" in report["reading"]
    js("$('stopUpload').click()")
    assert js("$('stopUpload').disabled && $('uploadNext').textContent.includes('不会发送')")
    resume.set()
    wait("!busy && !pending && $('modal').open && $('err').textContent.includes('已停止')")
    assert js("k==='home' && batch.length===2 && document.activeElement === $('quickSubmit')")
    assert report["attempts"] == ["bad", "good"]
    assert not api._library.transfers
    assert len(api._library.list()) == 1
    assert list(api._school.call()["rooms"]) == ["home"]
    report["stopped"] = js("$('err').textContent")
    assert js("$('err').getBoundingClientRect().bottom <= $('modal').getBoundingClientRect().bottom")

    # Reuse the same selection. A partial import should create one course and
    # expose the retry path without a second confirmation or changing the calendar.
    js("$('quickSubmit').click(); void upload(false)")
    wait("!busy && !pending && !$('modal').open && k!=='home' && c.ids.length===1 && c.preparation?.phase==='local'")
    assert js("!c.exam && !S.plan.length && !!S.proposal && c.preparation.notes.length===1")
    assert report["attempts"] == ["bad", "good", "good", "bad"]
    course = js("k")
    report["local"] = js("$('preparationCard').innerText")
    js("document.querySelector('.prepSkipped summary').click()")
    assert js("document.querySelector('.prepSkipped button').offsetHeight>0")
    js("document.querySelector('.prepSkipped button').click()")
    wait("$('modal').open && $('quickImport').appending")
    assert js("document.activeElement === $('file')")
    js("addFiles([corrected]);$('quickSubmit').click()")
    wait("!busy && !pending && !$('modal').open && c.ids.length===2 && !c.preparation.notes.length")
    assert js("k") == course
    assert js("Object.keys(S.rooms).length===2 && !S.plan.length && !S.version")
    assert report["attempts"][-1] == "corrected"
    assert not api._library.transfers
    report["attached"] = js("c.ids.length")


def main():
    from desktop import Desktop

    class Preview(Desktop):
        def run(self, ready=None):
            try:
                ready(self)
                self.passed = True
            except Exception:
                self.failure = traceback.format_exc()
            finally:
                resume.set()
                self._exit()

    output = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix="Mentor-upload-"))
    output.mkdir(parents=True, exist_ok=True)
    report = dict(ok=False, attempts=[], networkAttempts=0)
    started, resume = Event(), Event()

    def deny_network(*args, **kwargs):
        report["networkAttempts"] += 1
        raise AssertionError("Network blocked in local test")

    try:
        with (tempfile.TemporaryDirectory() as home,
              patch.object(app, "ModelSettings", partial(ModelSettings, environ={})),
              patch.object(app, "infer", side_effect=deny_network),
              patch("materials.cloud_parse", side_effect=deny_network),
              patch("socket.create_connection", side_effect=deny_network)):
            api = Preview(Path(home))
            api._school.simulated_time = datetime.now().replace(hour=12, minute=0, second=0, microsecond=0)
            ingest = api._library.ingest

            def delayed(name, *args):
                report["attempts"].append("good" if name.startswith("1-") else "bad" if "invalid_file" in name else "corrected")
                if name.startswith("1-") and not started.is_set():
                    started.set()
                    if not resume.wait(20):
                        raise TimeoutError("UI did not return from local import")
                return ingest(name, *args)

            with patch.object(api._library, "ingest", side_effect=delayed):
                api.launch(lambda desktop: exercise(desktop, output, report, started, resume))
            if not getattr(api, "passed", False):
                raise RuntimeError(getattr(api, "failure", "UI check failed"))
            assert not report["networkAttempts"]
            report["ok"] = True
    except Exception:
        report["error"] = traceback.format_exc()
        raise
    finally:
        resume.set()
        (output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")


if __name__ == "__main__":
    main()
