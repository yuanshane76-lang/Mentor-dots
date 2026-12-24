"""Real runtime round trips with synthetic materials, an injected clock and a loopback provider."""
import base64
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from datetime import datetime, timedelta
from functools import partial
import json
import os
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory, mkdtemp
from threading import Event
from time import monotonic, sleep
import unittest
from unittest.mock import patch
from uuid import uuid4

import app
import test_learning_model_flow as baseline
from builder_fixture import respond
from desktop import Desktop
from drills import build_v1
from maus_worker import OpenMausWorker
from model_settings import ModelSettings
from sample_course import deck
from walkthrough import tiny_pdf


SOURCE = os.getenv("MENTOR_OMB_SOURCE")
OUTPUT = Path(os.environ.get("MENTOR_PILOT_OUTPUT") or mkdtemp(prefix="mentor-pilot-tests-"))
NOW = datetime(2028, 1, 4, 18)


def tool_call(expected, **args):
    def choose(body):
        names = [schema["function"]["name"] for schema in body.get("tools", [])]
        name = next((name for name in names if name == expected or name.endswith("_" + expected)), None)
        if not name:
            raise AssertionError(f"Expected {expected} in the provider tool menu, got {names}")
        return (name, args)
    return choose


def request_lesson(body):
    packet = baseline.lesson(body)
    if packet:
        return packet
    for row in body["messages"]:
        content = row.get("content")
        if row["role"] == "user" and isinstance(content, str) and "MENTOR_RUN=" in content:
            index = content.index('\n{"本轮任务":')
            return json.JSONDecoder().raw_decode(content[index + 1:])[0]["本轮任务"]
    raise AssertionError("没有收到学习上下文")


def find_courses(obj, depth=0):
    if depth > 8:
        return ()
    if isinstance(obj, str):
        try:
            return find_courses(json.loads(obj), depth + 1)
        except ValueError:
            return ()
    if isinstance(obj, dict) and "courses" in obj:
        return obj["courses"]
    values = obj.values() if isinstance(obj, dict) else obj if isinstance(obj, list) else ()
    for value in values:
        if found := find_courses(value, depth + 1):
            return found
    return ()


