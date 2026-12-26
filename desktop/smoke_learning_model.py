"""Check the learning model through two hidden WebView2 windows and a simulated model."""
import base64
from datetime import datetime
from functools import partial
import json
from pathlib import Path
import sys
import tempfile
from threading import Event
import time
import traceback
from unittest.mock import patch

import app
from builder_fixture import respond
from desktop import Desktop
from model_settings import ModelSettings
from sample_course import deck
from walkthrough import Tour


PROBABILITY = (
    ("条件概率 Conditional Probability", "已知条件成立时，只在这个条件留下的样本空间内计算。"),
    ("用已知事件作分母", "先确定条件中的全部对象，再数出其中也满足目标的对象。"),
)
EVALUATION = (
    ("查准率 Precision", "分类器的混淆矩阵中，查准率是真正例占所有预测正例的比例。"),
    ("召回率 Recall", "召回率是真正例占所有实际正例的比例。"),
)
DIFFUSION = (
    ("潜空间 Latent space", "扩散过程在编码器产生的特征表示中进行。"),
    ("推理延迟和生成画质", "比较系统端到端延迟时，还应考虑编解码和采样次数。"),
)
TRANSFER_QUESTION = "给我讲讲查准率"
CLAIM = "你可能把潜空间当成了一张缩小的原图。"
REPAIR = "我在用尺寸打比方，接下来关注采样为什么能省计算。"
READ_INTENT = "读懂潜扩散论文的直觉和主要贡献"
INTERVIEW_INTENT = "准备产品面试，说明生成画质和端到端延迟的取舍"
STALE_QUESTION = "沿用刚才的学习依据，继续讲下一步"


class Preview(Desktop):
    def run(self, ready=None):
        """Avoid the system tray, hotkeys, startup registration and desktop notifications."""
        try:
            for window in self._windows.values():
                if not window.events.loaded.wait(20):
                    raise TimeoutError("WebView2 did not load")
            ready(self)
            self.passed = True
        except Exception:
            self.failure = traceback.format_exc()
        finally:
            self._exit()


