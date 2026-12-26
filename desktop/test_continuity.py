"""Interaction-level invariants, using independent local timetable databases."""
import unittest
from datetime import timedelta
import test_school
from school import School

class Continuity(unittest.TestCase):
    def setUp(self):
        f=self.f=test_school.TestSchool()
        self.addCleanup(f.doCleanups)
        f.setUp()

    def test_draft_atomicity(self):
        f=self.f
        f.call("scratch",k=f.a,revision=0,text="我写了一半")
        self.assertFalse(f.call()["rooms"][f.b].get("draft"))
        f.school=School(f.lib)
        self.assertEqual(f.call()["rooms"][f.a]["draft"],"我写了一半")
        with self.assertRaises(ValueError):
            f.call("scratch",k=f.a,revision=0,text="落后的编辑器")
        with self.assertRaises(ValueError):
            f.call("chat",k=f.a,draftVersion=0,text="不能发送")
        state=f.call("chat",k=f.a,draftVersion=1,text="我写了一半")
        self.assertEqual(state["rooms"][f.a]["draft"],"")
        f.call("clear",k=f.a)
        self.assertNotIn("我写了一半",str(f.call()["rooms"][f.a]))

    def test_help_preserves_question_and_plans(self):
        f=self.f
        f.call("approve",id=f.draft()["id"])
        question=f.call("quiz",k=f.a)["rooms"][f.a]["quiz"]
        current=f.call("chat",k=f.a,text="今天可以学45分钟")
        old=current["proposal"]
        msg=f.call("chat",k=f.a,text="这道题我今天做了30分钟，还是不懂")
        self.assertEqual(msg["selected"],f.a)
        self.assertEqual(msg["rooms"][f.a]["quiz"]["id"],question["id"])
        self.assertEqual(msg["proposal"],old)
        updated=f.call("chat",k=f.a,text="今晚只有半小时，帮我重新排一下")
        self.assertEqual(updated["proposal"]["previous"],old)
        self.assertEqual(updated["proposal"]["today"],30)
        self.assertEqual(updated["plan"],current["plan"])
        with self.assertRaises(ValueError):
            f.call("approve",id=old["id"])
        restored=f.call("restoreProposal",id=updated["proposal"]["id"])
        self.assertEqual(restored["proposal"]["id"],old["id"])
        self.assertEqual(restored["plan"],current["plan"])

    def test_slots_and_no_worse_alternative(self):
        f=self.f
        f.call("course",k=f.b,exam="2027-01-05T08:00",due="",scope="")
        p=f.call("chat",k=f.a,text="今晚19:00到19:30和21:00到21:30能学习，帮我排课")["proposal"]
        self.assertEqual(p["today"],60)
        self.assertEqual(p["slots"],[["19:00",30],["21:00",30]])
        self.assertTrue(all(t["start"][11:13] in ("19","21") for t in p["plan"] if t["start"][:10]=="2027-01-04"))
        self.assertFalse(p["gaps"])
        self.assertFalse(f.call("other",id=p["id"])["proposal"]["gaps"])

    def test_snooze_respects_rate_limit(self):
        f=self.f
        f.call("later",k=f.a)
        f.now+=timedelta(minutes=20)
        self.assertTrue(f.call("tick"))
        r=f.call("later",k=f.a)
        self.assertIn("19:20",r["rooms"][f.a]["messages"][-1]["text"])
        f.now+=timedelta(minutes=20)
        self.assertFalse(f.call("tick"))
        f.now+=timedelta(minutes=40)
        self.assertTrue(f.call("tick"))
        self.assertFalse(f.call("tick"))
        f.call("quiet")
        r=f.call("later",k=f.a)
        self.assertIn("不会发桌面通知",r["rooms"][f.a]["messages"][-1]["text"])
        self.assertFalse(r["rooms"][f.a]["snooze"])

    def test_no_stale_burst(self):
        f=self.f
        f.call("later",k=f.a)
        f.now+=timedelta(days=1)
        self.assertFalse(f.call("tick"))
        self.assertFalse(f.call()["rooms"][f.a]["snooze"])

    def test_two_students_same_hour(self):
        f=self.f
        q=f.call("quiz",k=f.a)["rooms"][f.a]["quiz"]
        f.call("hint",k=f.a,id=q["id"])
        f.call("answer",k=f.a,id=q["id"],choice=1)
        other=test_school.TestSchool()
        self.addCleanup(other.doCleanups)
        other.setUp()
        for i in range(2):
            q=other.call("quiz",k=other.a)["rooms"][other.a]["quiz"]
            other.call("answer",k=other.a,id=q["id"],choice=(1,0)[i])
        # Complete the delayed review on day two, then compare both students on day three.
        other.now+=timedelta(hours=25)
        q=other.call("quiz",k=other.a)["rooms"][other.a]["quiz"]
        result=other.call("answer",k=other.a,id=q["id"],choice=1)
        self.assertEqual(result["rooms"][other.a]["skills"][0]["level"],5)
        f.now+=timedelta(hours=49)
        other.now=f.now
        self.assertIn("复测",f.call("tick")[2])
        self.assertFalse(other.call("tick"))
        self.assertEqual(other.draft()["plan"][0]["k"],other.a)
        other.call("course",k=other.b,exam="2027-01-07T08:00",due="",scope="")
        self.assertEqual(other.draft()["plan"][0]["k"],other.b)

    def test_explicit_windows_replace_once_approved(self):
        f=self.f
        p=f.call("draft",exceptions="2027-01-04 19:00 45")["proposal"]
        f.call("approve",id=p["id"])
        r=f.call("chat",k=f.a,text="今天只能20:00到20:30学习")
        p=r["proposal"]
        self.assertIn("今日时段 20:00 起 30 分钟",p["explanation"])
        self.assertEqual(r["plan"][0]["start"],"2027-01-04T19:00")
        self.assertEqual(p["plan"][0]["start"],"2027-01-04T20:00")
        f.call("approve",id=p["id"])
        self.assertEqual(f.call("draft")["proposal"]["plan"][0]["start"],"2027-01-04T20:00")

    def test_each_dialog_owns_its_options(self):
        from desktop import Desktop
        from unittest.mock import patch
        f=self.f
        api=Desktop(f.lib.db.parent,False)
        a,b=(15,45,"A"),(16,46,"B")
        with patch("desktop.choices",side_effect=[[a,b],[b,a]]),patch.object(api._watch,"start") as start:
            first=api.desk("windows",dict(k=f.a))
            second=api.desk("windows",dict(k=f.a))
            args=dict(k=f.a,doc=f.call()["rooms"][f.a]["ids"][0],index=0,grant=first["grant"])
            self.assertNotIn("error",api.desk("followStart",args))
            self.assertEqual(start.call_args.args[0],a)
            self.assertIn("error",api.desk("followStart",args))
            api.desk("stop",{})
            self.assertIn("error",api.desk("followStart",dict(args,grant=second["grant"])))
            self.assertEqual(start.call_count,1)

    def test_clear_only_one_course_including_experiment(self):
        from desktop import Desktop
        f=self.f
        api=Desktop(f.lib.db.parent,False)
        def open_lab(api,k):
            self.assertNotIn("error",api.desk("lab",dict(k=k)))
            return api.action()
        sessions={}
        for key in (f.a,f.b):
            quiz=open_lab(api,key)
            sessions[key]=api.action("choose","R",quiz["qid"])
            self.assertEqual(sessions[key]["level"],3)
        self.assertNotIn("error",api.desk("clear",dict(k=f.a)))
        api=Desktop(f.lib.db.parent,False)
        first=open_lab(api,f.a)
        self.assertNotEqual(first["qid"],sessions[f.a]["qid"])
        self.assertFalse(first["done"])
        other=open_lab(api,f.b)
        self.assertEqual(other["qid"],sessions[f.b]["qid"])
        self.assertEqual(other["level"],3)

    def test_delete_course_removes_its_state_and_releases_material(self):
        from contextlib import closing
        from desktop import Desktop
        import sqlite3

        f=self.f
        api=Desktop(f.lib.db.parent,False)
        api._school.simulated_time=f.now
        for _ in range(2):
            plan=f.call("draft",minutes=60)["proposal"]
            f.call("approve",id=plan["id"])
        f.call("setLearningIntent",k=f.a,mode="course",text="掌握黄金分割",revision=0)
        f.call("scratch",k=f.a,revision=0,text="课程草稿")
        f.call("draft",minutes=45)
        before=f.call()
        course=before["rooms"][f.a]
        doc=course["ids"][0]
        self.assertEqual({t["k"] for t in before["plan"]},{f.a,f.b})
        self.assertIsNotNone(before["proposal"])

        state=api.desk("deleteCourse",dict(k=f.a))
        self.assertNotIn("error",state)
        self.assertEqual(state["selected"],"home")
        self.assertEqual(set(state["rooms"]),{"home",f.b})
        self.assertEqual(state["plan"],[t for t in before["plan"] if t["k"]==f.b])
        self.assertIsNone(state["proposal"])
        self.assertFalse(any(t["k"]==f.a for entry in state["history"] for t in entry["plan"]))
        self.assertIn(doc,state["docs"])
        self.assertIn("error",api.desk("deleteCourse",dict(k="home")))

        f.school=School(f.lib)
        self.assertNotIn(f.a,f.call("get",k=f.a)["rooms"])
        self.assertFalse(f.call("_prepare",k=f.a,job="an-old-job"))
        self.assertEqual(f.call("deleteCourse",k=f.a)["selected"],"home")
        with closing(sqlite3.connect(f.school.path)) as db:
            for table in ("lm_intent","course_maps","preparation_checkpoints"):
                self.assertIsNone(db.execute(f"SELECT 1 FROM {table} WHERE course=?",(f.a,)).fetchone())
        rebuilt=f.call("enroll",name=course["name"],ids=[doc])
        self.assertNotEqual(rebuilt["selected"],f.a)
