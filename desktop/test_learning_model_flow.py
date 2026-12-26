"""Exercise shared learning through normal desktop APIs and real OpenMausBot.

The HTTP service is a deterministic loopback fixture. It demonstrates the data
and control flow. Its replies do not measure the behavior of a production model.
"""
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, suppress
from copy import deepcopy
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import base64
import json
from pathlib import Path
import os
import re
import sqlite3
from tempfile import TemporaryDirectory
from threading import Event, Lock, Thread
import time
import unittest
from unittest.mock import patch

import app
from builder_fixture import respond
from desktop import Desktop
from drills import build_v1
from model_settings import ModelSettings
from maus_worker import installed_source
from sample_course import deck


NOW = datetime(2028, 1, 4, 12)
PRIVATE_MARKER = "仅统计课 · 私人标记"
QUESTION = "给我讲讲查准率"
CONDITION_SLIDES = [
    ("条件概率 Conditional Probability", f"已知条件限定样本空间，分母取满足条件的人数。{PRIVATE_MARKER}"),
]
EVALUATION_SLIDES = [
    ("查准率 Precision", "用混淆矩阵比较 Precision 与 Recall。查准率等于真阳性数除以全部预测阳性数。"),
]
PAPER_SLIDES = [
    ("潜扩散 Latent Diffusion", "在编码器的潜空间中迭代去噪。需要比较计算量、画质与实际延迟。"),
]
PREPARATION_ACTIONS = (
    "review_materials", "build_knowledge_graph", "build_learning_profile", "draft_learning_plan",
)
FULL_REPLY = "从已经判为正例的一组开始：这一组有多少条，哪几条是真的正例？"
INTRO_REPLY = "先画一张四格混淆矩阵，区分模型预测与人工核对的结果。"
SOURCE = os.getenv("MENTOR_OMB_SOURCE")
if not SOURCE:
    with suppress(ValueError):
        SOURCE = installed_source()


def tool(name, **arguments):
    return name, arguments


def short_tool_name(name):
    return re.sub(r"^lesson_[a-f0-9]{12}_", "", name)


def lesson(body):
    """Find the latest structured teaching packet before any tool continuation."""
    for row in reversed(body["messages"]):
        if row["role"] != "user":
            continue
        content = row["content"]
        if isinstance(content, list):
            content = "".join(part["text"] for part in content if part.get("type") == "text")
        try:
            packet = json.loads(content)
        except (TypeError, ValueError):
            continue
        if isinstance(packet, dict):
            if isinstance(packet.get("本轮任务"), dict):
                return dict(packet["本轮任务"], 近期对话=packet.get("近期对话", []))
            return packet
    return {}


def model_evidence(body):
    return lesson(body).get("学习依据", {})


def active_learning(scope):
    return scope.get("claims", scope.get("active_claims", []))


@dataclass
class SplitReply:
    first: str
    last: str | tuple
    proceed: Event
    field: str = "content"
    first_chunk_sent: Event | None = None