class SimulatedTeacher:
    def __init__(self, report):
        self.report = report
        self.release_stale = Event()

    @staticmethod
    def plan(_route, _context, mcp):
        mcp({"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {}})
        for index, name in enumerate(("review_materials", "build_knowledge_graph",
                                      "build_learning_profile", "draft_learning_plan"), 1):
            response = mcp({"jsonrpc": "2.0", "id": index, "method": "tools/call", "params": {"name": name}})
            if response["result"].get("isError"):
                raise AssertionError(response)
        return {"reply": "学习计划草案准备好了。"}

    def ask(self, _connection, context, *, current, progress, delta=None, **_options):
        lesson = context["lesson"]
        learning = lesson.get("学习依据", {})
        question = lesson.get("学生输入", "")
        actions = {}
        if question == TRANSFER_QUESTION:
            related = learning.get("related_experience", [])
            self.report["transfer"].append({"related": related, "unknowns": learning["unknowns"]})
            reply = ("沿用你算条件概率的经验，先圈出模型判断为正的记录。这里该把哪一组当作分母？"
                     if related else "先看分类器标为正例的一组记录。查准率关注这一组里有多少真的为正。")
        elif question == "出一道需要独立判断分母的小题":
            assert "start_practice" in context["actions"], lesson
            actions["start_practice"] = {}
            reply = "写出样本空间，再独立计算。"
        elif question in ("潜空间是不是像把图片缩小？", "能把潜空间理解成缩小像素吗？"):
            assert "u1" in lesson["判断可引用"], lesson
            actions["propose_learning_claim"] = {"text": CLAIM, "ref": "u1"}
            reply = "你刚才的比喻让我想核对一下。缩小的是原图，还是编码后的特征？"
        elif question == "我只是打个比方。为什么会更快？":
            self.report["clarification"] = learning.get("active_claims", [])
            reply = "沿着你的问题看计算量。特征网格更小，反复处理的空间位置更少。"
        elif question == "按我刚纠正的意思继续":
            assert any(row.get("text") == REPAIR for row in learning.get("learner_corrections", [])), learning
            reply = "我们从每一步要处理多少特征位置开始。"
        elif question == STALE_QUESTION:
            assert any(row.get("text") == REPAIR for row in learning.get("learner_corrections", [])), learning
            delta("根据旧记录，我准备从这里讲。", True)
            if not self.release_stale.wait(20):
                raise AssertionError("The stale mock reply was not released")
            self.report["staleModelReturned"] = True
            return {"reply": "这是一条已经失效的回复。", "actions": {}}
        elif question == "这篇论文要讲到哪一步？":
            intent = learning["intent"]["text"]
            self.report["goals"].append(intent)
            reply = ("面试时用一个例子说明网格大小变化，再解释延迟为何要实测。"
                     if "面试" in intent else "先说核心贡献和直观过程，公式可以以后再看。")
        else:
            reply = "先从课件中的这个问题开始。"
        progress("read_study_context")
        if delta:
            delta(reply[:8], True)
            # Hidden WebView2 windows coalesce timer callbacks.
            time.sleep(1.35)
            if not current():
                raise ValueError("学习依据已更新，请重试。")
            delta(reply[8:], False)
        return {"reply": reply, "actions": actions, "tools": ["read_study_context"]}


def file_expr(title, pages):
    data = base64.b64encode(deck(pages)).decode("ascii")
    return "new File([Uint8Array.from(atob('" + data + "'),x=>x.charCodeAt(0))]," + json.dumps(title+".pptx") + ")"


def exercise(api, directory, report, teacher):
    tour = Tour(api, directory, False)
    js, wait = tour.js, tour.wait
    main, mini = api._windows["main"], api._windows["mini"]
    mini.resize(380, 495)
    ready = "!busy && !pending && !$('modal').open"

    def upload(title, pages, preset="auto", detail=""):
        js("enroll(false,[" + file_expr(title, pages) + "])")
        wait("!!$('quickSubmit') && !$('quickSubmit').disabled")
        assert js("$('quickNotice').textContent.includes('作答摘要') && $('quickImport').shareLearningEvidence")
        assert "逐点学会" in js("$('uploadGoalSummary').textContent")
        if preset != "auto":
            js("$('uploadGoal').open=true;$('goal').value=" + json.dumps(preset) +
               ";$('goal').dispatchEvent(new Event('change',{bubbles:true}));" +
               "$('custom').closest('details').open=true;$('custom').value=" + json.dumps(detail) +
               ";$('custom').dispatchEvent(new Event('input',{bubbles:true}));")
            assert js("$('uploadGoal').querySelector('.goalHint').textContent.length>0")
            assert "快速读懂 · 已补充" in js("$('uploadGoalSummary').textContent")
            tour.shot("goal-upload")
        js("$('quickSubmit').click()")
        wait(ready + " && c.name===" + json.dumps(title) + " && c.preparation?.phase==='ready'")
        return js("k")

    def select(course):
        js("void selectRoom(" + json.dumps(course) + ")")
        wait(ready + " && k===" + json.dumps(course))

    def send(text, expected):
        js("""window.learningSmokeObserver?.disconnect();
          window.learningSmokeStages = {};
          window.learningSmokeBubble = el => {
              const rect = el.getBoundingClientRect();
              return [Math.abs($('messages').getBoundingClientRect().right - rect.right), rect.width];
          };
          window.learningSmokeObserver = new MutationObserver(() => {
              const user = document.querySelector('#messages > .mine[data-sending]');
              if (user) {
                  if (!learningSmokeStages.user) {
                      learningSmokeStages.user = performance.now();
                      learningSmokeStages.sent = learningSmokeBubble(user);
                  }
                  if (!learningSmokeStages.stream && document.querySelector('.liveReply:not([hidden])')) {
                      learningSmokeStages.stream = performance.now();
                      learningSmokeStages.streaming = learningSmokeBubble(user);
                  }
              }
          });
          learningSmokeObserver.observe($('messages'), {attributes:true, subtree:true, childList:true, characterData:true});
        """)
        js("$('msg').value=" + json.dumps(text) + ";$('msg').dispatchEvent(new Event('input'));void send()")
        wait(ready + " && $('messages').textContent.includes(" + json.dumps(expected) + ")")
        timing = js("learningSmokeStages")
        assert {"user", "stream"} <= timing.keys() and timing["user"] <= timing["stream"], timing
        final = js("learningSmokeBubble([...$('messages').children].filter(el=>el.matches('.mine')).at(-1))")
        for right, width in (timing["sent"], timing["streaming"], final):
            assert right <= 1 and abs(width-final[1]) <= 1, (text, timing, final)
        assert js("!document.querySelector('#messages > .mine[data-sending]')")
        if text == "继续":
            report.setdefault("continueBubble", {})[js("mini?'mini':'main'")] = [timing["sent"], timing["streaming"], final]
        report.setdefault("renderTimingMs", []).append(round(timing["stream"] - timing["user"]))
        return js("c.messages.at(-1).text")

    def portrait(course, selector="#folioLearning section"):
        js("void openPortrait(" + json.dumps(course) + ")")
        wait("$('modal').open && !!document.querySelector(" + json.dumps(selector) + ")")

    def set_goal(text, mode, preset="custom"):
        js("learnMenu();document.querySelector(\"button[onclick='learningGoal()']\").click()")
        wait("$('modal').open && !!$('learningGoalEditor')")
        assert js("Array.from($('intentPreset').options, option=>option.textContent)"
                  ".slice(1,4).join('、')==='快速读懂、逐点学会、考前复习'")
        js("$('intentPreset').value=" + json.dumps(preset) +
           ";$('intentPreset').dispatchEvent(new Event('change',{bubbles:true}));" +
           "$('intentText').value=" + json.dumps(text) + ";$('intentMode').value=" + json.dumps(mode) +
           ";$('saveIntent').click()")
        wait(ready)
        wait("!!document.querySelector('.goalProgress')")

    watch_layout = """[
        innerWidth, innerHeight,
        $('stream').scrollWidth - $('stream').clientWidth,
        $('modal').scrollWidth - $('modal').clientWidth,
        $('cancel').getBoundingClientRect().right <= innerWidth
    ]"""

    wait("!!S && S.requiresAI && S.teachers")
    probability = upload("概率练习", PROBABILITY)
    evaluation = upload("评测面试", EVALUATION)
    report["before"] = send(TRANSFER_QUESTION, "先看分类器标为正例")
    select(probability)
    send("出一道需要独立判断分母的小题", "写出样本空间")
    wait("!!$('blank') && !!c.quiz")
    assert js("c.quiz.topic==='conditional'")
    js("$('blank').value='3/17';$('blank').dispatchEvent(new Event('input'));void submitBlank()")
    wait(ready + " && c.proof.at(-1)?.status==='独立通过'")
    proof = js("c.proof.at(-1).id")
    select(evaluation)
    report["after"] = send(TRANSFER_QUESTION, "沿用你算条件概率的经验")
    assert js("!c.proof.length && !!document.querySelector('.lessonBasis')")
    portrait(evaluation, "#folioLearning .lessonExperience")
    assert "独立通过" in js("$('folioLearning').innerText")
    assert "概率练习" in js("$('folioLearning').innerText")
    js("$('modal').close()")
    state = api._school.call("learningContext", {"k": evaluation})
    assert state["related"][0]["course"] == probability
    assert state["sharing"][0]["enabled"]
    assert api._school.call("get", {"k": probability})["rooms"][probability]["proof"][-1]["id"] == proof
    report["sharingFromUpload"] = all(api._school.call("learningContext", {"k": course})["sharing"][0]["enabled"]
                                      for course in (probability, evaluation))
    portrait(probability, "#folioLearning [data-sharing]")
    js("""{
        const sharing = document.querySelector('.lessonSharing')
        sharing.open = true
        sharing.querySelector('input').click()
    }""")
    wait("!document.querySelector('[data-sharing]').disabled && !document.querySelector('[data-sharing]').checked")
    assert not api._school.call("learningContext", {"k": probability})["sharing"][0]["enabled"]
    js("$('modal').close()")
    report["afterRevocation"] = send(TRANSFER_QUESTION, "先看分类器标为正例")
    select("home")
    js("void run('draft',{today:30})")
    wait(ready + " && !!S.proposal?.plan.length && !S.plan.length")
    js("void run('approve',{id:S.proposal.id})")
    wait(ready + " && S.version===1 && !!S.plan.length")
    confirmed = js("JSON.stringify(S.plan)")

    paper = upload("潜扩散论文", DIFFUSION,"overview",READ_INTENT)
    uploaded_intent = api._school.call("learningContext", {"k": paper})["intent"]
    assert uploaded_intent["preset"] == "overview" and uploaded_intent["detail"] == READ_INTENT, uploaded_intent
    assert js("document.querySelector('.planGoal').textContent.includes('快速读懂')")
    set_goal(READ_INTENT, "course","overview")
    assert js("document.querySelector('.goalProgress').textContent.includes('主要结论')")
    tour.shot("goal-updated")
    report["reading"] = send("这篇论文要讲到哪一步？", "公式可以以后再看")
    set_goal(INTERVIEW_INTENT, "session")
    report["interview"] = send("这篇论文要讲到哪一步？", "延迟为何要实测")
    js("void learningGoal()")
    wait("$('modal').open && !!$('clearIntent')")
    js("$('clearIntent').click()")
    wait(ready)
    restored = api._school.call("learningContext", {"k": paper})["intent"]
    assert restored["preset"]=="overview" and restored["detail"]==READ_INTENT, restored
    set_goal("", "session", "exam")
    assert js("document.querySelector('.goalProgress .quick').textContent.includes('做一道摸底题')")
    js("void learningGoal()")
    wait("$('modal').open && !!$('finishIntent')")
    js("$('finishIntent').click()")
    wait(ready)
    assert api._school.call("learningContext", {"k": paper})["intent"]["finished"]
    js("void learningGoal()")
    wait("$('modal').open && !!$('finishIntent') && $('finishIntent').textContent==='继续这个目标'")
    js("$('finishIntent').click()")
    wait(ready)
    assert not api._school.call("learningContext", {"k": paper})["intent"]["finished"]
    assert js("S.version===1 && JSON.stringify(S.plan)===" + json.dumps(confirmed))

    send("潜空间是不是像把图片缩小？", "编码后的特征")
    assert js("!!document.querySelector('.lessonBasis')")
    portrait(paper, "#folioLearning .learningClaim")
    assert CLAIM in js("$('folioLearning').textContent")
    js("$('modal').close()")
    report["afterCorrection"] = send("我只是打个比方。为什么会更快？", "空间位置更少")
    portrait(paper, "#folioLearning .learningClaim")
    assert "已撤回" in js("$('folioLearning').textContent")
    assert js("!c.proof.length")
    report["layouts"]["main"] = js(watch_layout)
    js("$('modal').close()")
    send("能把潜空间理解成缩小像素吗？", "编码后的特征")
    portrait(paper, "#folioLearning .learningClaim")
    js("""{
      const active = document.querySelector('.learningClaim:has([data-action=edit])')
      active.open = true
      active.querySelector('textarea').value = """ + json.dumps(REPAIR) + """
      active.querySelector('[data-action=edit]').click()
    }""")
    wait("$('folioLearning').textContent.includes('已由你更正')")
    assert REPAIR in js("$('folioLearning').innerText")
    js("$('modal').close()")
    report["afterPortraitEdit"] = send("按我刚纠正的意思继续", "处理多少特征位置")

    js("$('msg').value=" + json.dumps(STALE_QUESTION) + ";$('msg').dispatchEvent(new Event('input'));void send()")
    try:
        wait("document.querySelector('.liveReply:not([hidden])')?.textContent.includes('旧记录')")
        tour.win = mini
        select(paper)
        portrait(paper, "#folioLearning .learningClaim")
        report["layouts"]["mini"] = js(watch_layout)
        # Forget from the other window while the agent still holds the previous context.
        assert REPAIR in js("$('folioLearning').innerText")
        for label in ("已由你更正", "已撤回"):
            js("""{
                const item = [...document.querySelectorAll('.learningClaim')].find(el=>
                    el.firstElementChild.textContent.includes(""" + json.dumps(label) + """))
                item.open = true
                item.querySelector('[data-action=forget]').click()
            }""")
            wait("!$('folioLearning').innerText.includes(" + json.dumps(label) + ")")
        tour.win = main
        wait("document.querySelector('.liveStatus')?.textContent.includes('学习依据已更新')")
        assert js("document.querySelector('.liveReply').hidden")
    finally:
        teacher.release_stale.set()
    tour.win = main
    wait(ready + " && $('msg').value===" + json.dumps(STALE_QUESTION))
    assert not js("c.messages.some(m=>m.text.includes('这是一条已经失效的回复。'))")
    report["staleDraftRestored"] = True
    portrait(paper)
    assert not js("document.querySelector('.learningClaim')")
    assert CLAIM not in js("$('folioLearning').innerText")
    assert api._school.call("learningContext", {"k": paper})["claims"] == []
    assert not report["clarification"]
    tour.win = mini
    js("$('modal').close();void learningGoal()")
    wait("$('modal').open && !!$('intentPreset')")
    js("$('intentPreset').value='custom';$('intentPreset').dispatchEvent(new Event('change',{bubbles:true}))")
    assert js("$('intentText').closest('details').open && document.activeElement===$('intentText')")
    assert js("""(()=>{
        const save=$('saveIntent'), b=save.getBoundingClientRect(), dialog=$('modal').getBoundingClientRect();
        return b.top>=dialog.top && b.bottom<=dialog.bottom &&
            document.elementFromPoint((b.left+b.right)/2,(b.top+b.bottom)/2)===save
    })()""")
    report["layouts"]["miniGoal"] = js(watch_layout)
    tour.shot("goal-mini")
    js("$('modal').close()")
    for window in (main, mini):
        tour.win = window
        tour.show(window)
        select(paper)
        send("继续", "先从课件中的这个问题开始。")
    for layout in report["layouts"].values():
        assert layout[2] <= 1 and layout[3] <= 1 and layout[4], layout


def main():
    output = Path(sys.argv[1]) if len(sys.argv)>1 else Path(tempfile.mkdtemp(prefix="mentor-ontology-"))
    output.mkdir(parents=True, exist_ok=True)
    report = dict(ok=False, simulated=True, transfer=[], goals=[], layouts={}, networkAttempts=0)
    teacher = SimulatedTeacher(report)

    def deny_network(*_args, **_kwargs):
        report["networkAttempts"] += 1
        raise AssertionError("External network is disabled for this test")

    try:
        with (tempfile.TemporaryDirectory(prefix="mentor-test-profile-") as profile_directory,
              patch.object(app, "ModelSettings", partial(ModelSettings, environ={"DSKEY": "fixture-ontology"})),
              patch.object(app, "infer", side_effect=lambda _connection, payload: respond(payload)),
              patch("materials.cloud_parse", side_effect=deny_network),
              patch("socket.create_connection", side_effect=deny_network)):
            api = Preview(Path(profile_directory))
            api._teacher.planner = teacher.plan
            api._school.simulated_time = datetime(2028, 1, 4, 11)
            with patch.object(api._bots.worker, "ask", side_effect=teacher.ask):
                api.launch(lambda desktop: exercise(desktop, output, report, teacher))
            if not getattr(api, "passed", False):
                raise RuntimeError(getattr(api, "failure", "WebView2 check failed"))
            assert not report["networkAttempts"]
            assert [bool(entry["related"]) for entry in report["transfer"]] == [False, True, False]
            report["ok"] = True
    except Exception:
        report["error"] = traceback.format_exc()
        raise
    finally:
        (output/"report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")


if __name__ == "__main__":
    main()
