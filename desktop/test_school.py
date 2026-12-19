import unittest, tempfile, io, base64
from datetime import datetime,timedelta
from pathlib import Path
from pptx import Presentation
from materials import Library
from school import School,clock,initial,notice
from follow import locate

class TestSchool(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.lib=Library(Path(tmp.name))
        self.school=School(self.lib)
        self.now=datetime(2027,1,4,18)
        self.a=self.enroll("高级运筹学")
        self.b=self.enroll("计量经济学")

    def call(self,op="get",**kw):return self.school.call(op,kw,self.now)

    def file(self,name):
        ppt=Presentation()
        for line in [name,"黄金分割法","区间取舍"]:
            s=ppt.slides.add_slide(ppt.slide_layouts[1])
            s.shapes.title.text=line
            s.placeholders[1].text="单峰函数的性质"
        b=io.BytesIO();ppt.save(b)
        self.lib.chunk(base64.b64encode(b.getvalue()),True)
        return self.lib.ingest(name+".pptx",dict(goal="points",start="2027-01-04",minutes=30))["id"]

    def enroll(self,name):
        return self.call("enroll",ids=[self.file(name)],name=name)["selected"]

    def draft(self):return self.call("draft",minutes=60,today=30)["proposal"]

    def test_enroll(self):
        ids=[self.file(str(n)) for n in range(6)]
        self.call("enroll",k=self.a,ids=ids+[ids[0]])
        s=self.call()
        self.assertEqual(len(s["rooms"][self.a]["ids"]),7)
        with self.assertRaises(ValueError):self.call("enroll",k=self.b,ids=ids)

    def test_confirm_only(self):
        p=self.call("chat",k=self.b,text="今晚只剩半小时")["proposal"]
        self.assertEqual(sum(t["minutes"] for t in p["plan"] if t["start"][:10]=="2027-01-04"),30)
        self.assertEqual(self.call()["plan"],[])
        self.assertEqual(self.call("reject",id=p["id"])["plan"],[])
        p=self.draft()
        s=self.call("approve",id=p["id"])
        self.assertEqual(s["plan"],p["plan"])
        with self.assertRaises(ValueError):self.call("approve",id=p["id"])

    def test_stale(self):
        p=self.draft()
        self.lib.update(p["plan"][0]["doc"],1,"done",dict(index=0))
        with self.assertRaises(ValueError):self.call("approve",id=p["id"])
        self.assertIsNone(self.call()["proposal"])
        self.assertEqual(self.call()["plan"],[])

    def test_deadline(self):
        self.call("course",k=self.b,exam="2027-01-04T19:18",due="",scope="全部")
        p=self.draft()
        self.assertEqual(p["gaps"][self.b],18)
        self.assertEqual(p["plan"][0]["k"],self.b)
        self.assertTrue(all(a["end"]<=b["start"] for a,b in zip(p["plan"],p["plan"][1:])))

    def test_proof(self):
        q=self.call("quiz",k=self.a)["rooms"][self.a]["quiz"]
        self.assertNotIn("answer",q)
        self.call("hint",k=self.a,id=q["id"])
        s=self.call("answer",k=self.a,id=q["id"],choice=1)
        self.assertEqual(s["rooms"][self.a]["proof"][0]["status"],"辅助完成")
        ref=s["rooms"][self.a]["next"]
        self.assertTrue(self.call("follow",k=self.a,repeat=True,**ref))
        self.assertFalse(self.call("follow",k=self.a,repeat=True,**ref))
        q2=self.call("quiz",k=self.a)["rooms"][self.a]["quiz"]
        self.assertNotEqual(q["q"],q2["q"])
        s=self.call("answer",k=self.a,id=q2["id"],choice=0)
        self.assertEqual(s["rooms"][self.a]["proof"][-1]["status"],"独立通过")
        self.assertFalse(s["rooms"][self.b]["proof"])

    def test_delivery(self):
        p=self.draft()
        self.call("approve",id=p["id"])
        self.now+=timedelta(hours=1)
        self.assertEqual(self.call("tick")[0],self.a)
        self.assertFalse(self.call("tick"))
        self.now+=timedelta(minutes=7)
        self.assertFalse(self.call("tick"))
        self.assertEqual(self.call()["rooms"]["home"]["messages"][-1]["action"],"draft")
        self.assertEqual(self.call()["version"],1)

    def test_quiet(self):
        for key in ("alerts","enabled"):
            s=initial();s["settings"][key]=False
            self.assertFalse(notice(s,"home","x","test","","",self.now))
        self.assertFalse(notice(initial(),"home","x","test","","",self.now.replace(hour=23)))

    def test_match(self):
        pages=[["第1讲","黄金分割法与区间缩小的条件"],["第2讲","线性回归模型的选择"]]
        self.assertEqual(locate("黄 金 分 割 法与 区 间 缩 小",pages),1)
        self.assertIsNone(locate("测试",pages))

    def test_fill(self):
        from quizbank import blanks
        line="多元线性回归模型的参数估计"
        text,word=next(blanks(line))
        self.assertIn("____",text)
        self.assertEqual(text.replace(" ____ ",word),"原文填空 · "+line)

    def test_rest_day(self):
        p=self.call("draft",exceptions="2027-01-04 19:00 0",today=30)["proposal"]
        self.assertEqual(p["plan"][0]["start"],"2027-01-05T19:00")

    def test_excluded(self):
        ids=self.call()["rooms"][self.a]["ids"]
        self.call("course",k=self.a,due="",exam="",scope="仅阅读",excluded=ids)
        self.assertTrue(all(t["k"]!=self.a for t in self.draft()["plan"]))

    def test_retest(self):
        q=self.call("quiz",k=self.a)["rooms"][self.a]["quiz"]
        self.call("answer",k=self.a,id=q["id"],choice=0)
        self.now+=timedelta(days=1,hours=1)
        self.assertEqual(self.call("tick")[0],self.a)
        self.assertFalse(self.call("tick"))
