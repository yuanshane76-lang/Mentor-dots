"""Simulated model replies over the actual desktop bridge. No account or network."""
from pathlib import Path
import base64
import json
import sys
import tempfile
import traceback
from unittest.mock import patch

from desktop import Desktop
from sample_course import deck
from syllabus import AUTHOR, REVIEWER
from walkthrough import Tour


def exercise(out):
    out.mkdir(parents=True,exist_ok=False)
    roles=[]
    status=dict(offline=True,simulated_model=True,roles=roles,ok=False)
    def mock(key,payload):
        assert not key
        role,text=[row["content"] for row in payload["messages"]]
        data=json.loads(text)
        if role==AUTHOR:
            roles.append("author")
            return json.dumps(dict(notes=[dict(id=n["id"],quote=n["sources"][0]["quote"],
                summary="在满足条件的样本中求比例。") for n in data]))
        assert role==REVIEWER
        roles.append("reviewer")
        return '{"accept":[0]}'
    def run(api):
        try:
            t=Tour(api,out,False)
            t.show(t.win)
            t.wait("!!S&&!!document.querySelector('.welcome')")
            payload=deck([("条件概率（Conditional Probability）","先修知识：样本空间"),
                          ("Sample space","样本取值的全集。")])
            t.js("enroll(false,[new File([Uint8Array.from(atob('"+base64.b64encode(payload).decode()+"'),x=>x.charCodeAt(0))],'统计.pptx')])")
            t.js("if(!$('quickLocal').checked)$('quickLocal').click();void upload(false)")
            t.wait("!busy&&!pending&&!$('modal').open&&c.preparation?.phase==='local'")
            t.js("void courseMap().then(()=>mapPreview(1))")
            t.wait("!!$('mapRun')")
            assert not roles
            t.shot("preview-simulated")
            t.js("document.querySelector('#mapRun .p').click()")
            t.wait("!!document.querySelector('.mapNote')")
            assert roles==["author","reviewer"]
            assert t.js("syllabusView.graph.checked.length===1&&syllabusView.graph.audits[0].vetoed===1")
            t.shot("checked-simulated")
            t.js("$('modal').close()")
            key=t.js("k")
            t.win=api._windows["mini"]
            t.show(t.win)
            api._open("mini",key)
            t.wait("k==="+json.dumps(key)+"&&!!S&&!pending")
            t.js("void courseMap()")
            t.wait("!!document.querySelector('.mapNote')")
            assert t.js("$('modal').scrollWidth<=$('modal').clientWidth+1")
            t.shot("mini-simulated")
            status.update(ok=True,steps=t.steps)
        except Exception:
            status["error"]=traceback.format_exc()
        finally:
            (out/"report.json").write_text(json.dumps(status,ensure_ascii=False,indent=2),"utf8")
            api._exit()

    with tempfile.TemporaryDirectory() as temp,patch("app.infer",side_effect=mock):
        api=Desktop(Path(temp),False)
        api._model="模拟模型"
        api.launch(run)
    if not status["ok"]:raise SystemExit(1)


if __name__=="__main__":
    exercise(Path(sys.argv[1]))
