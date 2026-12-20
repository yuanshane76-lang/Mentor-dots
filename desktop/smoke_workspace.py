"""Windows/WebView2 smoke test. Synthetic classes, no real credentials or network."""
import os
import sys
import tempfile
import time
import traceback
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from sample_course import populate
from walkthrough import Tour


def exercise(api, folder):
    t = Tour(api, folder, False)
    js, wait = t.js, t.wait
    wait("typeof S !== 'undefined' && !!S && !!$('nav').children.length")
    js("document.querySelector('.modelLink').click()")
    wait("!!$('providerKey')")
    assert js("$('providerKey').type === 'password' && !$('providerKey').value")
    t.shot("services")
    for name in ("deepseek", "aliyun"):
        js(f"""document.querySelector('[data-provider="{name}"]').click();
            $('providerKey').value='fixture-{name}'; $('saveModel').click()""")
        wait("!!$('probeModel') && !!$('modelResult').textContent && !$('providerKey').value")
        assert "fixture-" not in js("document.body.innerText")
        js("$('probeModel').click()")
        wait("$('modelResult').textContent.includes('连接正常')")
    js("window.confirm=()=>true;document.querySelector('[data-provider=deepseek]').click(); $('clearSecret').click()")
    wait("!$('clearSecret') && S.providerLabel==='阿里云百炼'")
    js("$('offline').click()")
    wait("!$('offline') && !S.model")
    js("$('modal').close()")
    wait("!$('modal').open")
    js("document.querySelector('[onclick=\"openPortrait()\" ]').click()")
    wait("!!$('folioPage')")
    assert js("[...document.querySelectorAll('.noNotes button')].map(b=>b.textContent.trim())") == ["导入课件"]
    t.shot("empty")
    js("$('modal').close()")
    now=datetime.now().replace(hour=12,minute=0,second=0,microsecond=0)
    api._school.simulated_time = now
    first=populate(api,now)
    second=next(key for key in api._school.call()["rooms"] if key not in ("home",first))
    api._school.call("profile",dict(k=second,background="学过高等数学",style="先画图，再推公式",
                                     goal="独立判断保留区间",depth="逐步推导"))
    q=api._school.call("quiz",dict(k=second))["rooms"][second]["quiz"]
    api._school.call("answer",dict(k=second,id=q["id"],choice=1))
    js("void refresh()")
    wait("Object.keys(S.rooms).length===3")
    js("void openPortrait()")
    wait("document.querySelectorAll('.courseLine').length===2")
    t.shot("overview")
    js("document.querySelector('.observation button').click()")
    wait("!!document.querySelector('.pointEntry[open] .folioItem')")
    js("folioPage(-1);document.querySelectorAll('.courseLine')[1].click()")
    wait("!!$('folioSearch')")
    assert js("$('folioPage').innerText.includes('先画图')")
    t.shot("course")
    js("$('folioFilter').value='pass'; $('folioFilter').onchange()")
    wait("!!document.querySelector('.pointEntry')")
    js("document.querySelector('.pointEntry summary').click()")
    wait("!!document.querySelector('.folioItem')")
    js("$('folioPage').scrollTop=$('folioPage').scrollHeight")
    t.shot("evidence")
    assert js("$('folioPage').scrollWidth<=$('folioPage').clientWidth+1")
    js("document.querySelector('.pointBody button.outline').click()")
    wait("!$('modal').open && !pending && !!c.quiz")
    assert js("c.name")== "运筹学" and js("c.quiz.kind")=="transfer"
    js("void openPortrait(k)")
    wait("!!$('folioPage')")
    js("void folioEdit()")
    wait("!!$('stylePref')")
    assert js("$('stylePref').value")=="先画图，再推公式"
    print("Settings, offline switch, empty state, two courses, evidence, transfer & profile: OK")


def check_workspace(Desktop, output=None):
    import json
    class Preview(Desktop):
        def run(self, ready=None):
            try:
                self._windows["main"].events.loaded.wait(15)
                ready(self)
                self.passed = True
            except Exception:
                self.failure=traceback.format_exc()
            finally:
                self._exit()


    folder=Path(output) if output else Path(tempfile.mkdtemp(prefix="Mentor-workspace-"))
    folder.mkdir(parents=True,exist_ok=True)
    report={"ok":False, "packaged":bool(getattr(sys, "frozen", False))}
    try:
        for key in ("DEEPSEEK_API_KEY","DSKEY","DASHSCOPE_API_KEY","MINERU_API_KEY"):
            os.environ.pop(key,None)
        with tempfile.TemporaryDirectory() as root, patch("app.infer",return_value="OK") as model:
            test=Preview(Path(root))
            test.launch(lambda api: exercise(api,folder))
            if not getattr(test,"passed",False):
                raise RuntimeError(getattr(test,"failure","UI check failed"))
            assert [c.args[0].provider for c in model.call_args_list]==["deepseek","aliyun"]
            report.update(ok=True, simulatedCalls=model.call_count)
    except Exception:
        report["error"]=traceback.format_exc()
        if not getattr(sys, "frozen", False):
            raise
    finally:
        (folder/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")


if __name__ == "__main__":
    from desktop import Desktop
    check_workspace(Desktop, sys.argv[1] if len(sys.argv)>1 else None)
