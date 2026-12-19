import unittest
from unittest.mock import patch
import json
from pathlib import Path
import test_school
from desktop import Desktop
from school import School

class Teaching(unittest.TestCase):
    def setUp(self):
        fixture=test_school.TestSchool()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.f=fixture
        self.k=fixture.a
        self.doc=self.room()["ids"][0]

    def room(self,op="get",**fields):
        return self.f.call(op,k=self.k,**fields)["rooms"][self.k]

    def test_first_error(self):
        q=self.room("quiz")["quiz"]
        r=self.room("answer",id=q["id"],choice=0)
        self.assertEqual(r["quiz"]["stage"],1)
        self.assertNotIn("正确选项",str(r))
        self.assertNotIn("answer",r["quiz"])
        for level in (2,3,4):
            self.assertEqual(self.room("hint",id=q["id"])["quiz"]["stage"],level)
        self.assertEqual(self.room("answer",id=q["id"],choice=1)["proof"][-1]["status"],"辅助完成")
        self.assertEqual(self.room()["skills"][0]["level"],2)

    def test_next_day_other_concept(self):
        from datetime import timedelta
        q=self.room("quiz")["quiz"]
        self.room("hint",id=q["id"])
        self.room("answer",id=q["id"],choice=1)
        q=self.room("quiz",topic="variance")["quiz"]
        self.room("answer",id=q["id"],typed="26/3")
        self.f.now+=timedelta(days=1,hours=1)
        self.assertIn("区间",self.f.call("tick")[2])

    def test_resume(self):
        q=self.room("quiz")["quiz"]
        self.room("chat",text="继续")
        self.f.school=School(self.f.lib)
        self.assertEqual(self.room()["pending"][0]["id"],q["id"])
        self.assertEqual(self.room("resume",id=q["id"])["quiz"]["q"],q["q"])

    def test_consent(self):
        ui=Desktop(self.f.lib.db.parent,False)
        ui._model="mock"
        a=dict(k=self.k,doc=self.doc,page=1,question="比较大小")
        p=ui.desk("preview",a)
        self.room("chat",text="我基础很薄弱，请用图讲")
        n=ui.desk("preview",a)
        self.assertNotEqual(p,n)
        with patch("app.infer",return_value="模拟回答") as model:
            self.assertIn("error",ui.desk("ai",dict(a,consent=p["consent"])))
            model.assert_not_called()
            ui.desk("ai",dict(a,consent=n["consent"]))
            ctx=json.loads(model.call_args.args[1]["messages"][-1]["content"])
            self.assertEqual(ctx,n["context"])
            self.assertNotIn("计量经济学",str(ctx))

    def test_transfer_and_delayed(self):
        from datetime import timedelta
        for index,expected in enumerate((3,4,5)):
            if index==2:self.f.now+=timedelta(hours=25)
            q=self.room("quiz")["quiz"]
            self.assertEqual(q["kind"],("basic","transfer","review")[index])
            r=self.room("answer",id=q["id"],choice=(1,0,1)[index])
            self.assertEqual(r["skills"][0]["level"],expected)
        self.assertFalse(self.room()["reviews"])

    def test_lab_and_class(self):
        api=Desktop(self.f.lib.db.parent,False)
        self.assertNotIn("error",api.desk("lab",dict(k=self.k)))
        q=api.action()
        api.action("choose","L",q["qid"])
        api.action("choose","R",q["qid"])
        self.assertEqual(self.room()["skills"][0]["level"],2)
        self.assertEqual(self.room()["proof"][-1]["status"],"辅助完成")
        self.assertFalse(self.f.call()["rooms"][self.f.b]["skills"])

    def test_numeric_review(self):
        from datetime import timedelta
        from drills import build_v1
        for topic in ("negative","variance","conditional","chain"):
            q=self.room("quiz",topic=topic)["quiz"]
            first=build_v1(topic,0)
            wrong=self.room("answer",id=q["id"],typed=str(first[2]))
            self.assertEqual(wrong["quiz"]["stage"],1)
            self.assertNotIn("正确选项",wrong["messages"][-1]["text"])
            a=self.room("answer",id=q["id"],typed=str(first[1]))
            self.assertEqual(a["proof"][-1]["status"],"辅助完成")
            b=self.room("reviewPoint",concept=q["concept"])["quiz"]
            self.assertNotEqual(q["q"],b["q"])
            a=self.room("answer",id=b["id"],typed=str(build_v1(topic,1)[1]))
            self.assertEqual(a["proof"][-1]["status"],"独立通过")
        self.f.now+=timedelta(days=2)
        self.assertEqual(len(self.room()["reviews"]),0)
        self.assertEqual(len(self.room()["extraReviews"]),4)

    def test_page_bridge(self):
        api=Desktop(self.f.lib.db.parent,False)
        self.assertTrue(api.desk("pageChat",dict(doc=self.doc,page=2,question="这一步看不懂"))["assigned"])
        self.assertEqual(self.room()["position"]["page"],2)
        self.assertIn("前置",self.room()["messages"][-1]["text"])

    def test_cloze(self):
        import teaching
        c={"name":"阅读","messages":[],"proof":[],"quiz":None,"unread":0}
        teaching.initialize(c,self.k)
        ref=dict(doc=self.doc,page=1,uid="")
        pages=[["无风险收益 r(t)"]]
        teaching.start(c,ref,pages,self.f.now)
        key=c["quiz"]["id"]
        teaching.act_question(c,"reveal",dict(id=key),self.f.now)
        teaching.start(c,ref,pages,self.f.now)
        self.assertIsNone(c["quiz"])
        self.assertNotIn("独立通过",str(c["proof"]))

    def test_goals_and_discourse(self):
        replies=[]
        for x in ("我基础很薄弱，请用图讲","继续","这一步我看不懂","直接给我完整解答"):
            replies.append(self.room("chat",text=x)["messages"][-1]["text"])
        self.assertEqual(len(set(replies)),4)
        self.assertEqual(self.room()["position"]["i"],0)
        self.assertEqual(self.room("chat",text="继续")["position"]["i"],1)

    def test_probe_and_separate_prerequisite(self):
        q=self.room("quiz")["quiz"]
        self.room("answer",id=q["id"],choice=0)
        left=self.room("probe",id=q["id"],index=0)
        self.assertEqual(left["quiz"]["probe"],"comparison")
        self.assertIn("负数",left["skills"][0]["focus"])
        qq=self.room("quiz",topic="negative")["quiz"]
        after=self.room("answer",id=qq["id"],typed="-2.01")
        self.assertEqual(after["skills"][0]["level"],1)
        self.assertEqual(after["pending"][0]["id"],q["id"])
        self.room("resume",id=q["id"])
        right=self.room("probe",id=q["id"],index=1)
        self.assertEqual(right["quiz"]["probe"],"rule")
        self.assertIn("排除",right["skills"][0]["focus"])

    def test_review_after_completed_reading(self):
        q=self.room("quiz")["quiz"]
        self.room("reveal",id=q["id"])
        for i in range(6):
            self.f.lib.update(self.doc,i+1,"done",dict(index=i))
        proposal=self.f.draft()
        self.assertEqual(proposal["plan"][0]["minutes"],5)
        self.assertTrue(proposal["plan"][0]["review"])
        self.assertFalse(self.f.call()["plan"])

    def test_legacy_migration(self):
        import sqlite3
        from school import initial,room
        from contextlib import closing
        from materials import Library
        home=self.f.lib.db.parent/"legacy"
        home.mkdir()
        s=initial()
        c=room("旧课程",[])
        s["rooms"]["abc"]=c
        c["proof"].append(dict(status="独立通过",q="旧题"))
        path=home/"teachers.sqlite3"
        with closing(sqlite3.connect(path)) as db,db:
            db.execute("create table school(id integer primary key,body text)")
            db.execute("insert into school values(1,?)",(json.dumps(s),))
        before=path.read_bytes()
        migrated=School(Library(home)).call()["rooms"]["abc"]
        self.assertTrue(migrated["proof"][0]["legacy"])
        self.assertFalse(migrated["skills"])
        self.assertEqual(before,path.read_bytes())