class FixtureProvider:
    """Script OpenAI-compatible SSE responses while capturing requests from OpenMausBot."""

    def __init__(self):
        self.moves = deque()
        self.requests = []
        self.wire_requests = []
        self.errors = []
        self.lock = Lock()
        fixture = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                try:
                    self.reply()
                except (BrokenPipeError, ConnectionResetError):
                    # A correct stale-stream cancellation can close the connection.
                    pass
                except Exception as exc:
                    with fixture.lock:
                        fixture.errors.append(str(exc))
                    if not getattr(self, "sent_response", False):
                        self.send_error(500)

            def reply(self):
                wire = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                body = deepcopy(wire)

                names = {}
                for item in body.get("tools", []):
                    actual = item["function"]["name"]
                    name = short_tool_name(actual)
                    names[name] = actual
                    item["function"]["name"] = name
                for message in body.get("messages", []):
                    for call in message.get("tool_calls", []):
                        function = call["function"]
                        function["name"] = short_tool_name(function["name"])
                with fixture.lock:
                    fixture.wire_requests.append(wire)
                    fixture.requests.append(body)
                    index = len(fixture.requests)
                    if not fixture.moves:
                        raise AssertionError("Unexpected model request")
                    move = fixture.moves.popleft()
                if callable(move):
                    move = move(body)
                split = move if isinstance(move, SplitReply) else None
                final = split.last if split else move
                action = final if isinstance(final, tuple) else None
                reason = "tool_calls" if action else "stop"
                if action:
                    name, args = action
                    if name not in names:
                        raise AssertionError(f"Expected {name}, got {list(names)}")
                    delta = {"role": "assistant", "tool_calls": [{
                        "index": 0,
                        "id": f"call_goal_{index}",
                        "type": "function",
                        "function": {"name": names[name], "arguments": json.dumps(args)},
                    }]}
                else:
                    delta = {"role": "assistant", "content": final}
                chunk = {"id": f"goal_{index}", "object": "chat.completion.chunk", "created": 1,
                         "model": "deepseek-flash",
                         "choices": [{"index": 0, "delta": delta, "finish_reason": reason}]}
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                self.sent_response = True
                if split:
                    partial = {**chunk, "choices": [{"index": 0, "finish_reason": None,
                               "delta": {"role": "assistant", split.field: split.first}}]}
                    self.wfile.write(("data: " + json.dumps(partial) + "\n\n").encode())
                    self.wfile.flush()
                    if split.first_chunk_sent is not None:
                        split.first_chunk_sent.set()
                    if not split.proceed.wait(8):
                        raise AssertionError("No reply from the second-window test")
                    if split.last is None:
                        return
                self.wfile.write(("data: " + json.dumps(chunk) + "\n\ndata: [DONE]\n\n").encode())

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.endpoint = f"http://127.0.0.1:{self.server.server_port}/v1/chat/completions"

    def extend(self, *moves):
        with self.lock:
            self.moves.extend(moves)

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)


