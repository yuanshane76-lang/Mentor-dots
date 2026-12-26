"""Teacher sessions, collaboration, scheduling and MCP calls against isolated providers."""
import base64
from dataclasses import replace
from datetime import datetime, timedelta
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
from threading import Thread, Barrier, Event
import time
from concurrent.futures import ThreadPoolExecutor
import unittest
from unittest.mock import patch

import app
from desktop import Desktop
from model_settings import ModelSettings
from sample_course import deck
from test_learning_model_flow import SOURCE, lesson as model_lesson, short_tool_name


class TutorAgentTest(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(app,"ModelSettings",partial(ModelSettings,environ={"DSKEY":"fixture-agent"})))
        self.api = Desktop(home)
        self.assertTrue(self.api.model_status()["teachers"])
        self.home=home
        self.addCleanup(self.api._bots.close)
        self.api._school.simulated_time = datetime(2028,1,4,12)
        self.api._library.chunk(base64.b64encode(deck([
            ("构造型搜索","从自由变量开始。每次只确定一项，再检查能否满足约束。")
        ])),True)
        self.doc = self.api._library.ingest("运筹学习题.pptx",dict(goal="points",minutes=30,start="2028-01-04"))
        s=self.api._school.call("enroll",dict(name="运筹学",ids=[self.doc["id"]]))
        self.k=s["selected"]
        self.call("profile",background="没学过组合优化",style="先讲例子")
        self.revision=self.api.model_status()["revision"]

    def call(self, op, **args):
        state=self.api.desk(op,dict(k=self.k,**args))
        self.assertNotIn("error",state)
        return state["rooms"][self.k]

    def enable(self, enabled=True):
        response=self.api.desk("modelChange",dict(revision=self.api.model_status()["revision"],
                               changes=dict(enabled=enabled)))
        self.assertEqual(response["status"]["teachers"],enabled)

    def test_setting_history_and_no_grade_from_explanation(self):
        self.enable(False)
        with patch.object(self.api._bots.worker,"ask",side_effect=[
                dict(reply="把答题卡先空着，再一格一格填。"),dict(reply="先看第一格，其他格还可调整。"),
                ValueError("连接失败")]) as teacher:
            blocked=self.api.desk("lesson",dict(k=self.k))
            self.assertIn("模型设置",blocked["error"])
            self.assertFalse(teacher.called)
            self.api._school.call("lesson",dict(k=self.k))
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
            self.assertIn("模型设置",self.api.desk("lesson",dict(k=self.k,text="没看懂"))["error"])
            self.assertEqual(teacher.call_count,3)

    def test_reexplanation_keeps_the_original_lesson_after_an_off_topic_attempt(self):
        title = "给自由变量先定一个值"
        original = "先挑一个还没有定下来的变量，给它一个值，然后检查其他变量还有哪些合法选择。"
        with patch.object(self.api._bots.worker,"ask",side_effect=[
                dict(reply=f"## {title}\n\n{original}"),
                dict(reply="## 约束有几条\n\n先来看旁边的约束数量。"),
                dict(reply="想成先挑一个空格填数，再看别的空格还能填什么。")]) as teacher:
            started = self.call("lesson")
            self.call("lesson",text="没看懂")
            first_help = teacher.call_args.args[1]
            helped = self.call("chat",text="还是没懂")
            second_help = teacher.call_args.args[1]
        for context in (first_help, second_help):
            self.assertEqual(context["lesson"]["原讲解"], {"知识点":title,"内容":original})
            self.assertNotIn("当前小点",context["lesson"])
            self.assertNotIn("后续原文边界",context["lesson"])
            self.assertIn("每次只确定一项",context["supplement"]["current_page"])
        self.assertEqual(second_help["history"][-1]["topic"], "约束有几条")
        self.assertEqual(helped["position"], dict(started["position"], scaffold=2))
        self.assertEqual(helped["messages"][-1]["lessonTopic"], title)
        self.assertFalse(helped["proof"])

    def test_existing_enabled_model_ignores_obsolete_teacher_switch(self):
        self.enable()
        path = self.home / "model-settings.json"
        saved = json.loads(path.read_text(encoding="utf8"))
        saved["teachers"] = False
        path.write_text(json.dumps(saved), encoding="utf8")
        self.reopen()
        self.assertTrue(self.api.model_status()["teachers"])
        with patch.object(self.api._bots.worker, "ask", return_value=dict(reply="先用一个具体的例子。")) as teacher:
            room = self.call("lesson")
        teacher.assert_called_once()
        self.assertTrue(room["messages"][-1]["botReply"])
        self.assertNotIn("teachers", self.api.desk("modelOptions", {})["settings"])

    def add_stats(self):
        self.api._library.chunk(base64.b64encode(deck([("条件概率","条件概率描述已知事件发生后的概率。")])),True)
        doc=self.api._library.ingest("统计.pptx",dict(goal="points",minutes=30,start="2028-01-04"))
        return self.api._school.call("enroll",dict(name="统计",ids=[doc["id"]]))["selected"]

    def reopen(self, *, local_testing=False):
        self.api._bots.close()
        now=self.api._school.simulated_time
        self.api=Desktop(self.home, local_testing=local_testing)
        self.api._school.simulated_time=now
        self.addCleanup(self.api._bots.close)

    def test_switch_restart_scope_handoff_and_schedule(self):
        other=self.add_stats()
        self.enable()
        with patch.object(self.api._bots.worker,"ask",side_effect=[
            dict(reply="从空格开始",actions=dict(remember_focus=dict(note="先解释自由变量"))),
            dict(reply="先缩小样本空间"),
            dict(reply="请 Mentor 协调",actions=dict(contact_homeroom=dict(reason="调整学习时间")))
        ]) as agent:
            self.call("lesson")
            self.assertNotIn("error",self.api.desk("lesson",dict(k=other)))
            self.assertNotIn("自由变量",str(agent.call_args.args[1]["lesson"]))
            self.assertEqual(agent.call_args.args[1]["history"],[])
            self.call("chat",text="今晚只有四十分钟，帮我调整今晚的学习日程")
            self.assertIn("从空格开始",str(agent.call_args.args[1]["history"]))
            self.assertNotIn("缩小样本",str(agent.call_args.args[1]))
        self.reopen(local_testing=True)
        self.assertTrue(self.api.model_status()["teachers"])
        with patch.object(self.api._bots.worker,"ask",return_value=dict(reply="建议先学一门，看看草案。",
                          actions=dict(propose_plan=dict(minutes=40)))) as agent:
            self.api._bots.tick()
            self.api._bots.tick()
            self.assertEqual(agent.call_count,1)
            packet=agent.call_args.args[1]
            self.assertEqual(packet["session"],"home")
            self.assertNotIn("ask_subject",packet["actions"])
            self.assertEqual(len(packet["lesson"]["学习主题"]),2)
            self.assertNotIn("自由变量",str(packet))
            self.assertNotIn("今晚只有",str(packet))
        s=self.api.desk("get",{})
        self.assertEqual(s["plan"],[])
        self.assertEqual(s["proposal"]["today"],40)
        self.assertIn(s["rooms"][self.k]["displayName"],s["rooms"]["home"]["messages"][-1]["reason"])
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
        messages = self.call("get")["messages"]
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
            self.assertEqual(self.call("get")["messages"],messages)

    def test_notes_survive_six_turn_window_and_can_be_revised_or_forgotten(self):
        self.enable()
        with patch.object(self.api._bots.worker,"ask",return_value=dict(reply="换个例子。")) as ask:
            self.call("chat",text="没有看懂变量的自由状态")
            for _ in range(7):
                self.call("chat",text="举另一种例子")
            self.assertNotIn("自由状态",str(ask.call_args.args[1]["history"]))
        self.reopen()
        with patch.object(self.api._bots.worker,"ask",return_value=dict(reply="再做一个判断。")) as ask:
            self.call("chat",text="我之前卡在哪里？")
            self.assertIn("自由状态",str(ask.call_args.args[1]["lesson"]))
            def notes():return self.api.desk("portrait",{})["courses"][0]["notes"]
            row=notes()[0]
            self.call("reviseNote",id=row["id"],text="手动纠正的学习困难")
            self.assertIn("error",self.api.desk("reviseNote",dict(k=self.k,id=row["id"],text="")))
            self.call("chat",text="再来")
            packet=ask.call_args.args[1]
            self.assertIn("手动纠正",str(packet["lesson"]))
            self.assertNotIn("自由状态",str(packet))
            self.call("reviseNote",id=notes()[0]["id"],text="")
            self.assertFalse(notes())
            r=self.call("chat",text="继续吧")
            self.assertNotIn("手动纠正",str(ask.call_args.args[1]))
            self.assertFalse(r["proof"])

    def test_unresolved_followup_due_once_after_restart(self):
        self.enable()
        with patch.object(self.api._bots.worker,"ask",return_value=dict(reply="换一个比喻。")):
            for _ in range(2):
                self.call("lesson",text="没看懂")
        self.reopen()
        with patch.object(self.api._bots.worker,"ask",return_value=dict(reply="可以试试昨天的问题吗？")) as worker:
            self.api._bots.tick()
            worker.assert_not_called()
            self.api._school.simulated_time+=timedelta(days=1,hours=8)
            self.api._bots.tick()
            self.api._school.simulated_time+=timedelta(minutes=6)
            self.api._bots.tick()
            self.assertEqual(worker.call_count,1)
            self.assertEqual(worker.call_args.args[1]["lesson"]["后台事件"]["原因"],"未解卡点")
            self.assertFalse(self.call("get")["proof"])

    def test_no_followup_after_self_report_or_forgetting_note(self):
        self.enable()
        with patch.object(self.api._bots.worker,"ask",return_value=dict(reply="再看这个例子。")) as worker:
            for forget in (False,True):
                for _ in range(2):
                    self.call("lesson",text="没听懂")
                if forget:
                    note=self.api.desk("portrait",{})["courses"][0]["notes"][0]
                    self.call("reviseNote",id=note["id"],text="")
                else:
                    self.call("chat",text="我懂了")
                worker.reset_mock()
                self.api._school.simulated_time=(self.api._school.simulated_time+timedelta(days=1)).replace(hour=20)
                self.api._bots.tick()
                worker.assert_not_called()
                self.assertFalse(self.call("get")["proof"])

    def test_prerequisite_search_prioritizes_verified_edges_and_bounds_sources(self):
        from lesson_memory import related_sources
        docs={key:dict(name=key,paused=False) for key in "abcde"}
        c=dict(ids=list(docs),excluded=["e"])
        docs["d"]["paused"]=True
        graph=dict(nodes=[dict(id=key,label="基础",refs=[dict(doc=key,page=1,quote="自由变量")])
                          for key in docs],edges=[dict(before="c",after="a")])
        rows=related_sources(c,docs,graph,dict(doc="a",page=1),"自由变量","还没看懂")
        self.assertEqual([(r["doc"],r["kind"]) for r in rows],[("c","先修"),("b","相关")])

    def test_steps_have_no_grade_and_invalid_or_excess_steps_are_rejected(self):
        self.enable()
        demo=dict(title="决策",steps=["从未定开始","确定第一项"])
        with patch.object(self.api._bots.worker,"ask",return_value=dict(reply="试试",actions=dict(show_steps=demo))):
            r=self.call("lesson")
            self.assertEqual(r["messages"][-1]["demo"],demo)
            self.assertFalse(r["proof"])
            for bad in [[],["只有一步"],["太长"]*7,[{},1]]:
                demo["steps"]=bad
                self.assertIn("error",self.api.desk("lesson",dict(k=self.k,text="没看懂")))

    def test_teaching_thought_and_figure_stream_and_persist(self):
        self.enable()
        turn = "7"*32
        payload = dict(topic="给自由变量赋值前的约束检查", approach="先区分自由变量，再解释选择过程。",
                       layout="flow", title="从空格到可行解",
                       labels=["自由变量", "选择并赋值", "核对约束"], notes=["尚未决定", "固定一个分量", "保留可行选择"])
        expected = {"topic":payload["topic"], "approach":payload["approach"], "figure":{"layout":"flow", "title":payload["title"],
                    "nodes":[dict(label=label, note=note) for label, note in zip(payload["labels"], payload["notes"])]}}

        def explain(_connection, context, *, event, delta, **_kwargs):
            self.assertIn("present_lesson", context["actions"])
            event(dict(kind="start", call="diagram", name="present_lesson"))
            event(dict(kind="end", call="diagram", status="done", presentation=payload))
            delta("## 给自由变量", False)
            partial = self.api.desk("teacherActivity", dict(k=self.k, clientTurn=turn))
            self.assertEqual(partial["text"],"")
            delta("赋值前的约束检查\n\n固定一个分量前，先检查剩下的空格还有没有可行填法。", False)
            activity = self.api.desk("teacherActivity", dict(k=self.k, clientTurn=turn))
            self.assertEqual(activity["presentation"], expected)
            self.assertEqual(activity["lessonSource"]["page"], 1)
            self.assertEqual(activity["lessonTopic"],payload["topic"])
            self.assertTrue(activity["text"].startswith("固定一个分量前"))
            return dict(reply="## "+payload["topic"]+"\n\n"+activity["text"], actions={"present_lesson":payload})

        with patch.object(self.api._bots.worker,"ask",side_effect=explain):
            self.call("chat", text="继续", clientTurn=turn)
        result = self.call("get")
        message = result["messages"][-1]
        self.assertEqual(message["presentation"], expected)
        self.assertEqual(message["lessonTopic"],payload["topic"])
        self.assertEqual(message["lessonSource"], dict(name="运筹学习题.pptx", doc=self.doc["id"], page=1))
        self.assertTrue(message["text"].startswith("固定一个分量前"))
        self.assertFalse(result["proof"])
        position = result["position"]
        invalid = dict(payload, notes=["不完整的节点说明"])
        with patch.object(self.api._bots.worker,"ask",return_value=dict(reply="## 赋值前先核对约束\n\n停在给自由变量赋值前的检查。", actions={"present_lesson":invalid})) as teacher:
            result = self.call("chat", text="哪一步呀？")
        lesson = teacher.call_args.args[1]["lesson"]
        self.assertEqual(lesson["上一轮讲的知识点"],payload["topic"])
        self.assertIn("停在现处",lesson["接续方式"])
        self.assertEqual(result["position"],position)
        self.assertEqual(result["messages"][-1]["lessonTopic"],"赋值前先核对约束")
        self.assertEqual(result["messages"][-1]["presentation"], {"topic":payload["topic"],"approach":payload["approach"]})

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

    @unittest.skipUnless(SOURCE, "OpenMausBot runtime unavailable")
    def test_mcp_tools_and_concurrent_dots_over_openai_stream(self):
        requests=[]
        concurrent=Barrier(3)
        release_first_reply=Event()
        revisions=[]
        class Provider(BaseHTTPRequestHandler):
            def log_message(self,*args):
                pass
            def do_POST(self):
                payload=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests.append(payload)
                self.send_response(200)
                self.send_header("Content-Type","text/event-stream")
                self.end_headers()
                question=model_lesson(payload).get("学生输入","")
                tag=next((s for s in ("并行测试一","并行测试二","并行测试三") if s in question),"")
                if tag:
                    concurrent.wait(timeout=8)
                if revisions:
                    delta={"role":"assistant","content":revisions.pop(0)}
                    reason="stop"
                elif len(requests)==1:
                    names = {short_tool_name(row["function"]["name"]): row["function"]["name"]
                             for row in payload["tools"]}
                    delta={"role":"assistant","tool_calls":[{
                        "index":0,"id":"call_context","type":"function",
                        "function":{"name":names["read_study_context"],"arguments":'{"section":"learning_evidence"}'}
                    },{
                        "index":1,"id":"call_skill","type":"function",
                        "function":{"name":names["load_skill"],"arguments":'{"skill":"deep-inquiry"}'}
                    },{
                        "index":2,"id":"call_note","type":"function",
                        "function":{"name":names["remember_focus"],"arguments":'{"note":"先弄清空格的意思"}'}
                    }]}
                    reason="tool_calls"
                else:
                    delta={"role":"assistant","content":tag or "把空表格一项一项填上，每次填完就检查有没有违反约束。"}
                    reason="stop"
                chunk={"id":"fixture","object":"chat.completion.chunk","created":1,"model":"deepseek-flash",
                       "choices":[{"index":0,"delta":delta,"finish_reason":reason}]}
                if len(requests)==2:
                    partial={"role":"assistant","content":"把空表格"}
                    first={**chunk,"choices":[{"index":0,"delta":partial,"finish_reason":None}]}
                    self.wfile.write(("data: "+json.dumps(first)+"\n\n").encode())
                    self.wfile.flush()
                    if not release_first_reply.wait(10):
                        return
                    chunk["choices"][0]["delta"]={"content":delta["content"].removeprefix("把空表格")}
                self.wfile.write(("data: "+json.dumps(chunk)+"\n\ndata: [DONE]\n\n").encode())
        server=ThreadingHTTPServer(("127.0.0.1",0),Provider)
        self.addCleanup(server.server_close)
        worker=Thread(target=server.serve_forever,daemon=True)
        worker.start()
        self.addCleanup(server.shutdown)
        self.enable()
        self.api._bots.worker.source = Path(SOURCE).resolve()
        self.api._connection=replace(self.api._connection,endpoint=f"http://127.0.0.1:{server.server_port}/v1/chat/completions")
        self.api._bots.warmup()
        turn="0"*32
        with ThreadPoolExecutor(max_workers=1) as pool:
            request=pool.submit(self.call,"lesson",clientTurn=turn)
            try:
                deadline=time.monotonic()+8
                activity={}
                while time.monotonic()<deadline:
                    activity=self.api.desk("teacherActivity",dict(k=self.k,clientTurn=turn))
                    if activity.get("text"):
                        break
                    time.sleep(0.04)
                self.assertEqual(activity.get("text"),"把空表格")
                self.assertFalse(request.done())
                self.assertFalse(self.api.desk("teacherActivity",dict(k=self.k,clientTurn="1"*32))["text"])
            finally:
                release_first_reply.set()
            room=request.result(timeout=12)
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
        chat_packet=model_lesson(requests[-1])
        self.assertTrue(any("空表格" in row["reply"] for row in chat_packet["近期对话"]))

        with ThreadPoolExecutor(max_workers=3) as pool:
            jobs={k:pool.submit(self.api.desk,"chat",dict(k=k,text="并行测试"+tag))
                  for k,tag in zip((stats,"home",self.k),"一二三")}
            for (k,job),tag in zip(jobs.items(),"一二三"):
                result=job.result(timeout=18)
                self.assertNotIn("error",result)
                self.assertTrue(result["rooms"][k]["messages"][-1]["text"].endswith("并行测试"+tag))
            self.assertEqual(pid,self.api._bots.worker.process.pid)

        for op,args,invalid,valid in [
            ("quiz",{},"(1) 先填哪个位置？(2) 为什么？","填完左边一格后还有几个空位？"),
            ("chat",{"text":"先提示我"},"所以答案是两个。","先看看哪个格子已经有决定了？"),
            ("chat",{"text":"请协调一下时间"},"等 Mentor 确认。","调课要由你本人确认。")]:
            revisions.extend([invalid,valid])
            r=self.call(op,**args)
            self.assertFalse(revisions)
            msg=r["messages"][-1]
            self.assertIn(valid,msg["text"])
            self.assertEqual(msg["usage"]["calls"],2)
            self.assertNotIn(invalid,str(r["messages"]))


if __name__=="__main__":
    unittest.main()