class PilotFlow(unittest.TestCase):
    call = baseline.LearningModelFlow.call
    room = baseline.LearningModelFlow.room
    context = baseline.LearningModelFlow.context
    set_intent = baseline.LearningModelFlow.set_intent

    def setup_profile(self, engine):
        self.engine = engine
        self.profile_dir = Path(self.enterContext(TemporaryDirectory(prefix="mentor-pilot-course-")))
        self.enterContext(patch.object(app, "ModelSettings", partial(ModelSettings, environ={"DSKEY": "pilot-fixture-key"})))
        self.enterContext(patch("app.infer", side_effect=lambda _connection, payload: respond(payload)))
        self.provider = baseline.FixtureProvider()
        self.addCleanup(self.provider.close)
        self.reopen()

    def reopen(self, engine=None, now=NOW):
        if hasattr(self, "api"):
            self.api._bots.close()
        engine = engine or self.engine
        self.api = Desktop(self.profile_dir, openmaus_source=SOURCE if engine == "maus" else None, learning_review=engine != "base")
        self.api._school.simulated_time = now
        self.api._connection = replace(self.api._connection, endpoint=self.provider.endpoint)
        self.addCleanup(self.api._bots.close)

    def saved(self):
        with closing(sqlite3.connect(self.api._school.path)) as db:
            return json.loads(db.execute("SELECT body FROM school").fetchone()[0])

    def ingest(self, name, raw, goal="points"):
        self.assertNotIn("error", self.api.library("chunk", {"segment":base64.b64encode(raw).decode(), "first":True}))
        result = self.api.library("import", {"name":name, "opts":{"goal":goal, "minutes":30, "start":NOW.date().isoformat()}})
        self.assertNotIn("error", result)
        return result["value"]

    def enroll(self, name, doc, *, existing="home", exam="", wrong_order=False):
        actions = ("draft_learning_plan",) + baseline.PREPARATION_ACTIONS if wrong_order else baseline.PREPARATION_ACTIONS
        self.provider.extend(*(tool_call(op) for op in actions), "先从这份材料的第一个概念开始。")
        with patch("desktop.spawn") as spawned:
            state = self.call("enroll", existing, name=name, ids=[doc["id"]], quick=True, cloud=True,
                              exam=exam, modelRevision=self.api.model_status()["revision"], shareLearningEvidence=True)
        spawned.assert_called_once()
        fn, *args = spawned.call_args.args
        fn(*args)
        course = state["selected"]
        room = self.room(course)
        self.assertEqual(room["preparation"]["phase"], "ready", (room["preparation"], self.provider.errors))
        self.assertEqual(room["outline"]["mode"], "wiki")
        return course

    def ask(self, course, text, reply="先确认题目中的对象，再继续。"):
        self.provider.extend(reply)
        return self.call("chat", course, text=text)["rooms"][course]

    def grade(self, course, outcome, index=0, topic="conditional"):
        before=self.room(course)
        if before["proof"]:
            quiz=self.call("reviewPoint",course,concept=before["proof"][-1]["concept"])["rooms"][course]["quiz"]
        else:
            self.provider.extend(tool_call("start_practice"), "请先独立算一次。")
            quiz = self.call("chat", course, text="可以出一道题让我试试吗？")["rooms"][course]["quiz"]
        self.assertIsNotNone(quiz)
        reason={}
        if quiz["needsReason"]:
            total,base,both = (int(value) for value in re.findall(r"\d+",quiz["q"])[:3])
            right,wrong = f"{both}/{base}",f"{both}/{total}"
            reason={"reason":f"已知这笔申请触发提示，只看触发提示的 {base} 笔，分子为 {both}。"}
        else:
            prompt, right, wrong = build_v1(topic, index)
            self.assertEqual(quiz["q"], prompt)
        if outcome == "assisted":
            self.provider.extend("条件限定了哪一组人？")
            self.call("hint", course, id=quiz["id"])
        self.provider.extend("我们再看看题目里的条件对应哪一组人。")
        result = self.call("answer", course, id=quiz["id"], typed=str(wrong if outcome == "wrong" else right),**reason)
        proof = result["rooms"][course]["proof"][-1]
        self.assertEqual(proof["status"], {"wrong":"需复测","independent":"独立通过","assisted":"辅助完成"}[outcome])
        return proof

    def review(self, course, now, *, force_same=False, reason="上次作答需要再核对已知条件限定的范围。"):
        self.api._school.simulated_time = now
        seen = {}

        def decide(body):
            rows = find_courses(body["messages"])
            seen.update({row["course"]:row for row in rows})
            target = seen[course]
            if target["unfinished"] or force_same:
                return tool_call("suggest_next_study", course=course, action="practice", draft=True, minutes=6,
                                 reason=reason)(body)
            return "没有需要发给学生的新建议。"

        self.provider.extend(tool_call("review_evidence"), decide)
        self.provider.extend("完成本轮学习回顾。")
        started=monotonic()
        ran, alert = self.api._bots.review()
        self.assertTrue(ran, self.saved().get("learningReview"))
        self.assertIn(course, seen, self.provider.errors)
        self.assertFalse(self.provider.errors)
        return seen, alert, monotonic()-started

    def review_messages(self):
        return [m for m in self.room("home")["messages"] if m.get("studyReview")]

    def test_base_and_pilot_keep_original_approval_rule(self):
        self.setup_profile("base")
        paper = self.ingest("研究笔记.pdf", tiny_pdf(), "overview")
        self.enroll("研究笔记", paper)
        plan = self.call("get")
        self.assertFalse(plan["plan"])
        self.assertTrue(plan["proposal"])
        confirmed = self.call("approve", id=plan["proposal"]["id"])
        self.assertEqual(confirmed["version"], 1)
        self.assertNotIn("learningReview",self.saved())
        self.assertFalse(self.provider.errors or self.provider.moves)

    def test_pi_review_uses_same_education_contract(self):
        self.setup_profile("pi")
        doc = self.ingest("概率练习.pptx", deck(baseline.CONDITION_SLIDES))
        course = self.enroll("概率论", doc)
        self.grade(course, "wrong")
        observed, _, _ = self.review(course, NOW + timedelta(minutes=11), force_same=True)
        self.assertTrue(observed[course]["unfinished"])
        self.assertEqual(len(self.review_messages()), 1)
        self.assertFalse(self.provider.errors or self.provider.moves)

    @unittest.skipUnless(SOURCE, "需要固定 OpenMausBot 源码和依赖")
    def test_standard_profile_keeps_data_and_streams_on_openmausbot(self):
        self.setup_profile("base")
        doc = self.ingest("条件概率.pptx", deck(baseline.CONDITION_SLIDES))
        course = self.enroll("概率论", doc)
        confirmed = self.call("approve", id=self.call("get")["proposal"]["id"])
        self.api._settings.update({"provider": "deepseek", "enabled": True, "apiKey": "fixture-standard"})
        key_file = self.profile_dir / "model-settings.json"
        protected_key = key_file.read_bytes()
        self.api._bots.close()

        with patch("desktop.HOME", self.profile_dir), patch("maus_worker.installed_source", return_value=SOURCE):
            self.api = Desktop(self.profile_dir)
        self.addCleanup(self.api._bots.close)
        self.api._school.simulated_time = NOW
        self.api._connection = replace(self.api._connection, endpoint=self.provider.endpoint)
        self.assertIsInstance(self.api._bots.learning_runtime, OpenMausWorker)
        self.assertTrue(self.api._school.review)
        self.assertEqual(self.room(course)["ids"], [doc["id"]])
        self.assertEqual(self.call("get")["version"], confirmed["version"])
        self.assertEqual(key_file.read_bytes(), protected_key)

        marker = "模拟服务正在整理公开步骤。"
        steps = ["查看学习目标", "概括剩余任务"]
        sent = Event()
        release = Event()

        def opening(body):
            self.assertEqual(body["thinking"], {"type": "enabled"})
            plan = tool_call("plan_work", approach="先核对进度。", steps=steps)(body)
            return baseline.SplitReply(marker, plan, release, "reasoning_content", first_chunk_sent=sent)

        def continuation(body):
            tool_message = next(row for row in body["messages"] if row.get("tool_calls"))
            self.assertEqual(tool_message["reasoning_content"], marker)
            return "先核对你的学习目标，再看看接下来该复习什么。"

        self.provider.extend(opening, continuation)
        self.api._bots.warmup()
        turn = uuid4().hex
        with ThreadPoolExecutor(1) as pool:
            reply = pool.submit(self.call, "chat", text="帮我梳理一下我的学习进度。", clientTurn=turn)
            try:
                self.assertTrue(sent.wait(30), self.provider.errors)
                deadline = monotonic() + 6
                while monotonic() < deadline:
                    activity = self.call("teacherActivity", clientTurn=turn)
                    if any(row.get("reasoning") == marker for row in activity.get("timeline", [])):
                        self.assertEqual(activity["text"], "")
                        break
                    sleep(0.03)
                else:
                    self.fail("没有看到模型服务发出的第一段思考内容")
            finally:
                release.set()
            state = reply.result(timeout=25)
        timeline = state["rooms"]["home"]["messages"][-1]["timeline"]
        self.assertTrue(any(row.get("reasoning") == marker for row in timeline))
        self.assertTrue(any(row.get("steps") == steps and row["status"] == "done" for row in timeline))
        self.assertEqual(key_file.read_bytes(), protected_key)
        self.assertFalse(self.provider.errors or self.provider.moves)

    @unittest.skipUnless(SOURCE, "需要固定 OpenMausBot 源码和依赖")
    def test_candidate_distinguishes_start_from_attached_page(self):
        self.setup_profile("maus")
        doc = self.ingest("课件.pptx", deck(baseline.CONDITION_SLIDES))
        course = self.enroll("概率", doc)
        self.call("approve", id=self.call("get")["proposal"]["id"])
        self.provider.extend("## 分母的含义\n\n先看题目给出的条件。")
        self.call("lesson", course)
        start = request_lesson(self.provider.requests[-1])
        self.assertFalse(start["本轮引用课件页"])
        self.assertFalse(start["学生输入"])
        self.assertFalse(self.saved()["rooms"][course]["bot"]["history"][-1]["question"])
        self.provider.extend("## 课件问题\n\n先看第一行。")
        self.call("chat", course, text="这页讲什么？", readingPage={"doc":doc["id"], "page":1})
        self.assertTrue(request_lesson(self.provider.requests[-1])["本轮引用课件页"])
        self.ask(course, "再讲一次")
        self.assertFalse(request_lesson(self.provider.requests[-1])["本轮引用课件页"])
        self.assertFalse(self.provider.errors or self.provider.moves)

    @unittest.skipUnless(SOURCE, "需要固定 OpenMausBot 源码和依赖")
    def test_candidate_learning_loop(self):
        self.setup_profile("maus")
        output = OUTPUT / "learning-loop"
        output.mkdir(parents=True, exist_ok=True)
        stages = {}
        cold_start = monotonic()
        doc = self.ingest("推断与分母.pptx", deck(baseline.CONDITION_SLIDES))
        probability = self.enroll("条件与推断",doc,exam="2028-01-05T18:12",wrong_order=True)
        stages["class_and_preparation_seconds"] = round(monotonic() - cold_start, 3)
        runtime = self.api._bots.learning_runtime
        prob_bot = runtime.bot_by_room[probability]
        self.assertEqual(prob_bot, runtime.bot_by_room[probability])
        self.assertIsNone(runtime._request("GET", f"/api/threads/{runtime.thread_by_room[probability]}/messages", allowed=(404,)))
        self.assertTrue(any("请先调用 build_learning_profile" in str(body.get("messages")) for body in self.provider.requests))
        paper = self.ingest("抽样论文.pdf", tiny_pdf(), "overview")
        reading = self.enroll("抽样论文", paper)
        self.assertNotEqual(prob_bot, runtime.bot_by_room[reading])
        self.assertFalse(self.call("get")["plan"])
        initial = self.call("draft",minutes=40,start="19:00")["proposal"]
        approved = self.call("approve", id=initial["id"])
        schedule, version = approved["plan"], approved["version"]
        self.assertTrue(schedule)
        self.assertEqual(self.context(reading)["intent"]["preset"],"overview")
        self.ask(reading, "我理解这份材料是在说明抽样方差。")
        reader_anchor = self.room(reading)["position"]
        self.set_intent(reading, "session", text="准备 AI 产品面试，说明原理和取舍")
        self.ask(reading, "现在怎么介绍方差的意义？")
        self.assertEqual(self.room(reading)["position"], reader_anchor)
        self.assertIn("准备 AI 产品面试",request_lesson(self.provider.requests[-1])["学习依据"]["intent"]["text"])
        self.set_intent(reading, "restore")
        self.assertEqual(self.call("get")["plan"],schedule)
        wrong = self.grade(probability, "wrong")
        self.api._school.simulated_time = NOW + timedelta(minutes=6)
        self.ask(probability, "我可能把所有样本都当成分母了。")
        self.api._school.simulated_time = NOW + timedelta(minutes=10)
        before=len(self.provider.requests)
        self.assertFalse(self.api._bots.review()[0])
        self.assertEqual(len(self.provider.requests), before)
        observed, _, duration = self.review(probability, NOW + timedelta(minutes=16), force_same=True)
        recent_review=self.provider.requests[-3:]
        self.assertNotIn("我可能把所有样本都当成分母了。",json.dumps(recent_review,ensure_ascii=False))
        messages = self.review_messages()
        self.assertEqual(len(messages), 1, (observed, self.saved().get("learningReview")))
        recommendation = messages[0]
        target = self.call("reviewTarget", id=recommendation["studyReview"]["id"])
        self.assertEqual(target["course"], probability)
        self.assertEqual((target["doc"],target["page"]), (doc["id"],wrong["page"]))
        pending = self.call("get")
        self.assertEqual(pending["plan"], schedule)
        self.assertEqual(pending["version"], version)
        draft = pending["proposal"]
        if draft:
            self.call("reject", id=draft["id"])
        self.assertEqual(self.call("get")["plan"], schedule)
        stages["first_review"] = {"candidate_seconds":round(duration,3),"courses":list(observed),
            "status":wrong["status"], "visible":recommendation["text"], "opened":target,
            "confirmed_plan_version":version,"draft":bool(draft),"bot_ids":dict(runtime.bot_by_room)}
        evaluation = self.enroll("分类评测", self.ingest("查准率.pptx", deck(baseline.EVALUATION_SLIDES)))
        def compare(body):
            experience=request_lesson(body)["学习依据"]["related_experience"]
            return baseline.FULL_REPLY if experience else baseline.INTRO_REPLY
        weak = self.ask(evaluation, baseline.QUESTION, compare)
        self.assertIn(baseline.INTRO_REPLY, weak["messages"][-1]["text"])
        self.api._school.simulated_time = NOW + timedelta(minutes=20)
        right = self.grade(probability, "independent", index=1)
        self.assertEqual(self.review_messages(), [])
        strong = self.ask(evaluation, baseline.QUESTION, compare)
        self.assertIn(baseline.FULL_REPLY, strong["messages"][-1]["text"])
        self.assertFalse(strong["proof"])
        self.assertNotIn(baseline.PRIVATE_MARKER, json.dumps(self.provider.requests[-1], ensure_ascii=False))
        self.api._school.simulated_time = NOW + timedelta(minutes=45)
        at = len(self.provider.requests)
        self.assertFalse(self.api._bots.review()[0])
        self.assertEqual(len(self.provider.requests), at)
        observed, _, _ = self.review(probability, NOW + timedelta(minutes=46), force_same=True)
        self.assertFalse(observed[probability]["unfinished"])
        self.assertEqual(self.review_messages(), [])
        stages["independent_answer"] = {"status":right["status"],"visible_reminders":0,
                                         "cross_course_reply":strong["messages"][-1]["text"]}
        self.call("setLearningSharing", probability, doc=doc["id"], enabled=False)
        restored = self.ask(evaluation, baseline.QUESTION, compare)
        self.assertIn(baseline.INTRO_REPLY, restored["messages"][-1]["text"])
        stages["review_history"] = self.saved()["learningReview"]["history"]
        # Restore the old engine against the synthetic candidate profile.
        latest = self.call("get",probability)
        before_log = self.room(probability)["proof"]
        before_messages = self.room(probability)["messages"]
        inputs = []
        for body in self.provider.requests:
            for row in body["messages"]:
                if row.get("role")=="tool":
                    inputs.append(row.get("tool_call_id"))
        child = runtime.process
        self.reopen("base", NOW + timedelta(minutes=47))
        self.assertIsNotNone(child.poll())
        self.assertEqual(self.call("get",probability)["version"],latest["version"])
        self.assertEqual(self.call("get",probability)["plan"],latest["plan"])
        self.assertEqual(self.room(probability)["proof"],before_log)
        self.assertEqual(self.room(probability)["messages"],before_messages)
        self.assertEqual(self.room(reading)["position"],reader_anchor)
        self.assertFalse(self.provider.errors or self.provider.moves)
        stages["rollback"] = {"pid_exited":True, "proof_count":len(before_log), "plan_version":latest["version"]}
        stages["tool_call_ids"] = list(dict.fromkeys(ident for ident in inputs if ident))
        (output/"report.json").write_text(json.dumps(stages,ensure_ascii=False,indent=2),encoding="utf8")

    @unittest.skipUnless(SOURCE, "需要固定 OpenMausBot 源码和依赖")
    def test_candidate_handoff_and_review_claim_correction(self):
        self.setup_profile("maus")
        course=self.enroll("概率推断",self.ingest("条件与分组.pptx",deck(baseline.CONDITION_SLIDES)))
        runtime=self.api._bots.learning_runtime
        dot=runtime.bot_by_room[course]
        self.provider.extend(tool_call("ask_subject",course=course,reason="续学"),"我请课程 Dot 接着帮你学习。")
        self.call("chat",text="请这个课程 Dot 跟进。")
        inbox=self.saved()["botInbox"]
        self.assertEqual([(j["from"],j["k"]) for j in inbox],[("home",course)])
        self.provider.extend("下次从同一张表重新看条件概率。")
        self.api._bots.tick()
        self.assertFalse(self.saved()["botInbox"])
        self.assertIn("重新看条件概率",self.room(course)["messages"][-1]["text"])
        self.assertNotEqual(runtime.bot_by_room["home"],dot)
        self.grade(course,"wrong")

        def remember(body):
            public=next(row for row in find_courses(body["messages"]) if row["course"]==course)
            observation=public["observations"][0]
            self.assertEqual(observation["status"],"需复测")
            return tool_call("propose_learning_claim",course=course,ref=observation["ref"],
                             text="分母的条件还需要再核对。")(body)

        self.api._school.simulated_time=NOW+timedelta(minutes=11)
        self.provider.extend(tool_call("review_evidence"),remember,
                             tool_call("background_progress",course=course,minutes=15,purpose="核对这个薄弱点"),
                             "已登记需要复查的理解。")
        self.assertTrue(self.api._bots.review()[0])
        claim=self.context(course)["claims"][0]
        self.assertEqual(claim["state"],"active")
        self.assertEqual(claim["basis"],"需复测")
        state=self.saved()["learningReview"]
        self.assertIn(course,state["checks"])
        self.assertEqual(self.review_messages(),[])
        self.call("correctLearningClaim",course,id=claim["id"],revision=claim["revision"],
                  action="edit",text="我只是在对比两种分母。")
        self.api._school.simulated_time=NOW+timedelta(minutes=26)
        before=len(self.provider.requests)
        self.call("mute",course)
        self.assertFalse(self.api._bots.review()[0])
        self.assertEqual(len(self.provider.requests),before)
        self.call("mute",course)
        self.reopen(now=NOW+timedelta(minutes=27))
        self.assertTrue(any(item["state"]=="corrected" for item in self.context(course)["claims"]))
        self.ask(course,"请说说分母在这页里表示什么？")
        actual=request_lesson(self.provider.requests[-1])["学习依据"]
        self.assertEqual(actual["active_claims"],[])
        self.assertEqual(actual["learner_corrections"][0]["text"],"我只是在对比两种分母。")
        self.assertEqual(self.api._bots.learning_runtime.bot_by_room[course],dot)
        self.assertFalse(self.provider.errors or self.provider.moves)

    @unittest.skipUnless(SOURCE, "需要固定 OpenMausBot 源码和依赖")
    def test_candidate_time_and_resume_recovery(self):
        self.setup_profile("maus")
        a=self.enroll("条件概率",self.ingest("条件概率.pptx",deck(baseline.CONDITION_SLIDES)))
        b=self.enroll("另一门课",self.ingest("评测.pptx",deck(baseline.EVALUATION_SLIDES)))
        def dates(soon):
            for course in (a,b):
                self.call("course",course,exam=("2028-01-05T12:00" if course==soon else "2028-01-06T12:00"),
                          due="",scope="")
            proposal=self.call("draft",today=40,minutes=40,start="19:00")["proposal"]
            # Projection keeps the previously confirmed schedule separate.
            self.assertFalse(self.call("get")["plan"])
            self.assertEqual(proposal["plan"][0]["k"],soon)
            self.assertLessEqual(sum(row["minutes"] for row in proposal["plan"]
                                     if row["start"].startswith("2028-01-04")),40)
        dates(a)
        dates(b)
        wait=NOW+timedelta(minutes=12)
        self.api._school.simulated_time=wait
        first=self.api._school.call("_reviewBegin")
        self.assertTrue(first)
        self.reopen(now=wait+timedelta(minutes=31))
        second=self.api._school.call("_reviewBegin")
        self.assertNotEqual(first["id"],second["id"])
        self.assertEqual(first["consume"].keys(),second["consume"].keys())
        self.assertIsNone(self.api._school.call("_reviewFinish",{"ticket":first,"outcome":None}))
        self.assertEqual(self.saved()["learningReview"]["active"]["id"],second["id"])
        self.api._school.call("_reviewFinish",{"ticket":second,"outcome":None})
        pending=self.saved()["learningReview"]["pending"][b]
        self.assertEqual(pending["attempts"],1)
        self.assertGreater(pending["retryAt"],(wait+timedelta(minutes=31)).timestamp())
        self.assertFalse(self.provider.errors or self.provider.moves)

    @unittest.skipUnless(SOURCE, "需要固定 OpenMausBot 源码和依赖")
    def test_candidate_parallel_streams(self):
        self.setup_profile("maus")
        runtime = self.api._bots.learning_runtime
        proceeds = Event()
        entered = Event()
        first = Event()
        output = []
        def for_a(body):
            self.assertIn("课程自己的材料 A", str(body["messages"]))
            self.assertNotIn("课程自己的材料 B", str(body["messages"]))
            entered.set()
            return baseline.SplitReply("第一段。", "第二段。", proceeds)
        b_entered = Event()
        def for_b(body):
            self.assertIn("课程自己的材料 B", str(body["messages"]))
            self.assertNotIn("课程自己的材料 A", str(body["messages"]))
            b_entered.set()
            return "另一课程完成。"
        self.provider.extend(for_a,for_b)
        def ask(course, text, cb=None):
            context=dict(session=course,prompt="帮助当前课程。",lesson={"材料":text},
                         history=[],actions={},skills={},supplement={})
            return runtime.ask(self.api._connection, context, delta=cb)
        def stream(chunk, replace_reply):
            output.append((chunk,replace_reply))
            if "第一段" in chunk and not replace_reply:
                first.set()
        with ThreadPoolExecutor(2) as workers:
            a=workers.submit(ask,"parallel-a","课程自己的材料 A",stream)
            try:
                self.assertTrue(entered.wait(35))
                self.assertTrue(first.wait(4), output)
                b=workers.submit(ask,"parallel-b","课程自己的材料 B")
                if not b_entered.wait(5):
                    if b.done():
                        b.result()
                    self.fail(str(self.provider.errors))
                self.assertNotEqual(runtime.bot_by_room["parallel-a"],runtime.bot_by_room["parallel-b"])
            finally:
                proceeds.set()
            self.assertIn("第二段",a.result(timeout=12)["reply"])
            self.assertEqual(b.result(timeout=12)["reply"],"另一课程完成。")
        self.assertFalse(self.provider.errors or self.provider.moves)

    @unittest.skipUnless(SOURCE, "需要固定 OpenMausBot 源码和依赖")
    def test_candidate_isolation_and_recovery(self):
        self.setup_profile("maus")
        before=len(self.provider.requests)
        for hour in range(25):
            self.api._school.simulated_time=NOW+timedelta(hours=hour)
            self.assertIsNone(self.api._bots.tick())
        self.assertEqual(len(self.provider.requests),before)
        self.api._school.simulated_time=NOW
        doc=self.ingest("条件概率.pptx",deck(baseline.CONDITION_SLIDES))
        a=self.enroll("条件概率",doc)
        b=self.enroll("分类评测",self.ingest("查准率.pptx",deck(baseline.EVALUATION_SLIDES)))
        runtime=self.api._bots.learning_runtime
        bots={key:runtime.bot_by_room[key] for key in (a,b)}
        self.assertNotEqual(bots[a],bots[b])
        dup=self.api.desk("enroll",dict(k=a,name="条件概率",ids=[doc["id"]],quick=True,cloud=True,
                                      modelRevision=self.api.model_status()["revision"]))
        self.assertIn("error",dup)
        self.assertEqual(self.room(a)["ids"],[doc["id"]])
        extra=self.ingest("补充讲义.pdf",tiny_pdf(),"overview")
        self.assertEqual(self.enroll("条件概率",extra,existing=a),a)
        self.assertEqual(self.room(a)["ids"],[doc["id"],extra["id"]])
        for course in (a,b):
            self.call("identity",course,nickname="学习搭档")
        self.ask(b,"这句跨课私聊标记只保留在当前课。")
        self.reopen()

        def denied(body):
            results=[json.loads(row["content"]) for row in body["messages"] if row.get("role")=="tool"]
            self.assertTrue(results and not results[-1]["ok"])
            self.assertIn("(course)",results[-1]["result"])
            self.assertNotIn("跨课私聊标记",str(body["messages"]))
            return tool_call("remember_focus",note="本课下次先复习条件对应的一组样本。")(body)

        def finish(body):
            result=next(row for row in reversed(body["messages"]) if row.get("role")=="tool")
            self.assertTrue(json.loads(result["content"])["ok"])
            return "先把满足给定条件的对象圈出来，再从这一组里数出同时满足目标的人数。材料第 1 页说明了这个比例的定义。"

        self.provider.extend(tool_call("remember_focus",note="本轮便签不能跨课。",course=b),denied,finish)
        self.call("chat",a,text="请阅读本课材料，说明它的核心目的。")
        self.assertEqual(self.saved()["rooms"][a]["bot"]["note"],"本课下次先复习条件对应的一组样本。")
        self.assertFalse(self.saved()["rooms"][b]["bot"].get("note"))
        self.assertEqual(self.api._bots.learning_runtime.bot_by_room[a],bots[a])

        def stream(stage):
            turn=uuid4().hex
            proceed=Event()
            def response(_):
                return baseline.SplitReply("尚未完成的讲解。",None if stage=="disconnect" else "过时的结论。",proceed)
            self.provider.extend(response)
            with ThreadPoolExecutor(1) as executor:
                future=executor.submit(self.api.desk,"chat",dict(k=a,text="解释这页的核心目的",clientTurn=turn))
                try:
                    until=monotonic()+7
                    while monotonic()<until and "尚未完成" not in self.api._bots.activity_for(a,turn)["text"]:
                        if future.done():
                            self.fail(future.result())
                        sleep(0.04)
                    self.assertIn("尚未完成",self.api._bots.activity_for(a,turn)["text"])
                    if stage=="delete":
                        self.call("deleteCourse",a)
                    elif stage=="stop":
                        self.assertTrue(self.call("stopTeacher",a,clientTurn=turn)["stopped"])
                finally:
                    proceed.set()
                return future.result(timeout=12)

        state=self.room(a)
        self.assertTrue(stream("stop").get("interrupted"))
        self.assertIn("中途断开",stream("disconnect").get("error",""))
        self.assertEqual(self.room(a)["messages"],state["messages"])
        self.assertIn("error",stream("delete"))
        self.assertNotIn(a,self.saved()["rooms"])
        self.assertNotIn(a,self.saved()["learningReview"]["pending"])
        reply=self.ask(b,"继续讲分类评测。")
        self.assertTrue(reply["messages"][-1].get("botReply"))
        self.assertEqual(self.api._bots.learning_runtime.bot_by_room[b],bots[b])
        self.assertFalse(self.provider.errors or self.provider.moves)

    @unittest.skipUnless(SOURCE, "需要固定 OpenMausBot 源码和依赖")
    def test_candidate_review_on_a_different_topic(self):
        self.setup_profile("maus")
        start=NOW+timedelta(days=3,hours=-5)
        self.api._school.simulated_time=start
        doc=self.ingest("样本方差.pptx",deck([
            ("无偏样本方差 Unbiased sample variance", "计算无偏样本方差时，离均差平方和需要除以样本数减一。"),
        ]))
        course=self.enroll("统计量",doc)
        wrong=self.grade(course,"wrong",topic="variance")
        rationale="你现在需要用新样本验证无偏估计的分母。"
        seen,_,_=self.review(course,start+timedelta(minutes=10),reason=rationale)
        self.assertTrue(seen[course]["unfinished"])
        self.assertIn(rationale,self.review_messages()[0]["text"])
        self.assertEqual(self.review_messages()[0]["studyReview"]["basis"]["proofId"],wrong["id"])
        self.api._school.simulated_time=start+timedelta(minutes=12)
        self.grade(course,"independent",index=1,topic="variance")
        seen,_,_=self.review(course,start+timedelta(minutes=40),force_same=True,reason=rationale)
        self.assertFalse(seen[course]["unfinished"])
        self.assertEqual(self.review_messages(),[])
        self.assertFalse(self.provider.errors or self.provider.moves)

    @unittest.skipUnless(SOURCE, "需要固定 OpenMausBot 源码和依赖")
    def test_compare_three_warm_learning_turns(self):
        self.setup_profile("maus")
        context={
            "session":"study-comparison", "prompt":"按工具依据解释当前概念。",
            "lesson":{"材料":"已知条件决定样本空间。"},
            "history":[], "actions":{}, "skills":{},
            "supplement":{"knowledge_network":{"概念":"条件概率","先修":["样本空间"]}},
        }
        reports={}
        for name,worker in (("pi",self.api._bots.worker),("openmausbot",self.api._bots.learning_runtime)):
            rounds=[]
            for index in range(4):
                self.provider.extend(tool_call("read_study_context",section="knowledge_network"),"先确认哪些样本满足条件。")
                start=monotonic()
                first=[]
                def delta(text, replace):
                    if text and not first:
                        first.append(monotonic()-start)
                result=worker.ask(self.api._connection,context,delta=delta)
                self.assertEqual(result["reply"],"先确认哪些样本满足条件。")
                self.assertEqual(result["calls"],2)
                self.assertTrue(first)
                rounds.append({"startup":"cold" if index==0 else "warm","first_seconds":round(first[0],3),
                               "total_seconds":round(monotonic()-start,3),"requests":result["calls"]})
            reports[name]=rounds
        OUTPUT.mkdir(parents=True,exist_ok=True)
        (OUTPUT/"timings.json").write_text(json.dumps(reports,indent=2),encoding="utf8")
        self.assertFalse(self.provider.errors or self.provider.moves)
