"""Regression coverage for Pi teaching and scoped content through a simulated provider."""
import base64
from dataclasses import replace
from datetime import datetime
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import tempfile
from threading import Thread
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

    def test_opt_in_error_fallback_and_no_grade_from_explanation(self):
        with patch("tutor_agent.teach",side_effect=["把答题卡先空着，再一格一格填。","先看第一格，其他格还可调整。",ValueError("Pi 未返回有效讲解。")]) as teacher:
            first=self.call("lesson")
            self.assertFalse(teacher.called)
            self.assertIn("本机",first["messages"][-1]["reason"])
            self.call("lessonModel",enabled=True,revision=self.revision)
            fixed=self.call("lesson",text="没看懂")
            self.assertIn("把答题卡先空着",fixed["messages"][-1]["text"])
            self.assertEqual(fixed["messages"][-1]["reason"],"Pi · DeepSeek")
            context=teacher.call_args.args[1]
            self.assertIn("没学过组合优化",str(context["lesson"]))
            self.assertIn("每次只确定一项",context["lesson"]["当前页原文"])
            self.assertIn("按这一轮的意图回应",context["prompt"])
            again=self.call("chat",text="还是没看懂")
            self.assertIn("把答题卡先空着",teacher.call_args.args[1]["lesson"]["上一次讲解"])
            self.assertEqual(again["position"]["page"],fixed["position"]["page"])
            self.assertEqual(again["position"]["i"],fixed["position"]["i"])
            self.assertFalse(again["proof"])
            failed=self.call("lesson",text="没看懂")
            self.assertIn("本机提示",failed["messages"][-1]["reason"])
            self.call("lessonModel",enabled=False)
            self.call("lesson",text="没看懂")
            self.assertEqual(teacher.call_count,3)

    @unittest.skipUnless(shutil.which("node") and (tutor_agent.AGENT.parent/"node_modules").exists(),"Pi dev modules unavailable")
    def test_pi_executes_read_only_tool_over_openai_stream(self):
        requests=[]
        class Provider(BaseHTTPRequestHandler):
            def log_message(self,*args):
                pass
            def do_POST(self):
                requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                self.send_response(200)
                self.send_header("Content-Type","text/event-stream")
                self.end_headers()
                if len(requests)==1:
                    delta={"role":"assistant","tool_calls":[{
                        "index":0,"id":"call_context","type":"function",
                        "function":{"name":"read_study_context","arguments":'{"section":"learning_evidence"}'}
                    }]}
                    reason="tool_calls"
                else:
                    delta={"role":"assistant","content":"把空表格一项一项填上，每次填完就检查有没有违反约束。"}
                    reason="stop"
                chunk={"id":"fixture","object":"chat.completion.chunk","created":1,"model":"deepseek-flash",
                       "choices":[{"index":0,"delta":delta,"finish_reason":reason}]}
                self.wfile.write(("data: "+json.dumps(chunk)+"\n\ndata: [DONE]\n\n").encode())
        server=ThreadingHTTPServer(("127.0.0.1",0),Provider)
        self.addCleanup(server.server_close)
        worker=Thread(target=server.serve_forever,daemon=True)
        worker.start()
        self.addCleanup(server.shutdown)
        self.api._connection=replace(self.api._connection,endpoint=f"http://127.0.0.1:{server.server_port}/v1/chat/completions")
        self.call("lessonModel",enabled=True,revision=self.revision)
        room=self.call("lesson")
        self.assertIn("把空表格一项一项填上",room["messages"][-1]["text"],room["messages"][-1])
        self.assertEqual(room["messages"][-1]["reason"],"Pi · DeepSeek")
        self.assertEqual(len(requests),2)
        self.assertTrue(any(m["role"]=="tool" and "最近作答" in m["content"] for m in requests[1]["messages"]))
        self.assertFalse(room["proof"])


if __name__=="__main__":
    unittest.main()
