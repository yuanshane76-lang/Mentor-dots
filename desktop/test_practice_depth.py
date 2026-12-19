"""Exercise the student-facing school calls using temporary local course files."""
import base64
from datetime import datetime, timedelta
from fractions import Fraction
from pathlib import Path
import re
import tempfile
import unittest

from drills import build_v1
from materials import Library
from sample_course import deck
from school import School


class PracticeDepth(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2028, 1, 4, 15, 20)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.lib = Library(Path(tmp.name))
        self.school = School(self.lib)
        self.key = self.enroll("统计练习", [
            ("条件概率", "给定一组观察对象后，重新确定分母。\n再找出其中满足目标条件的数量。")])

    def enroll(self, name, slides):
        self.lib.chunk(base64.b64encode(deck(slides)), True)
        doc = self.lib.ingest(name + ".pptx", dict(goal="points", start="2028-01-04", minutes=30))
        return self.school.call("enroll", dict(ids=[doc["id"]], name=name), self.now)["selected"]

    def call(self, op="get", **args):
        return self.school.call(op, dict(k=self.key, **args), self.now)["rooms"][self.key]

    def say(self, text):
        return self.call("chat", text=text)

    def test_stuck_hints_do_not_reveal_worked_answer(self):
        position = self.say("继续")["position"]
        for i, request in enumerate(("没看懂", "听不明白", "还是没懂"), 1):
            step = self.say(request)["position"]
            self.assertEqual((step["i"], step["scaffold"]), (position["i"], i))
        self.assertTrue(self.say("我懂了")["skills"][0]["selfReport"])
        q = self.say("我想练一下")["quiz"]
        tips = set()
        for i, request in enumerate(("没懂", "还是没听明白", "再提示一步", "给个小提示"), 1):
            r = self.say(request)
            self.assertEqual((r["quiz"]["id"], r["quiz"]["stage"]), (q["id"], i))
            self.assertFalse(r["proof"])
            tips.add(r["quiz"]["hint"])
        self.assertEqual(len(tips), 4)
        self.assertNotIn("3/17", "".join(tips))
        self.assertNotIn("17 人", "".join(tips))
        r = self.say("直接看答案")
        self.assertIn("3/17", r["messages"][-1]["text"])
        self.assertEqual(r["proof"][-1]["status"], "教师示范")
        self.assertLess(r["skills"][0]["level"], 3)

    def test_pending_reason_does_not_swallow_help_or_navigation(self):
        start = self.say("继续")["position"]
        self.say("我想练一下")
        self.say("3/17")
        self.say("换一题")
        q = self.say("4/20")["quiz"]
        self.assertTrue(q["awaitingReason"])
        r = self.say("这一步没看懂")
        self.assertEqual((r["quiz"]["stage"], r["quiz"]["draftAnswer"]), (1, "4/20"))
        r = self.say("继续")
        self.assertIsNone(r["quiz"])
        self.assertEqual(len(r["proof"]), 1)
        self.assertEqual(r["position"]["i"], start["i"]+1)
        parked = r["pending"][0]
        self.assertTrue(parked["awaitingReason"])
        self.assertEqual((parked["id"], parked["stage"], parked["doc"]), (q["id"], 1, q["doc"]))
        other = self.enroll("数学", [("负数比较", "比较两个负数的大小。")])
        self.assertFalse(self.school.call("get", {}, self.now)["rooms"][other]["pending"])
        self.school = School(self.lib)
        resumed = self.call("resume", id=parked["id"])
        self.assertEqual(resumed["position"], start)
        self.assertEqual(resumed["quiz"]["draftAnswer"], "4/20")
        self.assertEqual(resumed["quiz"]["stage"], 1)
        self.assertEqual(self.say("只看触发提示的20笔")["proof"][-1]["status"], "辅助完成")
        with self.assertRaises(ValueError):
            self.call("resume", id=parked["id"])

    def test_pending_reason_allows_revision_without_grading_a_number_as_a_reason(self):
        self.say("练一下")
        self.say("3/17")
        q = self.say("换一题")["quiz"]
        self.say("4/100")
        updated = self.say("改成 4/20")
        self.assertEqual(updated["quiz"]["draftAnswer"], "4/20")
        self.assertEqual(len(updated["proof"]), 1)
        self.say("没看懂")
        reopened = self.say("改答案")["quiz"]
        self.assertEqual((reopened["id"], reopened["stage"]), (q["id"], 1))
        self.assertFalse(reopened["awaitingReason"])
        r = self.say("4/20，因为只看触发提示的20笔")
        self.assertEqual(r["proof"][-1]["status"], "辅助完成")

    def test_recall_in_unfamiliar_course_is_not_application(self):
        self.key = self.enroll("运筹学", [("可行域", "可行解必须满足所有约束条件。")])
        self.say("继续")
        answer = self.say("漏掉一条约束就不能算可行")
        self.assertIn("未计入掌握", answer["messages"][-1]["text"])
        self.assertFalse(answer["proof"])
        q = self.say("我想练一下")["quiz"]
        self.assertIn("应用能力还未验证", q["circumstance"])
        self.assertIn("必须满足所有约束条件", q["q"])
        self.assertNotIn("可行解", q["label"])
        r = self.say("符合约束的解")
        self.assertIn("无法可靠判断", r["quiz"]["prompt"])
        self.assertFalse(r["proof"])
        r = self.say("继续")
        self.assertTrue(r["messages"][-1]["lessonEnd"])
        self.assertEqual(r["pending"][0]["id"], q["id"])
        self.call("resume", id=q["id"])
        r = self.say("可行解")
        self.assertEqual(r["proof"][-1]["status"], "原文辅助回忆")
        self.assertFalse(r["reviews"])
        self.assertLess(r["skills"][0]["level"], 3)

    def test_new_numerators_and_wrong_denominators_lead_to_independent_delayed_pass(self):
        for index in (0, 1):
            with self.subTest(index=index):
                self.key = self.enroll(f"概率测验 {index}", [("条件概率", f"第 {index+1} 组样本。")])
                if index:
                    previous = self.say("练一下")["quiz"]
                    self.call("defer", id=previous["id"])
                prompt, correct, wrong = build_v1("conditional", index)
                first = self.say("我想练一下")["quiz"]
                self.assertEqual(first["q"], prompt)
                r = self.say(str(wrong))
                self.assertIn("总数", r["quiz"]["hint"])
                self.assertIn("分母", r["quiz"]["hint"])
                self.assertNotIn(str(correct), r["quiz"]["hint"])
                self.assertIsNone(r["skills"][0]["confirmed"])
                r = self.say(str(correct))
                self.assertEqual(r["proof"][-1]["status"], "辅助完成")
                self.assertEqual(r["skills"][0]["level"], 2)
                seen = {prompt}
                for level in (3, 4, 5):
                    if level == 5:
                        self.now += timedelta(hours=25)
                        self.school = School(self.lib)
                        due = self.call()["reviews"][0]
                        q = self.call("reviewPoint", concept=due["concept"])["quiz"]
                        self.assertEqual(q["kind"], "review")
                    else:
                        q = self.say("换一题")["quiz"]
                    self.assertNotIn(q["q"], seen)
                    seen.add(q["q"])
                    total, base, count = map(int, re.findall(r"(\d+) 笔", q["q"]))
                    self.assertLess(count, base)
                    self.assertLess(base, total)
                    pending = self.say(str(Fraction(count, base)))
                    self.assertTrue(pending["quiz"]["awaitingReason"])
                    self.assertEqual(pending["skills"][0]["level"], level - 1)
                    r = self.say(f"只看触发提示的{base}笔")
                    self.assertEqual(r["proof"][-1]["status"], "独立通过")
                    self.assertEqual(r["skills"][0]["level"], level)
                    self.assertFalse(r["reviews"])
