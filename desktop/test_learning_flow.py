"""Cross-window progress and answer drafts in independent, offline databases."""
import base64
from datetime import datetime, timedelta
from functools import partial
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import app
from desktop import Desktop
from model_settings import ModelSettings
from sample_course import deck

OR_LECTURES = [
    ("运筹学 第6讲", [("第六讲 运筹学 Operations Research", "1"), ("目录", "2"),
                  ("运筹学", "可行解必须满足每一条约束条件。\n目标函数用来比较可行解的优劣。\n3")]),
    ("运筹学 第7讲", [("运筹学", "启发式算法通过局部搜索得到近似解。"), ("运筹学", "试举出一个可行解。")])
]
STATS = [("应用统计", [("条件概率", "条件概率描述已知事件发生后的概率。")])]


class LearningFlow(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(app, "ModelSettings", partial(ModelSettings, environ={})))
        self.net = self.enterContext(patch("socket.create_connection", side_effect=AssertionError("network")))
        self.infer = self.enterContext(patch("app.infer", side_effect=AssertionError("model")))
        self.reopen()

    def tearDown(self):
        self.net.assert_not_called()
        self.infer.assert_not_called()

    def reopen(self, days=0):
        self.api = Desktop(self.home,local_testing=True)
        self.api._school.simulated_time = datetime(2028, 1, 4, 12) + timedelta(days=days)

    def enroll(self, name, lectures):
        ids = []
        for title, pages in lectures:
            self.api._library.chunk(base64.b64encode(deck(pages)), True)
            doc = self.api._library.ingest(title+".pptx", dict(goal="points", minutes=45, start="2028-01-04"))
            ids.append(doc["id"])
        s = self.api.desk("enroll", dict(name=name, ids=ids, quick=True, cloud=False))
        self.assertNotIn("error", s)
        return s["selected"]

    def room(self, k, op="get", **args):
        s = self.api.desk(op, dict(k=k, **args))
        self.assertNotIn("error", s)
        return s["rooms"][k]

    def test_opening_matches_chat_and_old_card_cannot_rewind(self):
        k = self.enroll("运筹学", OR_LECTURES)
        r = self.room(k)
        start = r["opening"]
        self.assertEqual(start["page"], 3)
        args = dict(uid=start["uid"], job=r["preparation"]["id"])
        self.assertIn("error", self.api.desk("startPrepared", dict(args,k=k,job="old")))
        first = self.room(k, "startPrepared", **args)
        self.assertIn(start["line"], first["messages"][-1]["text"])
        self.assertIn(start["question"], first["messages"][-1]["text"])
        self.assertEqual(first["next"]["page"], 3)
        self.assertEqual(first["next"]["uid"], start["target"])
        self.assertIsNone(first["opening"])
        r = self.room(k, "lesson")
        self.assertIn("目标函数", r["position"]["line"])
        self.assertIn("error", self.api.desk("startPrepared", dict(k=k, **args)))
        self.reopen()
        self.assertEqual(self.room(k)["position"], r["position"])
        self.assertFalse(self.room(k)["proof"])

    def test_answer_input_survives_pending_restart_but_not_grading_or_clear(self):
        k = self.enroll("统计", STATS)
        other = self.enroll("运筹学", OR_LECTURES)
        r = self.room(k, "quiz")
        q = r["quiz"]["id"]
        saved = dict(k=k,id=q,revision=0,text="3/1")
        self.assertEqual(self.api.desk("answerScratch",saved),dict(revision=1))
        for bad in (dict(saved,k=other),dict(saved,text="9"),dict(saved,id="expired")):
            self.assertIn("error", self.api.desk("answerScratch",bad))
        self.assertNotIn("answerInput",self.room(other))
        self.assertFalse(self.room(k)["proof"])
        self.room(k, "hint", id=q)
        self.room(k, "defer", id=q)
        self.assertNotIn("answerInput",self.room(k))
        self.reopen()
        r = self.room(k, "resume", id=q)
        self.assertEqual(r["answerInput"],dict(text="3/1",revision=1))
        self.assertEqual(r["quiz"]["stage"],1)
        stale = self.api.desk("answer",dict(k=k,id=q,inputRevision=0,typed="3/32"))
        self.assertIn("error",stale)
        r = self.room(k, "answer", id=q, typed="3/17",inputRevision=1)
        self.assertNotIn("answerInput",r)
        self.assertEqual(r["skills"][0]["level"],2)
        self.assertIn("error",self.api.desk("answerScratch",dict(saved,revision=1)))
        self.reopen(days=1)
        r = self.room(k)
        self.assertEqual(len(r["reviews"]),1)
        new = self.room(k, "reviewPoint",concept=r["reviews"][0]["concept"])
        self.assertNotEqual(q,new["quiz"]["id"])
        self.assertEqual(new["answerInput"]["text"],"")
        updated = dict(k=k,id=new["quiz"]["id"],revision=0,text="private-draft")
        self.api.desk("answerScratch",updated)
        self.room(k,"clear")
        self.reopen()
        self.assertNotIn("private-draft",json.dumps(self.room(k)))

    def test_proposal_and_approved_schedule_survive_lesson_start_and_drafts(self):
        k = self.enroll("统计", STATS)
        plan = self.api.desk("get",{})["proposal"]
        confirmed = self.api.desk("approve",dict(id=plan["id"]))
        r = self.room(k)
        self.room(k,"startPrepared",uid=r["opening"]["uid"])
        q = self.room(k,"quiz")["quiz"]["id"]
        self.api.desk("answerScratch",dict(k=k,id=q,revision=0,text="draft"))
        self.room(k,"chat",text="今晚只有十分钟")
        state = self.api.desk("get",{})
        self.assertEqual(state["plan"],confirmed["plan"])
        self.assertEqual(state["version"],confirmed["version"])
        self.assertEqual(state["rooms"][k]["answerInput"]["text"],"draft")

    def test_reminder_preserves_student_anchor_even_when_schedule_starts_at_cover(self):
        k = self.enroll("运筹学", OR_LECTURES)
        draft = self.api.desk("get",{})["proposal"]
        confirmed = self.api.desk("approve",dict(id=draft["id"]))
        first = confirmed["plan"][0]
        r = self.room(k,"startPrepared",uid=first["uid"])
        self.assertNotEqual(r["next"]["page"], first["page"])
        self.api._school.simulated_time = datetime.fromisoformat(first["start"])
        self.api._school.call("tick")
        now = self.room(k)
        self.assertEqual(now["next"], r["next"])
        self.assertEqual(now["messages"][-1]["action"],"agenda")
        reply = self.room(k,"lesson",text="没看懂")
        self.assertIn("可行解", reply["messages"][-1]["text"])

    def test_unverified_response_uses_original_phrase_and_creates_no_proof(self):
        k = self.enroll("运筹学", OR_LECTURES)
        r = self.room(k)
        self.room(k,"startPrepared",uid=r["opening"]["uid"])
        r = self.room(k,"chat",text="可能只满足一项也可以")
        self.assertIn("每一条",r["messages"][-1]["text"])
        self.assertIn("未计入掌握",r["messages"][-1]["text"])
        self.assertFalse(r["proof"])
        self.assertTrue(r["messages"][-1]["ungraded"])
        self.assertIn("目标函数", self.room(k,"lesson")["position"]["line"])
