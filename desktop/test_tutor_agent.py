"""Teacher sessions, collaboration, scheduling and Pi tool calls against isolated providers."""
import base64
from dataclasses import replace
from datetime import datetime, timedelta
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import tempfile
from threading import Thread, Barrier
from concurrent.futures import ThreadPoolExecutor
import unittest
from unittest.mock import patch

import app
from desktop import Desktop
from model_settings import ModelSettings
from sample_course import deck
import tutor_agent


class TutorAgentTest(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(app,"ModelSettings",partial(ModelSettings,environ={"DSKEY":"fixture-agent"})))
        self.api = Desktop(home)
        self.home=home
        self.addCleanup(self.api._bots.close)
        self.api._school.simulated_time = datetime(2028,1,4,12)
        self.api._library.chunk(base64.b64encode(deck([
            ("构造型搜索","从自由变量开始。每次只确定一项，再检查能否满足约束。")
        ])),True)
        self.doc = self.api._library.ingest("运筹学习题.pptx",dict(goal="points",minutes=30,start="2028-01-04"))
        s=self.api.desk("enroll",dict(name="运筹学",ids=[self.doc["id"]],quick=True,cloud=False))
        self.k=s["selected"]
        self.call("profile",background="没学过组合优化",style="先讲例子")
        self.revision=self.api.model_status()["revision"]

    def call(self, op, **args):
        state=self.api.desk(op,dict(k=self.k,**args))
        self.assertNotIn("error",state)
        return state["rooms"][self.k]

    def enable(self, enabled=True):
        response=self.api.desk("modelChange",dict(revision=self.api.model_status()["revision"],
                               changes=dict(teachers=enabled,enabled=True)))
        self.assertEqual(response["status"]["teachers"],enabled)

    def test_setting_history_and_no_grade_from_explanation(self):
        with patch.object(self.api._bots.worker,"ask",side_effect=[
                dict(reply="把答题卡先空着，再一格一格填。"),dict(reply="先看第一格，其他格还可调整。"),
                ValueError("连接失败")]) as teacher:
            first=self.call("lesson")
            self.assertFalse(teacher.called)
            self.assertIn("本机",first["messages"][-1]["reason"])
            self.enable()
            with patch("lesson_steps.explain",side_effect=AssertionError("online template")):
                fixed=self.call("lesson",text="没看懂")
                self.assertIn("把答题卡先空着",fixed["messages"][-1]["text"])
                context=teacher.call_args.args[1]
                self.assertIn("没学过组合优化",str(context["lesson"]))
                self.assertIn("每次只确定一项",context["lesson"]["当前页原文"])
                self.assertIn("按这一轮的意图回应",context["prompt"])
                again=self.call("chat",text="还是没看懂")
            self.assertIn("把答题卡先空着",teacher.call_args.args[1]["history"][-1]["reply"])
            self.assertEqual(again["position"]["page"],fixed["position"]["page"])
            self.assertEqual(again["position"]["i"],fixed["position"]["i"])
            self.assertFalse(again["proof"])
            self.assertIn("error",self.api.desk("lesson",dict(k=self.k,text="没看懂")))
            self.assertEqual(self.call("get")["position"],again["position"])
            self.enable(False)
            self.call("lesson",text="没看懂")
            self.assertEqual(teacher.call_count,3)

    def add_stats(self):
        self.api._library.chunk(base64.b64encode(deck([("条件概率","条件概率描述已知事件发生后的概率。")])),True)
        doc=self.api._library.ingest("统计.pptx",dict(goal="points",minutes=30,start="2028-01-04"))
        return self.api.desk("enroll",dict(name="统计",ids=[doc["id"]],quick=True,cloud=False))["selected"]

    def reopen(self):
        self.api._bots.close()
        now=self.api._school.simulated_time
        self.api=Desktop(self.home)
        self.api._school.simulated_time=now
        self.addCleanup(self.api._bots.close)

    def test_switch_restart_scope_handoff_and_schedule(self):
        other=self.add_stats()
        self.enable()
        with patch.object(self.api._bots.worker,"ask",side_effect=[
            dict(reply="从空格开始",actions=dict(remember_focus=dict(note="先解释自由变量"))),
            dict(reply="先缩小样本空间"),
            dict(reply="请班主任协调",actions=dict(contact_homeroom=dict(reason="调整学习时间")))
        ]) as agent:
            self.call("lesson")
            self.assertNotIn("error",self.api.desk("lesson",dict(k=other)))
            self.assertNotIn("自由变量",str(agent.call_args.args[1]["lesson"]))
            self.assertEqual(agent.call_args.args[1]["history"],[])
            self.call("chat",text="今晚只有四十分钟")
            self.assertIn("从空格开始",str(agent.call_args.args[1]["history"]))
            self.assertNotIn("缩小样本",str(agent.call_args.args[1]))
        self.reopen()
        self.assertTrue(self.api.model_status()["teachers"])
        with patch.object(self.api._bots.worker,"ask",return_value=dict(reply="建议先学一门，看看草案。",
                          actions=dict(propose_plan=dict(minutes=40)))) as agent:
            self.api._bots.tick()
            self.api._bots.tick()
            self.assertEqual(agent.call_count,1)
            packet=agent.call_args.args[1]
            self.assertEqual(packet["session"],"home")
            self.assertNotIn("ask_subject",packet["actions"])
            self.assertEqual(len(packet["lesson"]["各科上报"]),2)
            self.assertNotIn("自由变量",str(packet))
            self.assertNotIn("今晚只有",str(packet))
        s=self.api.desk("get",{})
        self.assertEqual(s["plan"],[])
        self.assertEqual(s["proposal"]["today"],40)
        self.assertIn("周老师",s["rooms"]["home"]["messages"][-1]["reason"])
        confirmed=self.api.desk("approve",dict(id=s["proposal"]["id"]))
        self.assertEqual(confirmed["version"],1)
        self.assertTrue(confirmed["plan"])
        with patch.object(self.api._bots.worker,"ask",return_value=dict(reply="先看一个自由变量")) as agent:
            self.call("chat",text="接着来")
            self.assertEqual(agent.call_args.args[1]["lesson"]["上次教学便签（非证据）"],"先解释自由变量")
            self.assertIn("从空格开始",str(agent.call_args.args[1]["history"]))
            self.call("clear")
            self.call("chat",text="我重新开始")
            self.assertEqual(agent.call_args.args[1]["history"],[])

    def test_teacher_delegation_and_no_reply(self):
        self.enable()
        with patch.object(self.api._bots.worker,"ask",side_effect=[
                dict(reply="请周老师跟进",actions=dict(ask_subject=dict(course=self.k,reason="续学"))),
                dict(reply="NO_REPLY")]) as agent:
            self.assertNotIn("error",self.api.desk("chat",dict(k="home",text="请帮我安排")))
            before=self.call("get")["messages"]
            self.assertIsNone(self.api._bots.tick())
            self.assertEqual(self.call("get")["messages"],before)
            self.assertEqual(agent.call_count,2)
            context=agent.call_args.args[1]
            self.assertEqual(context["session"],self.k)
            self.assertNotIn("contact_homeroom",context["actions"])

    def test_tool_practice_and_due_review_no_forged_mastery(self):
        self.k=self.add_stats()
        self.enable()
        with patch.object(self.api._bots.worker,"ask",side_effect=[
                dict(reply="你来做这道题",actions=dict(start_practice={})),
                dict(reply="注意分母"),dict(reply="再核对一次"),dict(reply="今天独立再试一次。")]) as agent:
            r=self.call("chat",text="出道题试试")
            q=r["quiz"]["id"]
            self.call("hint",id=q)
            done=self.call("answer",id=q,typed="3/17")
            self.assertEqual(done["skills"][0]["level"],2)
            self.api._school.simulated_time+=timedelta(days=1,hours=8)
            self.api._bots.tick()
            self.assertEqual(agent.call_count,4)
            context=agent.call_args.args[1]
            self.assertIn("复",str(context["lesson"]["后台事件"]))
            self.assertTrue(self.call("get")["reviews"])
            self.api._bots.tick()
            self.assertEqual(agent.call_count,4)

    def test_open_exercise_restarts_without_fictitious_credit(self):
        self.enable()
        with patch.object(self.api._bots.worker,"ask",return_value=dict(reply="自编练习：请构造三人排座次的第一步。")):
            room=self.call("quiz")
            self.assertFalse(room["quiz"])
            self.assertIn("自编练习",room["messages"][-1]["reason"])
        self.reopen()
        with patch.object(self.api._bots.worker,"ask",return_value=dict(reply="第一步可以先选甲。")) as model:
            r=self.call("chat",text="应先给甲找座位")
            lesson=model.call_args.args[1]["lesson"]
            self.assertIn("三人排座次",lesson["最近自编练习（开放讨论，先看本轮意图）"])
            self.assertFalse(r["proof"])

    def test_followup_rechecks_time_mute_and_failure_budget(self):
        self.enable()
        now=self.api._school.simulated_time
        with patch.object(self.api._bots.worker,"ask",return_value=dict(reply="稍后再看",
                actions=dict(schedule_followup=dict(after_minutes=30,reason="未解卡点")))):
            self.call("chat",text="过半小时提醒我")
        self.reopen()
        with patch.object(self.api._bots.worker,"ask",side_effect=ValueError("断网")) as worker:
            self.api._bots.tick()
            self.call("mute")
            self.api._school.simulated_time=now+timedelta(minutes=30)
            self.api._bots.tick()
            worker.assert_not_called()
            self.call("mute")
            self.api._bots.tick()
            self.api._bots.tick()
            self.assertEqual(worker.call_count,1)
            self.api._school.simulated_time+=timedelta(minutes=6)
            self.api._bots.tick()
            self.assertEqual(worker.call_count,2)
            self.assertIn("本机提醒",self.call("get")["messages"][-1]["reason"])

    def test_reject_invalid_effect_or_stale_commit(self):
        self.enable()
        with patch.object(self.api._bots.worker,"ask",return_value=dict(reply="已确认",actions=dict(approve={}))):
            self.assertIn("error",self.api.desk("lesson",dict(k=self.k)))
        self.assertIsNone(self.call("get")["position"])
        def race(*args,**kwargs):
            self.call("clear")
            return dict(reply="过期内容")
        with patch.object(self.api._bots.worker,"ask",side_effect=race):
            self.assertIn("error",self.api.desk("lesson",dict(k=self.k)))
        self.assertFalse(self.call("get")["messages"])

    @unittest.skipUnless(shutil.which("node") and (tutor_agent.AGENT.parent/"node_modules").exists(),"Pi dev modules unavailable")
    def test_pi_tools_and_concurrent_teachers_over_openai_stream(self):
        requests=[]
        concurrent=Barrier(3)
        class Provider(BaseHTTPRequestHandler):
            def log_message(self,*args):
                pass
            def do_POST(self):
                payload=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests.append(payload)
                self.send_response(200)
                self.send_header("Content-Type","text/event-stream")
                self.end_headers()
                tag=next((s for s in ("并行测试一","并行测试二","并行测试三") if s in str(payload["messages"][-1])),"")
                if tag:
                    concurrent.wait(timeout=8)
                if len(requests)==1:
                    delta={"role":"assistant","tool_calls":[{
                        "index":0,"id":"call_context","type":"function",
                        "function":{"name":"read_study_context","arguments":'{"section":"learning_evidence"}'}
                    },{
                        "index":1,"id":"call_skill","type":"function",
                        "function":{"name":"load_skill","arguments":'{"skill":"deep-inquiry"}'}
                    },{
                        "index":2,"id":"call_note","type":"function",
                        "function":{"name":"remember_focus","arguments":'{"note":"先弄清空格的意思"}'}
                    }]}
                    reason="tool_calls"
                else:
                    delta={"role":"assistant","content":tag or "把空表格一项一项填上，每次填完就检查有没有违反约束。"}
                    reason="stop"
                chunk={"id":"fixture","object":"chat.completion.chunk","created":1,"model":"deepseek-flash",
                       "choices":[{"index":0,"delta":delta,"finish_reason":reason}]}
                self.wfile.write(("data: "+json.dumps(chunk)+"\n\ndata: [DONE]\n\n").encode())
        server=ThreadingHTTPServer(("127.0.0.1",0),Provider)
        self.addCleanup(server.server_close)
        worker=Thread(target=server.serve_forever,daemon=True)
        worker.start()
        self.addCleanup(server.shutdown)
        self.enable()
        self.api._connection=replace(self.api._connection,endpoint=f"http://127.0.0.1:{server.server_port}/v1/chat/completions")
        room=self.call("lesson")
        self.assertIn("把空表格一项一项填上",room["messages"][-1]["text"],room["messages"][-1])
        self.assertTrue(room["messages"][-1]["botReply"])
        self.assertEqual(len(requests),2)
        self.assertTrue(any(m["role"]=="tool" and "最近作答" in m["content"] for m in requests[1]["messages"]))
        self.assertFalse(room["proof"])
        self.assertTrue(any(m["role"]=="tool" and "Deep Inquiry" in m["content"] for m in requests[1]["messages"]))
        pid=self.api._bots.worker.process.pid
        stats=self.add_stats()
        for k in (stats,"home",self.k):
            self.assertNotIn("error",self.api.desk("chat",dict(k=k,text="怎么开始？")))
            self.assertEqual(pid,self.api._bots.worker.process.pid)
        self.assertIn("先弄清空格的意思",str(requests[-1]))
        self.assertNotIn("构造型搜索",str(requests[2]))
        self.assertNotIn("构造型搜索",str(requests[3]))
        self.assertTrue(any(m["role"]=="assistant" and "空表格" in m["content"] for m in requests[-1]["messages"]))

        with ThreadPoolExecutor(max_workers=3) as pool:
            jobs={k:pool.submit(self.api.desk,"chat",dict(k=k,text="并行测试"+tag))
                  for k,tag in zip((stats,"home",self.k),"一二三")}
            for (k,job),tag in zip(jobs.items(),"一二三"):
                result=job.result(timeout=18)
                self.assertNotIn("error",result)
                self.assertTrue(result["rooms"][k]["messages"][-1]["text"].endswith("并行测试"+tag))
            self.assertEqual(pid,self.api._bots.worker.process.pid)


if __name__=="__main__":
    unittest.main()