@unittest.skipUnless(SOURCE, "OpenMausBot runtime unavailable")
class LearningModelFlow(unittest.TestCase):
    def setUp(self):
        self.profile_dir = Path(self.enterContext(TemporaryDirectory(prefix="mentor-ontology-")))
        self.enterContext(patch.object(
            app, "ModelSettings", partial(ModelSettings, environ={"DSKEY": "fixture-learning-model"})))
        self.enterContext(patch("app.infer", side_effect=lambda _connection, payload: respond(payload)))
        self.provider = FixtureProvider()
        self.addCleanup(self.provider.close)
        self.reopen()

    def tearDown(self):
        self.assertFalse(self.provider.errors)
        self.assertFalse(self.provider.moves, "Scripted model requests were not all exercised")

    def reopen(self):
        if hasattr(self, "api"):
            self.api._bots.close()
        self.api = Desktop(self.profile_dir)
        self.api._bots.worker.source = Path(SOURCE).resolve()
        self.api._school.simulated_time = NOW
        self.api._connection = replace(self.api._connection, endpoint=self.provider.endpoint)
        self.addCleanup(self.api._bots.close)

    def call(self, op, k="home", **kwargs):
        result = self.api.desk(op, {"k": k, **kwargs})
        self.assertIsInstance(result, dict)
        self.assertNotIn("error", result)
        return result

    def room(self, key):
        return self.call("get", key)["rooms"][key]

    def ingest(self, name, material, *, goal="points", goal_detail=""):
        raw = material if isinstance(material, bytes) else deck(material)
        data = base64.b64encode(raw).decode("ascii")
        chunk = self.api.library("chunk", dict(segment=data, first=True))
        self.assertNotIn("error", chunk)
        upload = self.api.library("import", dict(name=name + ".pptx",
            opts=dict(goal=goal, goal_detail=goal_detail, minutes=30, start=NOW.date().isoformat())))
        self.assertNotIn("error", upload)
        return upload["value"]

    def enroll(self, name, material, *, share=True, goal="points", learning_goal=None):
        detail = learning_goal["detail"] if learning_goal else ""
        doc = self.ingest(name, material, goal=goal, goal_detail=detail)
        self.provider.extend(*(tool(op) for op in PREPARATION_ACTIONS), "可以从这个案例开始。")
        with patch("desktop.spawn") as spawn:
            state = self.call("enroll", name=name, ids=[doc["id"]], quick=True, cloud=True,
                              modelRevision=self.api.model_status()["revision"],
                              shareLearningEvidence=share,
                              **({"learningGoal":learning_goal} if learning_goal else {}))
        spawn.assert_called_once()
        launch, *args = spawn.call_args.args
        launch(*args)
        key = state["selected"]
        room = self.room(key)
        self.assertEqual(room["preparation"]["phase"], "ready", room["preparation"])
        self.assertEqual(room["outline"]["mode"], "wiki")
        return key, doc

    def grade(self, course, result, index=0, topic="conditional"):
        self.provider.extend(tool("start_practice"), "请先独立算一次。")
        opened = self.call("chat", course, text="可以出一道题让我试试吗？")
        quiz = opened["rooms"][course]["quiz"]
        self.assertIsNotNone(quiz)
        prompt, correct, wrong = build_v1(topic, index)
        self.assertEqual(quiz["q"], prompt)
        if result == "assisted":
            self.provider.extend("题目中的已知条件把我们限制在哪一组？")
            self.call("hint", course, id=quiz["id"])
        self.provider.extend("可以再核对分母代表的那组对象。")
        room = self.call("answer", course, id=quiz["id"],
                         typed=str(wrong if result == "wrong" else correct))["rooms"][course]
        self.assertEqual(room["proof"][-1]["status"], {
            "wrong": "需复测", "assisted": "辅助完成", "independent": "独立通过",
        }[result])
        self.assertFalse(room["proof"][-1]["special"])
        return room["proof"][-1]

    def ask_precision(self, target):
        before = len(self.provider.requests)
        self.provider.extend(lambda body: FULL_REPLY if model_evidence(body).get("related_experience")
                             else INTRO_REPLY)
        state = self.call("chat", target, text=QUESTION)
        self.assertEqual(len(self.provider.requests), before + 1)
        request = self.provider.requests[-1]
        self.assertEqual(lesson(request)["学生输入"], QUESTION)
        room = state["rooms"][target]
        self.assertFalse(room["proof"])
        self.assertTrue(room["messages"][-1]["botReply"])
        self.assertNotIn(PRIVATE_MARKER, json.dumps(request, ensure_ascii=False))
        return model_evidence(request), room["messages"][-1]["text"]

    def test_same_question_with_and_without_cross_course_context(self):
        """Compare against the escape hatch while keeping prior grading intact."""
        source, _ = self.enroll("概率课", CONDITION_SLIDES)
        proof = self.grade(source, "independent")
        self.reopen()
        self.assertEqual(self.room(source)["proof"][-1], proof)
        target, _ = self.enroll("模型评测", EVALUATION_SLIDES)
        evidence, reply = self.ask_precision(target)
        self.assertTrue(evidence["related_experience"])
        self.assertIn(FULL_REPLY, reply)
        with patch.dict("os.environ", {"MENTOR_CROSS_COURSE": "0"}):
            control, reply = self.ask_precision(target)
        self.assertFalse(control["related_experience"])
        self.assertIn(INTRO_REPLY, reply)
        self.assertEqual(self.room(source)["proof"][-1], proof)



    def test_four_histories_and_sharing_controls(self):
        for index, result in enumerate(("unknown", "wrong", "assisted", "independent")):
            with self.subTest(history=result):
                source, doc = self.enroll(f"概率课 {index}", [
                    (title, material + f"第 {index + 1} 讲。") for title, material in CONDITION_SLIDES
                ])
                target, _ = self.enroll(f"模型评测 {index}", [
                    (title, material + f"补充一个第 {index + 1} 组分类案例。") for title, material in EVALUATION_SLIDES
                ])
                if result != "unknown":
                    if index:
                        self.provider.extend(tool("start_practice"), "请先独立算一次。")
                        opened = self.call("chat", source, text="先看一道类似题。")
                        self.call("defer", source, id=opened["rooms"][source]["quiz"]["id"])
                        self.grade(source, result, index=1)
                    else:
                        self.grade(source, result)
                self.reopen()
                evidence, reply = self.ask_precision(target)
                self.assertIn("查准率", str(evidence["target"]))
                self.assertFalse(evidence["local_evidence"])
                self.assertTrue(evidence["unknowns"])
                if result == "independent":
                    self.assertIn("条件概率", str(evidence["related_experience"]))
                    self.assertIn(FULL_REPLY, reply)
                    self.assertNotIn(doc["id"], json.dumps(self.provider.requests[-1], ensure_ascii=False))
                    self.call("setLearningSharing", source, doc=doc["id"], enabled=False)
                    blocked, reply = self.ask_precision(target)
                    self.assertFalse(blocked["related_experience"])
                    self.assertIn(INTRO_REPLY, reply)
                    self.call("setLearningSharing", source, doc=doc["id"], enabled=True)
                    self.assertTrue(self.ask_precision(target)[0]["related_experience"])
                else:
                    self.assertFalse(evidence["related_experience"])
                    self.assertIn(INTRO_REPLY, reply)
                self.call("archive", source)
                self.call("archive", target)

    def test_filtered_or_removed_source_cannot_return_by_reimport(self):
        material = deck(CONDITION_SLIDES)
        source, doc = self.enroll("概率", material, share=False)
        target, _ = self.enroll("评测", EVALUATION_SLIDES)
        proof = self.grade(source, "independent")
        self.assertFalse(self.ask_precision(target)[0]["related_experience"])
        self.call("setLearningSharing", source, doc=doc["id"], enabled=True)
        self.assertTrue(self.ask_precision(target)[0]["related_experience"])
        self.call("course", source, exam="", due="", scope="", excluded=[doc["id"]])
        self.assertFalse(self.ask_precision(target)[0]["related_experience"])
        self.call("course", source, exam="", due="", scope="", excluded=[])
        latest = next(row for row in self.api.library("list", {})["value"] if row["id"] == doc["id"])
        paused = self.api.library("pause", dict(id=doc["id"], version=latest["version"]))
        self.assertNotIn("error", paused)
        self.assertFalse(self.ask_precision(target)[0]["related_experience"])
        paused_version = next(row for row in self.api.library("list", {})["value"]
                              if row["id"] == doc["id"])["version"]
        deleted = self.api.library("delete", dict(id=doc["id"], version=paused_version))
        self.assertNotIn("error", deleted)
        self.assertTrue(self.room(source)["proof"][-1]["detached"])
        replacement, same = self.enroll("重导的概率课", material)
        self.assertEqual(doc["id"], same["id"])
        self.assertNotEqual(source, replacement)
        self.reopen()
        self.assertFalse(self.ask_precision(target)[0]["related_experience"])
        self.assertEqual(self.room(source)["proof"][-1]["id"], proof["id"])
        self.assertFalse(self.room(replacement)["proof"])
        self.call("clear", source)
        self.assertFalse(self.room(source)["proof"])

    def test_other_subject_receives_own_related_capability(self):
        source, _ = self.enroll("负数大小练习", [
            ("负数比较", "数轴左侧的负数小于右侧的负数。"),
        ])
        target, _ = self.enroll("一维优化", [
            ("黄金分割法", "试探点的函数值可帮助确定单峰函数极小点在哪个区间。"),
        ])
        self.grade(source, "independent", topic="negative")
        room, context = self.teaching(target, "单峰函数为什么可以丢掉一侧区间？",
            "先比较两个试探点的函数值，再结合单峰性判断哪一侧能排除。")
        self.assertFalse(room["proof"])
        self.assertIn("区间", str(context["target"]))
        self.assertIn("负数", str(context["related_experience"]))
        self.assertNotIn("条件概率", str(context["related_experience"]))

    def test_preparation_tools_use_pending_graph_without_publishing_preview(self):
        source, _ = self.enroll("概率课", CONDITION_SLIDES)
        self.grade(source, "independent")
        doc = self.ingest("评测预习", EVALUATION_SLIDES)
        observed = {}

        def finish(body):
            with closing(sqlite3.connect(self.api._school.path)) as db:
                stored = json.loads(db.execute("SELECT body FROM school").fetchone()[0])
                observed["outline"] = stored["rooms"][target]["outline"]
                observed["proposal"] = stored["proposal"]
                observed["occurrences"] = db.execute("SELECT node,revision FROM lm_occurrence WHERE course=?",
                                                      (target,)).fetchall()
            observed["tools"] = [m for m in body["messages"] if m["role"] == "tool"]
            return "学完查准率后，可以试着解释其中的分母。"

        self.provider.extend(*(tool(op) for op in PREPARATION_ACTIONS), finish)
        with patch("desktop.spawn") as launch:
            state = self.call("enroll", name="评测预习", ids=[doc["id"]], quick=True, cloud=True,
                              modelRevision=self.api.model_status()["revision"],
                              shareLearningEvidence=True)
        target = state["selected"]
        local_outline = state["rooms"][target]["outline"]
        task, *args = launch.call_args.args
        task(*args)
        self.assertEqual(observed["outline"], local_outline)
        self.assertFalse(observed["proposal"])
        self.assertTrue(all(revision == local_outline["revision"] for _, revision in observed["occurrences"]))
        tools = json.dumps(observed["tools"], ensure_ascii=False)
        self.assertIn("related_experience", tools)
        self.assertIn("独立计算条件概率", tools)
        self.assertNotIn(PRIVATE_MARKER, tools)
        current = self.call("get", target)
        self.assertEqual(current["rooms"][target]["outline"]["mode"], "wiki")
        self.assertFalse(current["rooms"][target]["proof"])
        self.assertTrue(current["proposal"])
        self.assertFalse(current["plan"])

    def context(self, course):
        return self.call("learningContext", course)

    def set_intent(self, course, mode, text="", preset=""):
        before = self.context(course)["intent"]["revision"]
        result = self.call("setLearningIntent", course, mode=mode, text=text, preset=preset, revision=before)
        self.assertGreater(self.context(course)["intent"]["revision"], before)
        return result

    def teaching(self, course, question, *replies, **kwargs):
        self.provider.extend(*replies)
        result = self.call("chat", course, text=question, **kwargs)
        return result["rooms"][course], model_evidence(self.provider.requests[-1])

    def test_changing_goals_leaves_anchor_and_approved_schedule_intact(self):
        paper, doc = self.enroll("潜扩散论文", PAPER_SLIDES, goal="overview",
                                 learning_goal={"preset":"overview","detail":"只关心潜空间如何降低计算量"})
        actual_prep = " ".join(lesson(self.provider.requests[0])["学习目标"])
        self.assertIn("快速读懂",actual_prep)
        self.assertIn("只关心潜空间如何降低计算量",actual_prep)
        self.assertEqual("只关心潜空间如何降低计算量",self.api._library.get(doc["id"])["goal_detail"])
        self.assertEqual(self.context(paper)["intent"]["preset"],"overview")
        before_state = self.call("get", paper)
        proposal = before_state["proposal"]
        self.assertTrue(proposal["plan"])
        self.assertFalse(before_state["plan"])
        confirmed = self.call("approve", id=proposal["id"])
        schedule = confirmed["plan"]
        summary_text = "先弄清去噪发生在哪里，再理解为何这样做。"
        interview_text = "空间位置数少不等于端到端耗时成比例减少，要测量编码、解码及去噪。"
        question = "空间位置降到 1/64，能承诺服务快 64 倍吗？"
        self.set_intent(paper, "course", "了解论文思路")
        self.provider.extend("先看图像怎样被编码成更小的表示。")
        anchor = self.call("lesson", paper)["rooms"][paper]["position"]
        self.assertTrue(anchor)
        opened, overview = self.teaching(paper, question, summary_text)
        self.assertIn("了解论文思路", overview["intent"]["text"])
        self.assertIn(summary_text, opened["messages"][-1]["text"])
        self.assertEqual(opened["position"], anchor)
        self.set_intent(paper, "finish")
        self.assertTrue(self.context(paper)["intent"]["finished"])
        self.teaching(paper, "这次想准备产品面试，讨论耗时与画质。",
                      "我们围绕实际收益和画质做一次口头练习。")
        updated, interview = self.teaching(paper, question, interview_text)
        self.assertIn("准备产品面试", interview["intent"]["text"])
        self.assertIn(interview_text, updated["messages"][-1]["text"])
        self.assertEqual(updated["position"], anchor)
        self.assertFalse(updated["proof"])
        self.reopen()
        self.assertIn("准备产品面试", self.context(paper)["intent"]["text"])
        self.set_intent(paper, "restore")
        self.assertEqual(self.context(paper)["intent"]["text"], "了解论文思路")
        recent=self.set_intent(paper,"session",preset="exam")
        brief=recent["rooms"][paper]["goalBrief"]
        self.assertEqual(brief["text"],"考前复习")
        self.assertIn("复测",brief["strategy"])
        _,exam=self.teaching(paper,question,"先做一道题，区分画质和实际耗时。")
        self.assertEqual(exam["intent"]["preset"],"exam")
        after_state = self.call("get", paper)
        self.assertEqual(after_state["plan"], schedule)
        self.assertEqual(after_state["version"], confirmed["version"])

    def test_finishing_reading_changes_mentor_draft_and_keeps_approval_boundary(self):
        paper, _ = self.enroll("潜扩散论文", PAPER_SLIDES, goal="overview")
        evaluation, _ = self.enroll("分类模型评测", EVALUATION_SLIDES)
        old = self.call("get")["proposal"]
        self.assertTrue({paper, evaluation}.issubset({row["k"] for row in old["plan"]}))
        confirmed = self.call("approve", id=old["id"])
        self.set_intent(paper, "finish")
        self.provider.extend(tool("propose_plan", minutes=30), "先做还没验证的练习，等你确认时间。")
        self.api._bots.tick()
        updated = self.call("get")
        draft = updated["proposal"]
        self.assertIsNotNone(draft, updated["rooms"]["home"]["messages"][-1])
        self.assertNotIn(paper, {row["k"] for row in draft["plan"]})
        self.assertIn(evaluation, {row["k"] for row in draft["plan"]})
        gap_reports = lesson(self.provider.requests[-1])["学习主题"]
        self.assertTrue(any(row["目标缺口"]["intent"]["finished"] for row in gap_reports.values()))
        self.assertEqual(lesson(self.provider.requests[-1])["后台事件"]["原因"], "学习目标已变化")
        self.assertEqual(updated["plan"], confirmed["plan"])
        self.assertEqual(updated["version"], confirmed["version"])
        rejected = self.call("reject", id=draft["id"])
        self.assertEqual(rejected["plan"], confirmed["plan"])
        stale = self.api.desk("approve", dict(id=draft["id"]))
        self.assertIn("error", stale)
        self.set_intent(paper, "resume")
        fresh = self.call("draft", today=30)["proposal"]
        revised = self.call("approve", id=fresh["id"])
        self.assertEqual(revised["version"], confirmed["version"] + 1)
        self.assertIn("error", self.api.desk("approve", dict(id=fresh["id"])))

    def test_lost_index_rebuild_keeps_progress_and_user_corrections(self):
        source, _ = self.enroll("概率课", CONDITION_SLIDES)
        target, _ = self.enroll("模型评测", EVALUATION_SLIDES)
        claim = self.start_claim(target, statement="查准率看起来就像准确率。")
        self.call("correctLearningClaim", target, id=claim["id"], revision=claim["revision"],
                  action="edit", text="想比较查准率与准确率的含义。")
        self.set_intent(target, "course", "为评测课准备产品面试")
        proof = self.grade(source, "independent")
        self.provider.extend(tool("start_practice"), "试一道新的题。")
        started = self.call("chat", source, text="再来一道题。")
        quiz = started["rooms"][source]["quiz"]
        self.provider.extend("题目中的已知条件把我们限制在哪一组？")
        self.call("hint", source, id=quiz["id"])
        self.call("answerScratch", source, id=quiz["id"], revision=0, text="正在尝试")
        before = self.room(source)
        self.api._bots.close()
        db_path = self.profile_dir / "teaching-v2.sqlite3"
        self.assertEqual(db_path, self.api._school.path)
        with closing(sqlite3.connect(db_path)) as db, db:
            db.execute("DROP TABLE lm_observation")
        for _ in range(2):
            self.reopen()
            after = self.room(source)
            for field in ("position", "quiz", "proof", "skills"):
                self.assertEqual(before[field], after[field], field)
            self.assertEqual(after["proof"][-1], proof)
            user_view = self.context(target)
            self.assertEqual(user_view["intent"]["text"], "为评测课准备产品面试")
            self.assertTrue(any(row["state"] == "corrected" for row in active_learning(user_view)))
            self.assertTrue(self.ask_precision(target)[0]["related_experience"])
        with closing(sqlite3.connect(db_path)) as db:
            count = db.execute("SELECT count(*) FROM lm_observation WHERE event=?", (proof["id"],)).fetchone()[0]
        self.assertEqual(count, 1)

    def start_claim(self, room, statement="潜空间像把图片缩小。", *, follow_up=False):
        diagnosis = "可能把潜空间当成单纯的像素缩放"
        moves = [tool("propose_learning_claim", text=diagnosis, ref="u1")]
        if follow_up:
            moves.append(tool("schedule_followup", reason="未解卡点", after_minutes=1440))
        sent, _ = self.teaching(room, statement, *moves,
                               "你是在对比图像大小，还是想问去噪过程发生在哪里？")
        self.assertTrue(sent["messages"][-1]["learning"]["claims"])
        context = self.context(room)
        claim = next(row for row in active_learning(context) if row["text"] == diagnosis)
        self.assertEqual(claim["state"], "active")
        self.assertIn(statement, claim["basis"])
        self.assertFalse(sent["proof"])
        return claim

    def test_correction_survives_recent_history_and_restart(self):
        paper, _ = self.enroll("潜扩散论文", PAPER_SLIDES)
        claim = self.start_claim(paper, follow_up=True)
        resolved, evidence = self.teaching(paper, "我只是打比方，想问计算量。",
                                             "直接看编码前后的输入规模，再比较真实运行时间。")
        self.assertFalse(resolved["proof"])
        self.assertNotIn(claim["text"], json.dumps(self.provider.requests[-1], ensure_ascii=False))
        self.assertFalse(any(c["text"] == claim["text"] for c in active_learning(evidence)))
        for step in range(7):
            self.teaching(paper, f"继续讨论实际延迟，第 {step + 1} 个例子。",
                          "先说清测量包含哪些步骤。")
        self.reopen()
        self.assertFalse(any(c.get("state") == "active" for c in active_learning(self.context(paper))))
        replay, evidence = self.teaching(paper, "潜空间像把图片缩小。",
            tool("propose_learning_claim", text=claim["text"], ref="u1"), "我们直接比较实际延迟。")
        claims = active_learning(self.context(paper))
        self.assertFalse(any(c.get("state") == "active" and c["text"] == claim["text"] for c in claims))
        self.assertFalse(replay["proof"])
        pending_before_tick = len(self.provider.requests)
        self.api._school.simulated_time = NOW + timedelta(days=1)
        self.api._bots.tick()
        self.assertEqual(len(self.provider.requests), pending_before_tick)

    def test_pending_reply_cannot_restore_corrected_claim(self):
        paper, _ = self.enroll("潜扩散论文", PAPER_SLIDES)
        claim = self.start_claim(paper)
        overlap = Event()
        released = Event()

        def delayed(body):
            self.assertIn(claim["text"], json.dumps(body, ensure_ascii=False))
            overlap.set()
            return SplitReply("这是尚未完成的讲解，", "其中的判断已经过时。", released)

        previous = self.room(paper)["messages"]
        original_draft = "继续看一下空间大小和耗时。"
        state = self.call("scratch", paper, text=original_draft,
                          revision=self.room(paper).get("draftVersion", 0))
        self.provider.extend(delayed)
        stream = dict(k=paper, clientTurn="c"*32)
        with ThreadPoolExecutor(max_workers=1) as pool:
            request = pool.submit(self.api.desk, "chat", dict(**stream, text=original_draft,
                                  draftVersion=state["rooms"][paper]["draftVersion"]))
            try:
                self.assertTrue(overlap.wait(8), self.provider.errors)
                deadline = time.monotonic() + 3
                while time.monotonic() < deadline:
                    partial = self.api.desk("teacherActivity", stream)
                    if partial["text"]:
                        break
                    time.sleep(0.04)
                self.assertEqual(partial["text"], "这是尚未完成的讲解，")
                self.assertFalse(request.done())
                self.call("correctLearningClaim", paper, id=claim["id"], revision=claim["revision"],
                          action="edit", text="刚才只是一个类比，先讨论计算量。")
                deadline = time.monotonic() + 3
                while time.monotonic() < deadline:
                    activity = self.api.desk("teacherActivity", stream)
                    if activity.get("stale"):
                        break
                    time.sleep(0.04)
                self.assertTrue(activity.get("stale"))
                self.assertEqual(activity["text"], "")
            finally:
                released.set()
            stale = request.result(timeout=12)
        self.assertIn("error", stale)
        room = self.room(paper)
        self.assertEqual(room["draft"], original_draft)
        self.assertEqual(room["messages"], previous)
        self.assertFalse(room["proof"])
        self.assertEqual(self.api.desk("teacherActivity", stream)["text"], "")
        _, latest = self.teaching(paper, original_draft, "直接比较编码前后的计算量。")
        self.assertIn("刚才只是一个类比，先讨论计算量。", str(latest["learner_corrections"]))
        self.assertNotIn(claim["text"], str(latest))

    def test_mentor_uses_available_time_for_advice_and_drafts_on_request(self):
        course, _ = self.enroll("潜扩散论文", PAPER_SLIDES, goal="overview")
        previous = self.call("get")["proposal"]
        confirmed = self.call("approve", id=previous["id"])

        def check_advice(body):
            packet = lesson(body)
            self.assertEqual(packet["本轮可用分钟"], 20)
            self.assertIn("潜扩散论文", str(packet["学习主题"]))
            self.assertNotIn("默认每日分钟", packet)
            self.assertNotIn("propose_plan", {item["function"]["name"] for item in body.get("tools", [])})
            return "先花十分钟梳理论文在解决什么问题，再记下一个疑问。"

        self.provider.extend(check_advice)
        advised = self.call("chat", "home", text="我今天只有20分钟，先做什么？")
        self.assertIsNone(advised["proposal"])
        self.assertEqual(advised["plan"], confirmed["plan"])
        self.assertEqual(advised["version"], confirmed["version"])

        self.provider.extend(tool("propose_plan", minutes=20), "先做最近要完成的阅读任务，再留一点时间回顾。")
        planned = self.call("chat", "home", text="帮我调整今天的学习日程，我今天只有20分钟。")
        self.assertEqual(planned["proposal"]["today"], 20)
        self.assertIn(course, {item["k"] for item in planned["proposal"]["plan"]})
        self.assertEqual(planned["plan"], confirmed["plan"])
        self.assertEqual(planned["version"], confirmed["version"])

    def test_model_cannot_propose_claim_with_unissued_reference(self):
        paper, _ = self.enroll("潜扩散论文", PAPER_SLIDES)
        self.provider.extend(tool("propose_learning_claim", text="无依据的猜测", ref="foreign_ref"),
                             "这是一个待核对的问题。")
        result = self.api.desk("chat", dict(k=paper, text="潜空间是什么？"))
        self.assertNotIn("error", result)
        self.assertIn("操作超出范围", str(self.provider.requests[-1]["messages"][-1]["content"]))
        self.assertTrue(any(row["status"] == "failed" for row in self.room(paper)["messages"][-1]["timeline"]))
        self.assertFalse(active_learning(self.context(paper)))
        self.assertFalse(self.room(paper)["proof"])
        self.assertNotIn("无依据的猜测", json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
