"""Regression checks for the real desktop data exchanged with the teacher UI."""
from statistics import correlation
import unittest
import json
import sqlite3
from contextlib import closing

import app
import quizbank
from school import LEGACY_INTRO, MENTOR_INTRO, School, say
import test_school


class TeacherUI(unittest.TestCase):
    def setUp(self):
        self.f = test_school.TestSchool()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.k = self.f.a

    def room(self, op="get", **data):
        return self.f.call(op, k=self.k, **data)["rooms"][self.k]

    def test_templates_are_self_contained(self):
        for html in [app.page(), app.ui_template("campus.html")]:
            self.assertIn("function face(", html)
            self.assertIn("Mentor-dots · ", html)
            self.assertIn("Mentor-dots</div>", html)
            self.assertNotIn("Mentor</div>", html)
            self.assertIn('class="logo"', html)
            self.assertNotIn("/*ICONS*/", html)
            self.assertNotIn("/*IDENTITY_", html)
            self.assertNotIn("/*CAMPUS_", html)
            self.assertNotIn("/*DIALOGS*/", html)
            self.assertNotIn("/*TUTOR*/", html)
            self.assertNotIn("<!--MARK-->", html)

    def test_identity_survives_reload_and_preserves_pending_plan(self):
        before=self.room()
        plan=self.f.draft()
        self.room("identity", nickname="周老师", avatar=3)
        state=School(self.f.lib).call(now=self.f.now)
        after=state["rooms"][self.k]
        for key in ("messages","ids","name","proof","profile"):
            self.assertEqual(before[key], after[key])
        self.assertEqual((after["nickname"],after["avatar"]), ("周老师",3))
        self.assertEqual(after["displayName"], "周老师")
        self.assertEqual(state["proposal"]["id"],plan["id"])
        self.assertNotEqual(state["rooms"][self.f.b].get("nickname"),"周老师")
        with self.assertRaises(ValueError):
            self.room("identity", nickname="老师", avatar=-1)

    def test_migrate_existing_roles_without_replacing_the_course(self):
        plan = self.f.draft()
        with closing(sqlite3.connect(self.f.school.path)) as db,db:
            data=json.loads(db.execute("SELECT body FROM school").fetchone()[0])
            data["rooms"]["home"]["name"] = "班主任"
            data["rooms"]["home"]["messages"][0]["text"] = LEGACY_INTRO
            say(data["rooms"]["home"], LEGACY_INTRO, mine=True)
            for room in data["rooms"].values():
                room.pop("avatar",None)
                room.pop("nickname",None)
            db.execute("UPDATE school SET body=?",(json.dumps(data),))
        state = self.f.call()
        rooms = state["rooms"]
        self.assertEqual([room["avatar"] for room in rooms.values()],[0,1,2])
        self.assertEqual(rooms["home"]["displayName"], "Mentor")
        self.assertEqual(rooms["home"]["messages"][0]["text"], MENTOR_INTRO)
        self.assertTrue(rooms["home"]["messages"][0]["welcome"])
        self.assertTrue(any(m["mine"] and m["text"] == LEGACY_INTRO for m in rooms["home"]["messages"]))
        self.assertEqual(state["proposal"]["id"], plan["id"])
        self.assertEqual(rooms[self.k]["name"],"高级运筹学")
        self.assertEqual(rooms[self.k]["displayName"], "高级运筹学 Dot")
        self.assertTrue(rooms[self.k]["messages"])

    def test_plot_grading_and_transfer(self):
        self.k=self.f.enroll("应用统计 皮尔逊相关系数")
        q=self.room("quiz")["quiz"]
        self.assertEqual(q["topic"],"correlation")
        self.assertEqual(len(q["plots"]),2)
        self.assertNotIn("solution",q)
        self.assertNotIn("why",q)
        a=self.room("answer",id=q["id"],choice=1)
        self.assertEqual(a["proof"][-1]["plots"],q["plots"])
        self.assertEqual(a["skills"][0]["level"],3)
        next_q=self.room("reviewPoint",concept=q["concept"])["quiz"]
        self.assertEqual(next_q["kind"],"transfer")
        self.assertNotEqual(q["plots"],next_q["plots"])
        correct=max(range(2),key=lambda j:abs(correlation(*zip(*next_q["plots"][j]))))
        a=self.room("answer",id=next_q["id"],choice=correct)
        self.assertTrue(a["quiz"]["awaitingReason"])
        self.assertEqual(a["skills"][0]["level"],3)
        a=self.room("chat",text="这组点接近一条斜直线，适合用直线拟合。")
        self.assertEqual(a["skills"][0]["level"],4)

    def test_plot_wrong_defer_resume_assisted(self):
        q=self.room("quiz",topic="correlation")["quiz"]
        failed=self.room("answer",id=q["id"],choice=0)
        self.assertEqual(failed["quiz"]["stage"],1)
        self.room("defer",id=q["id"])
        self.assertEqual(self.room("resume",id=q["id"])["quiz"]["plots"],q["plots"])
        result=self.room("answer",id=q["id"],choice=1)
        self.assertEqual(result["proof"][-1]["status"],"辅助完成")
        self.assertEqual(result["skills"][0]["level"],2)

    def test_reschedule_replies_only_after_approval(self):
        plan=self.f.draft()
        self.f.call("approve",id=plan["id"])
        initial=len(self.room()["messages"])
        proposed=self.f.call("draft",minutes=60,start="20:00")["proposal"]
        self.assertEqual(len(self.room()["messages"]),initial)
        self.f.call("reject",id=proposed["id"])
        self.assertEqual(len(self.room()["messages"]),initial)
        muted=self.f.call("mute",k=self.f.b)["rooms"][self.f.b]["messages"]
        proposed=self.f.call("draft",minutes=60,start="20:00")["proposal"]
        rooms=self.f.call("approve",id=proposed["id"])["rooms"]
        self.assertEqual(len(rooms[self.k]["messages"]),initial+1)
        self.assertEqual(rooms[self.k]["messages"][-1]["action"],"agenda")
        # A newly assigned course now receives a receipt on the first approval.
        # No further message may be appended or edited while it is muted.
        self.assertEqual(rooms[self.f.b]["messages"],muted)
        self.assertFalse(rooms[self.f.b]["receipt"]["notified"])

    def test_plots_are_graded_from_the_data(self):
        for n in range(64):
            for transfer in (True,False):
                _,plots,i,_=quizbank.scatter(n,transfer)
                scores=[abs(correlation(*zip(*plot))) for plot in plots]
                self.assertLess(min(scores),.001)
                self.assertGreater(max(scores),.94)
                self.assertEqual(scores[i],(max if transfer else min)(scores))
