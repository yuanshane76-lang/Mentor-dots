"""Re-importing identical files in another course must not move teaching state."""
import base64
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

from desktop import Desktop
from sample_course import deck


class MaterialRemoval(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.now = datetime(2027, 1, 4, 18)
        self.restart()
        self.raw = deck([("条件概率", "样本空间和已知条件")])
        self.doc = self.upload(self.raw)
        self.k = self.api.desk("enroll", dict(name="统计", ids=[self.doc]))["selected"]

    def restart(self):
        self.api = Desktop(self.path, False)
        self.api._school.simulated_time = self.now

    def upload(self, raw, name="自编课件"):
        self.api._library.chunk(base64.b64encode(raw), True)
        return self.api._library.ingest(name + ".pptx", dict(
            goal="points", start="2027-01-04", minutes=30))["id"]

    def call(self, op="get", **params):
        return self.api.desk(op, dict(k=self.k, **params))

    def room(self, op="get", **params):
        result = self.call(op, **params)
        self.assertNotIn("error", result)
        return result["rooms"][self.k]

    def move(self):
        result = self.api.library("delete", dict(id=self.doc, version=1))
        self.assertNotIn("error", result)
        self.assertEqual(self.upload(self.raw, "新学科的材料"), self.doc)
        return self.api.desk("enroll", dict(name="计量", ids=[self.doc]))["selected"]

    def test_moved_file_does_not_reactivate_review_or_lose_answers(self):
        q = self.room("quiz")["quiz"]
        self.room("hint", id=q["id"])
        original = self.room("answer", id=q["id"], typed="3/17")["proof"][-1]
        self.now += timedelta(hours=25)
        self.restart()
        self.assertEqual(self.room()["reviews"][0]["doc"], self.doc)
        plan = self.call("draft", minutes=60, today=30)["proposal"]
        self.assertTrue(any(t.get("review") for t in plan["plan"]))
        self.room("approve", id=plan["id"])
        other = self.move()
        self.restart()
        old = self.room()
        for field in ("ids", "skills", "reviews", "extraReviews", "pending"):
            self.assertFalse(old[field])
        self.assertTrue(old["proof"][-1]["detached"])
        self.assertEqual({k:old["proof"][-1][k] for k in original}, original)
        self.assertIn("3/17", str(old["messages"]))
        self.assertFalse(self.call()["plan"])
        self.assertFalse(self.call("courseMap")["graph"]["nodes"])
        self.assertIn("error", self.call("reviewPoint", concept="条件概率"))
        state = self.call("draft", minutes=60, today=30)
        self.assertFalse(any(t["k"] == self.k for t in state["proposal"]["plan"]))
        self.assertEqual(state["rooms"][other]["ids"], [self.doc])
        for field in ("proof", "skills", "reviews"):
            self.assertFalse(state["rooms"][other][field])

    def test_current_and_parked_items_retire_even_after_adding_new_material(self):
        self.room("lesson", text="继续")
        deferred = self.room("quiz")["quiz"]["id"]
        self.room("defer", id=deferred)
        current = self.room("quiz")["quiz"]["id"]
        self.room("answer", id=current, typed="1/2")
        self.move()
        new = self.upload(deck([("样本方差", "除以样本容量减一")]))
        old = self.room("enroll", ids=[new])
        for key in ("position", "quiz", "pending", "skills"):
            self.assertFalse(old[key])
        for op, key in [("resume", deferred), ("resume", current), ("reveal", current),
                        ("answer", current), ("hint", current)]:
            self.assertIn("error", self.call(op, id=key, typed="3/17"))
        context = self.call("preview", doc=new, page=1, question="怎么理解？")["context"]
        self.assertFalse(context["最近作答"])
        self.assertFalse(context["上次讲解"])
        changed = self.room("chat", text="换一道题")["quiz"]
        self.assertEqual(changed["doc"], new)
        self.assertEqual(changed["topic"], "variance")

    def test_unaffected_exercise_stays_open_and_late_lab_result_is_ignored(self):
        new = self.upload(deck([("黄金分割法", "单峰函数")]))
        self.room("enroll", ids=[new])
        self.room("select", doc=new, page=1)
        q = self.room("quiz")["quiz"]
        self.move()
        self.assertEqual(self.room()["quiz"]["id"], q["id"])
        self.api._school.call("labResult", dict(k=self.k, ref=dict(doc=self.doc, page=1, uid="old"), row={}))
        self.assertFalse(self.room()["proof"])
        self.assertEqual(self.room("answer", id=q["id"], choice=1)["proof"][-1]["doc"], new)

    def test_shared_concept_does_not_inherit_removed_grade(self):
        q = self.room("quiz")["quiz"]
        self.assertEqual(self.room("answer", id=q["id"], typed="3/17")["skills"][0]["level"], 3)
        new = self.upload(deck([("条件概率", "第二份材料中的例题")]))
        self.room("enroll", ids=[new])
        self.room("select", doc=new, page=1)
        self.room("lesson", text="继续")
        self.move()
        skill = self.room()["skills"][0]
        self.assertEqual([r["doc"] for r in skill["refs"]], [new])
        self.assertFalse(skill["evidence"])
        self.assertLess(skill["level"], 3)
        self.now += timedelta(days=2)
        self.restart()
        self.assertFalse(self.room()["reviews"])
        self.assertEqual(self.room("quiz")["quiz"]["kind"], "basic")

    def test_older_profile_with_stale_links_is_repaired_once(self):
        q = self.room("quiz")["quiz"]
        self.room("answer", id=q["id"], typed="1/2")
        path = self.api._school.path
        with closing(sqlite3.connect(path)) as db, db:
            body = json.loads(db.execute("SELECT body FROM school WHERE id=1").fetchone()[0])
            old = body["rooms"][self.k]
            old["ids"] = []
            old["learning"].pop("sourceFence", None)
            db.execute("UPDATE school SET body=?", (json.dumps(body),))
        self.restart()
        old = self.room()
        self.assertFalse(old["quiz"] or old["skills"] or old["pending"])
        self.assertEqual(old["proof"][-1]["options"], ["1/2"])
        self.assertTrue(old["proof"][-1]["detached"])
        self.restart()
        self.assertEqual(old, self.room())
