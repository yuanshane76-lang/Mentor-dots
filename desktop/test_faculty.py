"""Cross-room exchanges, consent, real SQLite history and synthetic model replies."""
from pathlib import Path
from datetime import datetime, timedelta
import base64
import json
import tempfile
import unittest
from unittest.mock import patch

from desktop import Desktop
from sample_course import deck
from faculty import Bid, coordinate
from syllabus import AUTHOR, REVIEWER


class Team(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path=Path(temp.name)
        self.now=datetime(2027,1,4,8)
        self.restart()
        first=self.add("第1讲",[("条件概率","先修知识：样本空间"),("Sample space","样本取值的全集。")])
        second=self.add("第2讲",[("Conditional Probability","先修知识：样本空间"),("Sample space","样本取值的全集。")])
        self.a=self.call("enroll",name="统计",ids=[first,second])["selected"]
        foreign=self.add("运筹备考",[("黄金分割法","机密案例甲")])
        self.b=self.call("enroll",name="运筹",ids=[foreign])["selected"]

    def restart(self):
        self.api=Desktop(self.path,False)
        self.api._model="fake"
        self.api._school.simulated_time=self.now

    def call(self,op="get",**args):
        result=self.api.desk(op,args)
        self.assertNotIn("error",result)
        return result

    def add(self,name,slides):
        lib=self.api._library
        raw=deck(slides)
        lib.chunk(base64.b64encode(raw),True)
        return lib.ingest(name+".pptx",dict(goal="points",start="2027-01-04",minutes=30))["id"]

    def test_interleaved_uploads_and_incomplete_stream(self):
        lib=self.api._library
        one=deck([("甲页标题","甲正文")])
        two=deck([("乙页标题","乙正文")])
        opts=dict(goal="points",start="2027-01-04",minutes=30)
        a,b=[lib.chunk(base64.b64encode(data[:100]),True,"",0) for data in (one,two)]
        self.assertNotEqual(a,b)
        with self.assertRaises(ValueError):lib.chunk("YQ==",False,a,99)
        lib.chunk(base64.b64encode(two[100:]),False,b,100)
        lib.chunk(base64.b64encode(one[100:]),False,a,100)
        for token,name,data in [(b,"乙",two),(a,"甲",one)]:
            uid=lib.ingest(name+".pptx",opts,transfer=token,size=len(data))["id"]
            self.assertEqual(lib.source(uid,1)["lines"][0],name+"页标题")
            with self.assertRaises(ValueError):lib.ingest(name+".pptx",opts,transfer=token,size=len(data))
        token=lib.chunk("YQ==",True,"",0)
        with self.assertRaises(ValueError):lib.ingest("a.pptx",opts,transfer=token,size=32)

    def test_ask_another_teacher_and_return_after_restart(self):
        self.call("chat",k=self.a,text="今天能学半小时还是一小时还不确定")
        self.call("chat",k=self.b,text="请解释黄金分割法")
        self.restart()
        p=self.call("chat",k=self.a,text="四十分钟")["proposal"]
        self.assertEqual((p["source"],p["today"]),(self.a,40))
        self.assertNotIn("机密案例甲",str(p["team"]))
        self.assertNotIn("四十分钟",str(p["team"]))
        self.assertEqual(p["plan"][0]["page"],2)
        self.assertEqual(p["plan"][0]["title"],"Sample space")

    def test_timeout_and_cross_subject_answer(self):
        self.call("chat",k=self.a,text="今天能学半小时还是一小时还不确定")
        self.assertIsNone(self.call("chat",k=self.b,text="四十分钟")["proposal"])
        self.api._school.simulated_time+=timedelta(minutes=16)
        self.assertIsNone(self.call("chat",k=self.a,text="四十分钟")["proposal"])

    def test_dedup_opt_in_only_and_mixed_goals(self):
        full=self.call("draft")["proposal"]
        opts=dict(k=self.a,exam="",due="",scope="",combine=True)
        self.call("course",**opts)
        short=self.call("draft")["proposal"]
        self.assertEqual(full["team"]["reports"][0]["combined"],0)
        self.assertEqual(short["team"]["reports"][0]["combined"],1)
        self.assertEqual(len(full["plan"])-len(short["plan"]),2)
        self.assertTrue(all(d["done"]==0 for d in self.call()["docs"].values()))
        second=self.call()["rooms"][self.a]["ids"][1]
        self.api._library.update(second,1,"configure",dict(goal="exam",start="2027-01-04",minutes=30))
        self.assertEqual(self.call("draft")["proposal"]["team"]["reports"][0]["combined"],0)

    def test_receipt_when_first_added_then_removed(self):
        p=self.call("draft")["proposal"]
        self.assertNotIn("receipt",self.call()["rooms"][self.b])
        s=self.call("approve",id=p["id"])
        self.assertGreater(s["rooms"][self.b]["receipt"]["added"],0)
        self.call("course",k=self.b,exam="",due="",scope="",excluded=s["rooms"][self.b]["ids"])
        change=self.call("draft")["proposal"]
        self.call("reject",id=change["id"])
        self.assertEqual(self.call()["coordination"],s["coordination"])
        change=self.call("draft")["proposal"]
        current=self.call("approve",id=change["id"])
        self.assertGreater(current["rooms"][self.b]["receipt"]["removed"],0)
        self.assertIn("error",self.api.desk("approve",dict(id=change["id"])))
        self.restart()
        self.assertEqual(self.call()["coordination"],current["coordination"])

    def test_teacher_veto_and_earlier_retest(self):
        d=datetime(2027,1,4,8)
        blocks=[[d,d+timedelta(minutes=9)],[d+timedelta(days=1),d+timedelta(days=1,minutes=10)]]
        review=Bid("B","9999",(("quiz",5,True),))
        for end,expected in [("2027-01-04T08:10","protected"),("2027-01-10T08:10","review")]:
            normal=Bid("A",end,(("task",8,False),))
            rows,gaps,mode=coordinate([normal,review],blocks)
            self.assertEqual(mode,expected)
            self.assertEqual(rows[0][0],"B" if mode=="review" else "A")
            self.assertFalse(gaps)

    def test_teach_point_preserves_quiz_and_course(self):
        g=self.call("courseMap",k=self.a)
        ref=g["graph"]["nodes"][0]["refs"][1]
        args=dict(ref,revision=g["revision"],k=self.a)
        room=self.call("teachPoint",**args)["rooms"][self.a]
        self.assertEqual(room["position"]["doc"],ref["doc"])
        self.assertIn(ref["quote"],room["messages"][-1]["text"])
        self.assertIn("error",self.api.desk("teachPoint",dict(args,k=self.b)))
        q=self.call("quiz",k=self.a)["rooms"][self.a]["quiz"]
        self.assertIn("error",self.api.desk("teachPoint",args))
        self.assertEqual(self.call()["rooms"][self.a]["quiz"]["id"],q["id"])

    def preview(self,limit=1):
        return self.call("mapPreview",k=self.a,limit=limit)

    def author(self,data):
        return json.dumps(dict(notes=[dict(id=n["id"],quote=n["sources"][0]["quote"],
                                      summary="核对当前知识点的适用条件。") for n in data]))

    def simulated(self,key,payload):
        role,body=[v["content"] for v in payload["messages"]]
        if role==AUTHOR:return self.author(json.loads(body))
        self.assertEqual(role,REVIEWER)
        return json.dumps({"accept":[0]})

    def test_model_scoped_veto_persistence_append_and_replay(self):
        self.call("scratch",k=self.a,text="未发送的个人草稿",revision=0)
        p=self.preview()
        request=dict(k=self.a,index=0,consent=p["consent"])
        with patch("app.infer",side_effect=self.simulated) as fake:
            self.assertIn("error",self.api.desk("mapReview",dict(request,k=self.b)))
            self.assertIn("error",self.api.desk("mapReview",dict(request,index=2)))
            self.assertFalse(fake.called)
            response=self.call("mapReview",**request)
            self.assertEqual(response["review"]["noted"],1)
            self.assertGreater(response["review"]["vetoed"],0)
            self.assertIn("error",self.api.desk("mapReview",request))
            self.assertEqual(fake.call_count,2)
            self.assertEqual(json.loads(fake.call_args_list[0].args[1]["messages"][1]["content"]),p["groups"][0])
            for forbidden in ("个人草稿","机密案例甲","第1讲.pptx","运筹备考"):
                self.assertNotIn(forbidden,str(fake.call_args_list))
        self.restart()
        self.assertEqual(len(self.call("courseMap",k=self.a)["graph"]["checked"]),1)
        self.assertLess(len(self.preview()["groups"][0]),len(p["groups"][0]))
        extra=self.add("追加",[("Bias and variance","说明估计量的性质。")])
        self.call("enroll",k=self.a,ids=[extra])
        g=self.call("courseMap",k=self.a)
        self.assertEqual(g["graph"]["retained"],1)
        self.assertEqual(self.call("resetMap",k=self.a,revision=g["revision"])["graph"].get("checked",[]),[])
        self.assertFalse(self.call()["rooms"][self.a]["proof"])

    def test_veto_all_is_not_coverage(self):
        p=self.preview()
        with patch("app.infer",side_effect=[self.author(p["groups"][0]),'{"accept":[]}']):
            result=self.call("mapReview",k=self.a,consent=p["consent"],index=0)
        self.assertEqual(result["review"]["noted"],0)
        self.assertEqual(self.preview()["groups"],p["groups"])

    def test_archive_even_when_restored_revokes_and_old_revision_fails(self):
        p=self.preview()
        self.call("archive",k=self.a)
        self.call("archive",k=self.a)
        with patch("app.infer") as model:
            self.assertIn("error",self.api.desk("mapReview",dict(k=self.a,index=0,consent=p["consent"])))
            p=self.preview()
            self.call("clear",k=self.a)
            self.assertIn("error",self.api.desk("mapReview",dict(k=self.a,index=0,consent=p["consent"])))
            model.assert_not_called()

    def test_stop_before_reviewer_and_model_timeout(self):
        p=self.preview()
        args=dict(k=self.a,consent=p["consent"],index=0)
        review=self.api._review
        original=review._validate
        calls=[]
        def interrupt(*a):
            calls.append(True)
            if len(calls)==2:self.call("mapStop",k=self.a,consent=p["consent"])
            return original(*a)
        with patch.object(review,"_validate",side_effect=interrupt),patch("app.infer",side_effect=self.simulated) as model:
            self.assertIn("error",self.api.desk("mapReview",args))
            self.assertEqual(model.call_count,1)
        p=self.preview()
        with patch("app.infer",side_effect=[self.author(p["groups"][0]),TimeoutError()]):
            self.assertIn("error",self.api.desk("mapReview",dict(args,consent=p["consent"])))
        self.assertNotIn("checked",self.call("courseMap",k=self.a)["graph"])

    def test_vetoed_batch_cannot_block_unseen_topics(self):
        key=self.add("追加",[(f"回归系数 {i}","核对模型假设。") for i in range(32)])
        self.call("enroll",k=self.a,ids=[key])
        first=self.preview()
        with patch("app.infer",side_effect=[self.author(first["groups"][0]),'{"accept":[]}']):
            self.call("mapReview",k=self.a,index=0,consent=first["consent"])
        second=self.preview()
        self.assertTrue({n["id"] for n in first["groups"][0]}.isdisjoint(n["id"] for n in second["groups"][0]))

    def test_partial_batch_recovery_after_restart(self):
        big=self.add("追加",[(f"风险度量 {i}","分析金融统计中的实际假设。") for i in range(32)])
        self.call("enroll",k=self.a,ids=[big])
        p=self.preview(0)
        self.assertGreater(len(p["groups"]),1)
        args=dict(k=self.a,consent=p["consent"],index=0)
        with patch("app.infer",side_effect=[self.author(p["groups"][0]),'{"accept":[0]}',TimeoutError()]):
            self.assertFalse(self.call("mapReview",**args)["done"])
            self.assertIn("error",self.api.desk("mapReview",dict(args,index=1)))
        self.restart()
        self.assertEqual(len(self.call("courseMap",k=self.a)["graph"]["checked"]),1)

if __name__=="__main__":unittest.main()
